#!/usr/bin/env python3
"""Send a captured request as a synchronized concurrent burst (HTTP/1.1 or HTTP/2).

Purpose: test race-condition hypotheses (coupon reuse, double-spend, seat/invite limits,
one-time tokens, etc.) with a small burst and machine-readable evidence.

- h1: one TCP/TLS connection per request; last-byte synchronization (send every byte except the
  final byte, then send all final bytes back-to-back).
- h2: one HTTP/2 connection; all request streams are queued and written in one sendall (single
  write / single-packet attempt, subject to TCP segmentation for large payloads).

This tool only sends requests and reports observed responses. It does NOT prove a vulnerability;
always compare with a sequential baseline and verify server-side state from the affected accounts.

Examples:
    python race-tester.py --request redeem.txt --url https://api.example.com/redeem \
        --mode h1 --count 20 --output race-redeem.jsonl
    python race-tester.py --request redeem.txt --url https://api.example.com/redeem \
        --mode h2 --count 20 --output race-redeem-h2.jsonl
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import socket
import ssl
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

MAX_COUNT = 200
MAX_ROUNDS = 20


@dataclass
class RawRequest:
    method: str
    target: str
    version: str
    headers: list[tuple[bytes, bytes]]
    body: bytes


@dataclass
class Endpoint:
    scheme: str
    host: str
    port: int
    host_header: str
    tls: bool

    @property
    def origin(self) -> str:
        default = 443 if self.tls else 80
        authority = f"[{self.host}]" if ":" in self.host else self.host
        if self.port != default:
            authority += f":{self.port}"
        return f"{self.scheme}://{authority}"


def parse_raw_request(raw: bytes) -> RawRequest:
    """Parse an HTTP/1.1 raw request (Burp/Caido/mitmproxy 'Copy request' style)."""
    sep_idx = raw.find(b"\r\n\r\n")
    sep_len = 4
    if sep_idx < 0:
        sep_idx = raw.find(b"\n\n")
        sep_len = 2
    if sep_idx < 0:
        raise ValueError("raw request has no blank line between headers and body")
    head = raw[:sep_idx].replace(b"\r\n", b"\n")
    body = raw[sep_idx + sep_len :]
    lines = head.split(b"\n")
    while lines and not lines[0].strip():
        lines.pop(0)
    if not lines:
        raise ValueError("raw request is empty")
    request_line = lines[0].decode("latin-1").strip()
    parts = request_line.split()
    if len(parts) < 3:
        raise ValueError(f"invalid request line: {request_line!r}")
    method, target, version = parts[0], parts[1], parts[2]
    if not version.upper().startswith("HTTP/"):
        raise ValueError(f"invalid HTTP version in request line: {version!r}")
    headers: list[tuple[bytes, bytes]] = []
    for line in lines[1:]:
        if not line.strip():
            continue
        if b":" not in line:
            raise ValueError(f"invalid header line (missing colon): {line!r}")
        name, value = line.split(b":", 1)
        headers.append((name.strip(), value.strip()))
    return RawRequest(method=method, target=target, version="HTTP/1.1", headers=headers, body=body)


def header_values(headers: list[tuple[bytes, bytes]], name: bytes) -> list[bytes]:
    lname = name.lower()
    return [v for k, v in headers if k.lower() == lname]


def rewrite_target(req: RawRequest, path_override: str | None) -> str:
    """Return an origin-form target; optional --path override."""
    if path_override:
        target = path_override
    else:
        target = req.target
        if target.startswith("http://") or target.startswith("https://"):
            parsed = urlsplit(target)
            target = parsed.path or "/"
            if parsed.query:
                target += "?" + parsed.query
    if not target.startswith("/") and target != "*":
        target = "/" + target
    return target


def build_h1(req: RawRequest, target: str, host_header: str) -> bytes:
    """Build an HTTP/1.1 request with Connection: close and Expect removed."""
    headers: list[tuple[bytes, bytes]] = []
    has_host = False
    has_te = bool(header_values(req.headers, b"transfer-encoding"))
    for name, value in req.headers:
        lname = name.lower()
        if lname in (b"connection", b"expect", b"content-length"):
            continue
        if lname == b"host":
            has_host = True
        headers.append((name, value))
    if not has_host:
        headers.append((b"Host", host_header.encode("latin-1")))
    if not has_te and (req.body or header_values(req.headers, b"content-length")):
        headers.append((b"Content-Length", str(len(req.body)).encode("ascii")))
    headers.append((b"Connection", b"close"))
    head = req.method.encode("latin-1") + b" " + target.encode("latin-1") + b" HTTP/1.1\r\n"
    head += b"".join(k + b": " + v + b"\r\n" for k, v in headers)
    head += b"\r\n"
    return head + req.body


def build_h2_headers(req: RawRequest, target: str, endpoint: Endpoint) -> list[tuple[bytes, bytes]]:
    """Convert raw HTTP/1.1 headers to valid HTTP/2 request headers (bytes)."""
    raw_host = header_values(req.headers, b"host")
    authority = raw_host[0].decode("latin-1") if raw_host else endpoint.host_header
    h2_headers: list[tuple[bytes, bytes]] = [
        (b":method", req.method.encode("latin-1")),
        (b":scheme", endpoint.scheme.encode("latin-1")),
        (b":authority", authority.encode("latin-1")),
        (b":path", target.encode("latin-1")),
    ]
    skip = {
        b"connection",
        b"keep-alive",
        b"proxy-connection",
        b"transfer-encoding",
        b"upgrade",
        b"host",
        b"content-length",
        b"expect",
    }
    for name, value in req.headers:
        lname = name.lower()
        if lname in skip or lname.startswith(b":"):
            continue
        if lname == b"te" and value.lower() != b"trailers":
            continue
        h2_headers.append((lname, value))
    if req.body:
        h2_headers.append((b"content-length", str(len(req.body)).encode("ascii")))
    return h2_headers


def make_ssl_context(insecure: bool, alpn: list[str] | None) -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    if insecure:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    if alpn:
        ctx.set_alpn_protocols(alpn)
    return ctx


def open_connection(endpoint: Endpoint, timeout: float, insecure: bool, alpn: list[str] | None) -> socket.socket:
    sock = socket.create_connection((endpoint.host, endpoint.port), timeout=timeout)
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    if endpoint.tls:
        ctx = make_ssl_context(insecure, alpn)
        sock = ctx.wrap_socket(sock, server_hostname=endpoint.host)
    sock.settimeout(timeout)
    return sock


def body_preview(body: bytes, max_body: int) -> str:
    chunk = body if max_body == 0 else body[:max_body]
    return chunk.decode("utf-8", errors="replace")


def make_record(
    *,
    round_no: int,
    index: int,
    stream_id: int | None,
    status: int | None,
    headers: dict[str, str] | None,
    body: bytes | None,
    error: str | None,
    duration_ms: float | None,
    max_body: int,
) -> dict[str, Any]:
    body = body or b""
    record: dict[str, Any] = {
        "round": round_no,
        "index": index,
        "stream_id": stream_id,
        "status": status,
        "headers": headers or {},
        "body_len": len(body),
        "body_sha256": hashlib.sha256(body).hexdigest() if status is not None and error is None else None,
        "body_preview": body_preview(body, max_body) if status is not None and error is None else "",
        "duration_ms": round(duration_ms, 3) if duration_ms is not None else None,
        "error": error,
    }
    return record


def read_h1_response(sock: socket.socket, index: int, timeout: float, max_body: int, t0: float) -> dict[str, Any]:
    try:
        sock.settimeout(timeout)
        resp = http.client.HTTPResponse(sock)
        resp.begin()
        status = resp.status
        headers = {k.lower(): v for k, v in resp.getheaders()}
        body = resp.read()
        resp.close()
        return make_record(
            round_no=0,
            index=index,
            stream_id=None,
            status=status,
            headers=headers,
            body=body,
            error=None,
            duration_ms=(time.perf_counter() - t0) * 1000.0,
            max_body=max_body,
        )
    except Exception as exc:  # noqa: BLE001 - capture per-connection failures as evidence
        return make_record(
            round_no=0,
            index=index,
            stream_id=None,
            status=None,
            headers={},
            body=b"",
            error=f"{type(exc).__name__}: {exc}",
            duration_ms=(time.perf_counter() - t0) * 1000.0,
            max_body=max_body,
        )


def run_h1(args: argparse.Namespace, req: RawRequest, endpoint: Endpoint, target: str) -> list[dict[str, Any]]:
    raw = build_h1(req, target, endpoint.host_header)
    prefix, final_byte = raw[:-1], raw[-1:]
    if not prefix:
        raise ValueError("request is too short to synchronize")
    records: list[dict[str, Any]] = []
    for round_no in range(1, args.rounds + 1):
        sockets: list[socket.socket] = []
        t0 = 0.0
        try:
            for _ in range(args.count):
                sockets.append(open_connection(endpoint, args.timeout, args.insecure, ["http/1.1"]))
            for sock in sockets:
                sock.sendall(prefix)
            if args.settle_ms > 0:
                time.sleep(args.settle_ms / 1000.0)
            t0 = time.perf_counter()
            for sock in sockets:
                sock.sendall(final_byte)
            t1 = time.perf_counter()
            send_spread_ms = (t1 - t0) * 1000.0
            with ThreadPoolExecutor(max_workers=min(args.count, 64)) as pool:
                futures = [pool.submit(read_h1_response, sock, idx, args.timeout, args.max_body, t1) for idx, sock in enumerate(sockets)]
                round_records = [f.result() for f in futures]
            for rec in round_records:
                rec["round"] = round_no
                rec["request_bytes"] = len(raw)
                rec["send_spread_ms"] = round(send_spread_ms, 3)
            records.extend(round_records)
            if not args.quiet:
                print(f"[round {round_no}] h1 count={args.count} request_bytes={len(raw)} send_spread_ms={send_spread_ms:.3f}")
        finally:
            for sock in sockets:
                try:
                    sock.close()
                except OSError:
                    pass
    return records


def run_h2(args: argparse.Namespace, req: RawRequest, endpoint: Endpoint, target: str) -> list[dict[str, Any]]:
    try:
        import h2.config
        import h2.connection
        import h2.events
    except ImportError as exc:
        raise SystemExit(
            "HTTP/2 mode requires the Python 'h2' package (installed in Python 3.12: use `python`, not `python3` on this host)."
        ) from exc

    te = header_values(req.headers, b"transfer-encoding")
    if te:
        raise SystemExit("HTTP/2 mode does not accept Transfer-Encoding; capture a non-chunked request with a concrete body.")

    h2_headers = build_h2_headers(req, target, endpoint)
    records: list[dict[str, Any]] = []
    for round_no in range(1, args.rounds + 1):
        sock: socket.socket | None = None
        try:
            sock = open_connection(endpoint, args.timeout, args.insecure, ["h2"])
            if endpoint.tls and sock.selected_alpn_protocol() != "h2":
                selected = sock.selected_alpn_protocol()
                raise SystemExit(f"server did not negotiate HTTP/2 via ALPN (selected={selected!r}); use --mode h1 or an h2-capable endpoint")
            conn = h2.connection.H2Connection(config=h2.config.H2Configuration(client_side=True, header_encoding=None))
            conn.initiate_connection()
            preface = conn.data_to_send()
            try:
                sock.sendall(preface)
            except OSError:
                pass

            stream_to_index: dict[int, int] = {}
            index_to_stream: dict[int, int] = {}
            try:
                for idx in range(args.count):
                    stream_id = conn.get_next_available_stream_id()
                    stream_to_index[stream_id] = idx
                    index_to_stream[idx] = stream_id
                    if req.body:
                        conn.send_headers(stream_id, h2_headers, end_stream=False)
                        if len(req.body) > 1:
                            conn.send_data(stream_id, req.body[:-1], end_stream=False)
                        conn.send_data(stream_id, req.body[-1:], end_stream=True)
                    else:
                        conn.send_headers(stream_id, h2_headers, end_stream=True)
            except Exception as exc:  # e.g. FlowControlError for large bodies / too many streams
                raise SystemExit(
                    f"could not queue HTTP/2 streams ({type(exc).__name__}: {exc}); "
                    "use a smaller body/count or fewer concurrent streams"
                ) from exc

            payload = conn.data_to_send()
            t0 = time.perf_counter()
            sock.sendall(payload)
            t1 = time.perf_counter()
            send_spread_ms = (t1 - t0) * 1000.0

            states: dict[int, dict[str, Any]] = {
                sid: {
                    "status": None,
                    "headers": {},
                    "body_parts": [],
                    "error": None,
                    "done": False,
                    "end_time": None,
                }
                for sid in stream_to_index
            }
            pending = set(stream_to_index)
            deadline = time.monotonic() + args.timeout
            sock.settimeout(args.timeout)
            payload_warning = " (payload may span multiple TCP packets; single-packet intent is approximate)" if len(payload) > 1400 else ""

            while pending and time.monotonic() < deadline:
                remaining = max(0.01, deadline - time.monotonic())
                sock.settimeout(remaining)
                try:
                    data = sock.recv(65535)
                except socket.timeout:
                    break
                if not data:
                    for sid in list(pending):
                        states[sid]["error"] = "connection closed before response completed"
                    break
                events = conn.receive_data(data)
                for event in events:
                    if isinstance(event, h2.events.ResponseReceived):
                        sid = event.stream_id
                        if sid in states:
                            headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in event.headers}
                            states[sid]["headers"] = headers
                            try:
                                states[sid]["status"] = int(headers.get(":status", "0"))
                            except ValueError:
                                states[sid]["status"] = None
                    elif isinstance(event, h2.events.DataReceived):
                        sid = event.stream_id
                        if sid in states:
                            states[sid]["body_parts"].append(event.data)
                            try:
                                conn.acknowledge_received_data(event.flow_controlled_length, sid)
                            except Exception:  # stream may already be closed/reset
                                pass
                    elif isinstance(event, h2.events.StreamEnded):
                        sid = event.stream_id
                        if sid in states and not states[sid]["done"]:
                            states[sid]["done"] = True
                            states[sid]["end_time"] = time.perf_counter()
                            pending.discard(sid)
                    elif isinstance(event, h2.events.StreamReset):
                        sid = event.stream_id
                        if sid in states and sid in pending:
                            states[sid]["error"] = f"stream reset (error_code={event.error_code})"
                            states[sid]["end_time"] = time.perf_counter()
                            pending.discard(sid)
                    elif isinstance(event, h2.events.ConnectionTerminated):
                        for sid in list(pending):
                            states[sid]["error"] = f"connection terminated (error_code={event.error_code})"
                        pending.clear()
                        break
                outgoing = conn.data_to_send()
                if outgoing:
                    try:
                        sock.sendall(outgoing)
                    except OSError:
                        pass
            end = time.perf_counter()
            round_records: list[dict[str, Any]] = []
            for idx in range(args.count):
                sid = index_to_stream[idx]
                st = states[sid]
                body = b"".join(st["body_parts"]) if st["body_parts"] else b""
                error = st["error"]
                if not st["done"] and error is None:
                    error = "timeout waiting for response"
                duration_ms = ((st["end_time"] or end) - t1) * 1000.0
                rec = make_record(
                    round_no=round_no,
                    index=idx,
                    stream_id=sid,
                    status=st["status"],
                    headers=st["headers"],
                    body=body,
                    error=error,
                    duration_ms=duration_ms,
                    max_body=args.max_body,
                )
                rec["request_bytes"] = len(payload)
                rec["send_spread_ms"] = round(send_spread_ms, 3)
                round_records.append(rec)
            records.extend(round_records)
            if not args.quiet:
                print(
                    f"[round {round_no}] h2 count={args.count} queued_bytes={len(payload)} "
                    f"send_spread_ms={send_spread_ms:.3f}{payload_warning}"
                )
        finally:
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
    return records


def print_summary(records: list[dict[str, Any]], args: argparse.Namespace, output: str) -> None:
    if not records:
        print("No records.")
        return
    last_round = max(r["round"] for r in records)
    recs = [r for r in records if r["round"] == last_round]
    status_counts: dict[str, int] = {}
    for rec in recs:
        key = str(rec["status"]) if rec["status"] is not None else "ERR"
        status_counts[key] = status_counts.get(key, 0) + 1
    signatures = {(rec["status"], rec["body_sha256"]) for rec in recs if rec["error"] is None}
    durations = [rec["duration_ms"] for rec in recs if rec["duration_ms"] is not None]
    spreads = sorted({rec.get("send_spread_ms", 0.0) for rec in recs})
    print(f"summary: round={last_round} count={len(recs)} statuses={status_counts} unique_response_signatures={len(signatures)}")
    if durations:
        print(
            f"duration_ms: min={min(durations):.3f} median={statistics.median(durations):.3f} max={max(durations):.3f} "
            f"send_spread_ms={spreads[0]:.3f}"
        )
    errors = [rec for rec in recs if rec["error"]]
    if errors:
        print(f"errors: {len(errors)} (first: #{errors[0]['index']} {errors[0]['error']})")
    if not args.quiet:
        shown = recs[: min(len(recs), 12)]
        for rec in shown:
            status = rec["status"] if rec["status"] is not None else "ERR"
            preview = rec["body_preview"].replace("\n", " ")[:90]
            suffix = f" error={rec['error']}" if rec["error"] else f" body={preview!r}"
            print(f"  #{rec['index']:03d} status={status} len={rec['body_len']} {rec['duration_ms']:.2f}ms{suffix}")
        if len(recs) > len(shown):
            print(f"  ... {len(recs) - len(shown)} more records in {output}")
    print(f"output: {output}")
    print("Reminder: compare with a sequential baseline and verify server-side state; status codes alone are not proof.")


def resolve_endpoint(args: argparse.Namespace) -> Endpoint:
    if args.url:
        parsed = urlsplit(args.url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise SystemExit("--url must be an absolute http(s) URL with a hostname")
        scheme = parsed.scheme
        host = parsed.hostname
        try:
            port = parsed.port or (443 if scheme == "https" else 80)
        except ValueError as exc:
            raise SystemExit(f"invalid port in --url: {exc}") from exc
    else:
        if not args.host:
            raise SystemExit("provide --url or --host")
        scheme = args.scheme
        host = args.host
        port = args.port if args.port is not None else (443 if scheme == "https" else 80)
    host_header = host if ":" not in host else f"[{host}]"
    default_port = 443 if scheme == "https" else 80
    if port != default_port:
        host_header = f"{host_header}:{port}"
    return Endpoint(scheme=scheme, host=host, port=port, host_header=host_header, tls=(scheme == "https"))


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Send a captured HTTP request as a synchronized concurrent burst (h1 last-byte sync or h2 single-write).",
        epilog="Authorized targets only. This tool reports observations; verify business impact separately.",
    )
    parser.add_argument("--request", required=True, help="raw HTTP/1.1 request file (headers, blank line, body)")
    parser.add_argument("--url", help="target base URL (scheme/host/port); raw request supplies path unless --path is set")
    parser.add_argument("--host", help="target host when --url is not used")
    parser.add_argument("--port", type=int, help="target port (default: 80/443 by scheme)")
    parser.add_argument("--scheme", choices=["http", "https"], default="http", help="scheme when using --host (default: http)")
    parser.add_argument("--path", help="override request target path/query from the raw request")
    parser.add_argument("--mode", choices=["h1", "h2"], default="h1", help="h1 last-byte sync or h2 single-write (default: h1)")
    parser.add_argument("--count", type=int, default=20, help=f"concurrent requests per round (2..{MAX_COUNT}, default: 20)")
    parser.add_argument("--rounds", type=int, default=1, help=f"sequential bursts (1..{MAX_ROUNDS}, default: 1)")
    parser.add_argument("--timeout", type=float, default=10.0, help="per-connection/request timeout seconds (default: 10)")
    parser.add_argument("--settle-ms", type=float, default=20.0, help="h1 delay between prefix and final-byte sends (default: 20 ms)")
    parser.add_argument("--insecure", action="store_true", help="skip TLS certificate verification (test endpoints only)")
    parser.add_argument("--output", default="race-results.jsonl", help="JSONL output path (default: race-results.jsonl)")
    parser.add_argument("--max-body", type=int, default=4096, help="max body bytes stored in JSONL; 0 = full body (default: 4096)")
    parser.add_argument("--quiet", action="store_true", help="print only round/summary lines")
    args = parser.parse_args(argv)
    if not 2 <= args.count <= MAX_COUNT:
        parser.error(f"--count must be between 2 and {MAX_COUNT}")
    if not 1 <= args.rounds <= MAX_ROUNDS:
        parser.error(f"--rounds must be between 1 and {MAX_ROUNDS}")
    if args.timeout <= 0:
        parser.error("--timeout must be > 0")
    if args.settle_ms < 0:
        parser.error("--settle-ms must be >= 0")
    if args.max_body < 0:
        parser.error("--max-body must be >= 0")
    if args.port is not None and not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    endpoint = resolve_endpoint(args)
    try:
        raw = sys.stdin.buffer.read() if args.request == "-" else open(args.request, "rb").read()
    except OSError as exc:
        raise SystemExit(f"cannot read --request: {exc}") from exc
    if not raw:
        raise SystemExit("raw request file is empty")
    try:
        req = parse_raw_request(raw)
    except ValueError as exc:
        raise SystemExit(f"invalid raw request: {exc}") from exc
    target = rewrite_target(req, args.path)
    if args.mode == "h2" and not endpoint.tls:
        raise SystemExit("HTTP/2 mode requires https (ALPN h2); use --mode h1 for plain HTTP")
    if args.mode == "h2" and endpoint.tls and args.insecure:
        pass  # explicit test mode
    try:
        if args.mode == "h1":
            records = run_h1(args, req, endpoint, target)
        else:
            records = run_h2(args, req, endpoint, target)
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(f"race burst failed: {type(exc).__name__}: {exc}") from exc

    try:
        with open(args.output, "w", encoding="utf-8") as fh:
            for rec in records:
                rec["target"] = endpoint.origin + target
                rec["mode"] = args.mode
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError as exc:
        raise SystemExit(f"cannot write --output: {exc}") from exc
    print(f"mode={args.mode} target={endpoint.origin}{target} counts={args.count} rounds={args.rounds}")
    print_summary(records, args, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
