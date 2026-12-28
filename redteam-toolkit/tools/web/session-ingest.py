#!/usr/bin/env python3
"""Build a replayable session file from captured browser/proxy traffic.

Accepted capture formats:
- HAR 1.2 JSON (Chrome DevTools, Caido, mitmproxy exports, extensions)
- Burp Suite XML item exports
- Raw HTTP request files from Burp Repeater/Caido/mitmproxy (single file or directory)

One capture is supplied per actor (role/account), for example:
    python session-ingest.py --har alice=alice.har --har bob=bob.har \
        --output engagements/acme/session.json

The output stores actor headers (Cookie, Authorization, CSRF tokens) and normalized
flows. Treat the output as a secret: it can contain live session credentials.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

SESSION_HEADER_NAMES = {
    "cookie",
    "authorization",
    "x-csrf-token",
    "x-xsrf-token",
    "x-api-key",
    "x-auth-token",
    "proxy-authorization",
}
ACTOR_RE = re.compile(r"^[A-Za-z0-9_.-]+$")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_actor_spec(value: str, flag: str) -> tuple[str, str]:
    if "=" not in value:
        raise SystemExit(f"{flag} expects ACTOR=VALUE, got {value!r}")
    actor, rest = value.split("=", 1)
    if not ACTOR_RE.match(actor):
        raise SystemExit(f"invalid actor name in {flag}: {actor!r}")
    if not rest:
        raise SystemExit(f"empty value in {flag}: {value!r}")
    return actor, rest


def header_lookup(headers: dict[str, str], name: str) -> str | None:
    lname = name.lower()
    for key, value in headers.items():
        if key.lower() == lname:
            return value
    return None


def set_header(headers: dict[str, str], name: str, value: str) -> None:
    lname = name.lower()
    for key in list(headers):
        if key.lower() == lname:
            del headers[key]
    headers[name] = value


def har_headers_to_dict(items: list[dict[str, Any]] | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in items or []:
        name = str(item.get("name", "")).strip()
        if not name:
            continue
        value = str(item.get("value", ""))
        existing = header_lookup(out, name)
        if existing is not None:
            sep = "; " if name.lower() == "cookie" else ", "
            set_header(out, name, existing + sep + value)
        else:
            out[name] = value
    return out


def decode_har_body(request: dict[str, Any]) -> tuple[str | None, str | None]:
    post = request.get("postData") or {}
    raw: bytes | None = None
    text = post.get("text")
    if text is not None:
        if str(post.get("encoding", "")).lower() == "base64":
            try:
                raw = base64.b64decode(str(text))
            except Exception as exc:  # noqa: BLE001
                raise ValueError(f"invalid base64 postData: {exc}") from exc
        else:
            raw = str(text).encode("utf-8")
    elif post.get("params"):
        pairs = []
        for param in post["params"]:
            name = str(param.get("name", ""))
            value = str(param.get("value", ""))
            pairs.append(f"{name}={value}")
        raw = "&".join(pairs).encode("utf-8")
    if raw is None:
        return None, None
    try:
        return raw.decode("utf-8"), None
    except UnicodeDecodeError:
        return None, base64.b64encode(raw).decode("ascii")


def parse_raw_request(raw: bytes) -> tuple[str, str, dict[str, str], bytes]:
    sep_idx = raw.find(b"\r\n\r\n")
    sep_len = 4
    if sep_idx < 0:
        sep_idx = raw.find(b"\n\n")
        sep_len = 2
    if sep_idx < 0:
        raise ValueError("raw request has no blank line between headers and body")
    head = raw[:sep_idx].replace(b"\r\n", b"\n")
    body = raw[sep_idx + sep_len :]
    lines = [line for line in head.split(b"\n")]
    while lines and not lines[0].strip():
        lines.pop(0)
    if not lines:
        raise ValueError("raw request is empty")
    parts = lines[0].decode("latin-1").strip().split()
    if len(parts) < 3 or not parts[2].upper().startswith("HTTP/"):
        raise ValueError(f"invalid request line: {lines[0]!r}")
    method, target = parts[0], parts[1]
    headers: dict[str, str] = {}
    for line in lines[1:]:
        if not line.strip():
            continue
        if b":" not in line:
            raise ValueError(f"invalid header line: {line!r}")
        name, value = line.split(b":", 1)
        key = name.decode("latin-1").strip()
        val = value.decode("latin-1").strip()
        existing = header_lookup(headers, key)
        if existing is not None:
            sep = "; " if key.lower() == "cookie" else ", "
            set_header(headers, key, existing + sep + val)
        else:
            headers[key] = val
    return method.upper(), target, headers, body


def make_flow(
    actor: str,
    flow_id: str,
    method: str,
    url: str,
    headers: dict[str, str],
    body: bytes,
    source: str,
    status: int | None = None,
) -> dict[str, Any]:
    parsed = urlsplit(url)
    path = parsed.path or "/"
    if parsed.query:
        path += "?" + parsed.query
    flow: dict[str, Any] = {
        "id": flow_id,
        "actor": actor,
        "method": method.upper(),
        "url": url,
        "path": path,
        "headers": headers,
        "source": source,
    }
    if status is not None:
        flow["status"] = status
    if body:
        try:
            flow["body_text"] = body.decode("utf-8")
        except UnicodeDecodeError:
            flow["body_b64"] = base64.b64encode(body).decode("ascii")
    return flow


def build_raw_url(target: str, headers: dict[str, str], base_url: str | None) -> str:
    if target.startswith("http://") or target.startswith("https://"):
        return target
    if base_url:
        parsed = urlsplit(base_url)
        scheme = parsed.scheme
        host = parsed.netloc
    else:
        host = header_lookup(headers, "host") or header_lookup(headers, ":authority") or ""
        scheme = "http"
    if not host:
        raise ValueError("cannot determine host; pass --base-url or include a Host header")
    path = target if target.startswith("/") else "/" + target
    return f"{scheme}://{host}{path}"


def load_har(actor: str, path: Path, base_url: str | None) -> list[dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(f"cannot read HAR {path}: {exc}") from exc
    entries = (((data.get("log") or {}).get("entries")) or [])
    if not isinstance(entries, list):
        raise SystemExit(f"invalid HAR structure in {path}: log.entries is not a list")
    flows: list[dict[str, Any]] = []
    for index, entry in enumerate(entries, start=1):
        request = entry.get("request") or {}
        method = str(request.get("method", "GET")).upper()
        url = str(request.get("url", ""))
        if not url:
            continue
        headers = har_headers_to_dict(request.get("headers"))
        if header_lookup(headers, "cookie") is None and request.get("cookies"):
            pairs = [f"{c.get('name', '')}={c.get('value', '')}" for c in request["cookies"] if c.get("name")]
            if pairs:
                set_header(headers, "Cookie", "; ".join(pairs))
        try:
            body_text, body_b64 = decode_har_body(request)
        except ValueError as exc:
            raise SystemExit(f"{path}: entry {index}: {exc}") from exc
        body = b""
        if body_text is not None:
            body = body_text.encode("utf-8")
        elif body_b64 is not None:
            body = base64.b64decode(body_b64)
        status = None
        response = entry.get("response") or {}
        if isinstance(response.get("status"), int):
            status = response["status"]
        flows.append(
            make_flow(
                actor=actor,
                flow_id=f"{actor}-har-{index:04d}",
                method=method,
                url=url,
                headers=headers,
                body=body,
                source=f"har:{path.name}",
                status=status,
            )
        )
    return flows


def load_burp_xml(actor: str, path: Path, base_url: str | None) -> list[dict[str, Any]]:
    try:
        root = ET.parse(path).getroot()
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(f"cannot parse Burp XML {path}: {exc}") from exc
    flows: list[dict[str, Any]] = []
    for index, item in enumerate(root.iter("item"), start=1):
        element = item.find("request")
        if element is None or element.text is None:
            continue
        raw = element.text.strip()
        if element.attrib.get("base64", "").lower() == "true":
            try:
                raw_bytes = base64.b64decode(raw)
            except Exception as exc:  # noqa: BLE001
                raise SystemExit(f"{path}: item {index}: invalid base64 request: {exc}") from exc
        else:
            raw_bytes = raw.encode("latin-1", "replace")
            if b"\r\n\r\n" not in raw_bytes and b"\n\n" not in raw_bytes:
                raw_bytes = raw_bytes.rstrip(b"\r\n") + b"\r\n\r\n"
        try:
            method, target, headers, body = parse_raw_request(raw_bytes)
            url = build_raw_url(target, headers, base_url)
        except ValueError as exc:
            raise SystemExit(f"{path}: item {index}: {exc}") from exc
        flows.append(
            make_flow(
                actor=actor,
                flow_id=f"{actor}-burp-{index:04d}",
                method=method,
                url=url,
                headers=headers,
                body=body,
                source=f"burp:{path.name}",
            )
        )
    return flows


def load_raw(actor: str, path: Path, base_url: str | None) -> list[dict[str, Any]]:
    files = [path] if path.is_file() else sorted(p for p in path.rglob("*") if p.is_file())
    if not files:
        raise SystemExit(f"no raw request files found in {path}")
    flows: list[dict[str, Any]] = []
    for index, file_path in enumerate(files, start=1):
        try:
            raw_bytes = file_path.read_bytes()
            method, target, headers, body = parse_raw_request(raw_bytes)
            url = build_raw_url(target, headers, base_url)
        except Exception as exc:  # noqa: BLE001
            raise SystemExit(f"cannot parse raw request {file_path}: {exc}") from exc
        flows.append(
            make_flow(
                actor=actor,
                flow_id=f"{actor}-raw-{index:04d}",
                method=method,
                url=url,
                headers=headers,
                body=body,
                source=f"raw:{file_path.name}",
            )
        )
    return flows


def merge_actor_headers(actor_headers: dict[str, dict[str, str]], flows: list[dict[str, Any]]) -> None:
    for flow in flows:
        target = actor_headers.setdefault(flow["actor"], {})
        for key, value in flow["headers"].items():
            if key.lower() in SESSION_HEADER_NAMES:
                set_header(target, key, value)


def add_cookie_override(actor_headers: dict[str, dict[str, str]], actor: str, spec: str) -> None:
    if "=" not in spec:
        raise SystemExit(f"--cookie expects ACTOR=NAME=VALUE, got {actor!r}={spec!r}")
    name, value = spec.split("=", 1)
    target = actor_headers.setdefault(actor, {})
    existing = header_lookup(target, "cookie") or ""
    pairs: dict[str, str] = {}
    for part in existing.split(";"):
        if "=" in part:
            k, v = part.strip().split("=", 1)
            pairs[k] = v
    pairs[name.strip()] = value
    set_header(target, "Cookie", "; ".join(f"{k}={v}" for k, v in pairs.items()))


def raw_request_bytes(flow: dict[str, Any], actor_headers: dict[str, str] | None = None) -> bytes:
    headers = dict(flow["headers"])
    for key, value in (actor_headers or {}).items():
        set_header(headers, key, value)
    if "body_text" in flow:
        body = flow["body_text"].encode("utf-8")
    elif "body_b64" in flow:
        body = base64.b64decode(flow["body_b64"])
    else:
        body = b""
    parsed = urlsplit(flow["url"])
    if header_lookup(headers, "host") is None and parsed.netloc:
        set_header(headers, "Host", parsed.netloc)
    if header_lookup(headers, "connection") is None:
        set_header(headers, "Connection", "close")
    has_te = header_lookup(headers, "transfer-encoding") is not None
    has_cl = header_lookup(headers, "content-length") is not None
    if not has_te:
        if body or has_cl:
            set_header(headers, "Content-Length", str(len(body)))
        else:
            for key in list(headers):
                if key.lower() == "content-length":
                    del headers[key]
    lines = [f"{flow['method']} {flow['path']} HTTP/1.1"]
    lines.extend(f"{key}: {value}" for key, value in headers.items())
    return ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1", "replace") + body


def safe_filename(value: str, max_len: int = 80) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("_.")
    return (cleaned or "flow")[:max_len]


def extract_requests(flows: list[dict[str, Any]], directory: Path, actor_headers: dict[str, dict[str, str]]) -> int:
    directory.mkdir(parents=True, exist_ok=True)
    manifest: list[dict[str, Any]] = []
    for index, flow in enumerate(flows, start=1):
        parsed = urlsplit(flow["url"])
        slug = safe_filename(f"{flow['actor']}-{flow['method']}-{parsed.path}")
        filename = f"{index:04d}-{slug}.http"
        target = directory / filename
        target.write_bytes(raw_request_bytes(flow, actor_headers.get(flow["actor"])))
        manifest.append(
            {
                "id": flow["id"],
                "actor": flow["actor"],
                "method": flow["method"],
                "url": flow["url"],
                "file": filename,
            }
        )
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return len(manifest)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Merge HAR/Burp/raw HTTP captures into an actor-aware session JSON for logic-harness.py.",
    )
    parser.add_argument("--har", action="append", default=[], metavar="ACTOR=FILE.har", help="HAR capture for one actor")
    parser.add_argument("--burp", action="append", default=[], metavar="ACTOR=FILE.xml", help="Burp XML item export for one actor")
    parser.add_argument("--raw", action="append", default=[], metavar="ACTOR=FILE_OR_DIR", help="raw HTTP request file or directory for one actor")
    parser.add_argument("--header", action="append", default=[], metavar="ACTOR=Name: value", help="add/override an actor header")
    parser.add_argument("--cookie", action="append", default=[], metavar="ACTOR=name=value", help="add/override an actor cookie")
    parser.add_argument("--base-url", help="base URL used for relative raw/Burp requests and harness defaults")
    parser.add_argument("--output", required=True, help="output session JSON path (contains session secrets)")
    parser.add_argument("--extract-requests", metavar="DIR", help="also write each flow as a raw HTTP request file")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    base_url = args.base_url.rstrip("/") if args.base_url else None
    flows: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for spec in args.har:
        actor, filename = parse_actor_spec(spec, "--har")
        batch = load_har(actor, Path(filename), base_url)
        flows.extend(batch)
    for spec in args.burp:
        actor, filename = parse_actor_spec(spec, "--burp")
        batch = load_burp_xml(actor, Path(filename), base_url)
        flows.extend(batch)
    for spec in args.raw:
        actor, filename = parse_actor_spec(spec, "--raw")
        batch = load_raw(actor, Path(filename), base_url)
        flows.extend(batch)

    for flow in flows:
        if flow["id"] in seen_ids:
            raise SystemExit(f"duplicate flow id: {flow['id']}")
        seen_ids.add(flow["id"])

    actors: dict[str, dict[str, Any]] = {}
    actor_headers: dict[str, dict[str, str]] = {}
    merge_actor_headers(actor_headers, flows)
    for actor in sorted(set(f["actor"] for f in flows)):
        actors[actor] = {"headers": actor_headers.get(actor, {})}

    for spec in args.header:
        actor, header_spec = parse_actor_spec(spec, "--header")
        if ":" not in header_spec:
            raise SystemExit(f"--header expects ACTOR=Name: value, got {spec!r}")
        name, value = header_spec.split(":", 1)
        target = actor_headers.setdefault(actor, {})
        set_header(target, name.strip(), value.strip())
        actors[actor] = {"headers": target}
    for spec in args.cookie:
        actor, cookie_spec = parse_actor_spec(spec, "--cookie")
        add_cookie_override(actor_headers, actor, cookie_spec)
        actors[actor] = {"headers": actor_headers[actor]}

    if not actors:
        raise SystemExit("provide at least one capture (--har/--burp/--raw) or actor override (--header/--cookie)")
    if not base_url:
        origins = Counter()
        for flow in flows:
            parsed = urlsplit(flow["url"])
            if parsed.scheme and parsed.netloc:
                origins[f"{parsed.scheme}://{parsed.netloc}"] += 1
        if origins:
            base_url = origins.most_common(1)[0][0]

    data = {
        "version": 1,
        "created_at": now_iso(),
        "base_url": base_url,
        "actors": {name: actors[name] for name in sorted(actors)},
        "flows": flows,
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    try:
        os.chmod(output, 0o600)
    except OSError:
        pass

    extracted = None
    if args.extract_requests:
        extracted = extract_requests(flows, Path(args.extract_requests), actor_headers)

    print(f"session: {output}")
    print(f"actors: {', '.join(sorted(actors))}")
    print(f"flows: {len(flows)}")
    if extracted is not None:
        print(f"extracted requests: {extracted} -> {args.extract_requests}")
    print("note: session output contains live credentials; keep it out of commits/reports")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
