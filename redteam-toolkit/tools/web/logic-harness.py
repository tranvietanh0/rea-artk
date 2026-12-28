#!/usr/bin/env python3
"""Run invariant-driven business-logic tests with actor sessions and race bursts.

A spec describes sequential/matrix workflows and synchronized race tests. The harness
loads actors from session-ingest.py output, executes HTTP requests, evaluates explicit
invariants (status, JSON values, ledger counts), and writes machine-readable evidence.

Example:
    python logic-harness.py --spec spec.json --session session.json \
        --base-url https://target.example --output report.json

The harness checks the invariants you declare. It does not invent business rules and
does not prove impact by itself; inspect the report and verify against a baseline.
"""

from __future__ import annotations

import argparse
import importlib.util
import itertools
import json
import re
import secrets
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import yaml  # type: ignore
except ImportError:  # pragma: no cover - optional dependency
    yaml = None

HERE = Path(__file__).resolve().parent
VAR_RE = re.compile(r"\{\{\s*([A-Za-z0-9_.-]+)\s*\}\}")
DEFAULT_SUCCESS_STATUSES = [200, 201, 202, 204]
REDACT_HEADERS = {
    "authorization",
    "cookie",
    "set-cookie",
    "x-api-key",
    "x-auth-token",
    "x-csrf-token",
    "x-xsrf-token",
    "proxy-authorization",
}
PREVIEW_CHARS = 16384
MAX_CAPTURE_BYTES = 1_000_000


class HarnessError(Exception):
    """Invalid spec, session, or setup condition."""


@dataclass
class PreparedRequest:
    actor: str
    method: str
    url: str
    headers: dict[str, str]
    body: bytes


@dataclass
class HttpResponse:
    status: int | None
    headers: dict[str, str]
    body_text: str
    json_body: Any
    error: str | None
    duration_ms: float


@dataclass
class Context:
    base_url: str
    actors: dict[str, dict[str, str]]
    timeout: float
    insecure: bool
    opener: Any


@dataclass
class Report:
    spec_name: str
    started_at: str
    tests: list[dict[str, Any]] = field(default_factory=list)

    @property
    def all_findings(self) -> list[dict[str, Any]]:
        findings: list[dict[str, Any]] = []
        for test in self.tests:
            findings.extend(test.get("findings", []))
        return findings

    def to_dict(self) -> dict[str, Any]:
        events = self.all_findings
        return {
            "harness": "logic-harness",
            "version": 1,
            "spec": self.spec_name,
            "started_at": self.started_at,
            "summary": {
                "tests": len(self.tests),
                "tests_with_findings": sum(1 for t in self.tests if t["status"] == "finding"),
                "findings": len(events),
            },
            "tests": self.tests,
        }


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        return None


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_race_tester():  # noqa: ANN201
    path = HERE / "race-tester.py"
    spec = importlib.util.spec_from_file_location("artk_race_tester", path)
    if spec is None or spec.loader is None:
        raise HarnessError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(spec.name, None)
        raise
    return module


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


def redact_headers(headers: dict[str, str]) -> dict[str, str]:
    return {k: ("<redacted>" if k.lower() in REDACT_HEADERS else v) for k, v in headers.items()}


def preview_bytes(body: bytes, limit: int = PREVIEW_CHARS) -> str:
    text = body[:limit].decode("utf-8", "replace")
    if len(body) > limit:
        text += f"... [{len(body) - limit} bytes omitted]"
    return text


def render(value: Any, variables: dict[str, Any], where: str = "value") -> Any:
    if isinstance(value, str):
        match = VAR_RE.fullmatch(value)
        if match:
            key = match.group(1)
            if key not in variables:
                raise HarnessError(f"{where}: undefined variable {{{{{key}}}}}")
            return variables[key]

        def replace(item: re.Match[str]) -> str:
            key = item.group(1)
            if key not in variables:
                raise HarnessError(f"{where}: undefined variable {{{{{key}}}}}")
            return str(variables[key])

        return VAR_RE.sub(replace, value)
    if isinstance(value, list):
        return [render(item, variables, where) for item in value]
    if isinstance(value, dict):
        return {key: render(item, variables, f"{where}.{key}") for key, item in value.items()}
    return value


def extract_path(data: Any, path: str) -> Any:
    if not path:
        return data
    current = data
    for part in path.split("."):
        if isinstance(current, list):
            try:
                current = current[int(part)]
            except (ValueError, IndexError) as exc:
                raise KeyError(f"invalid list index {part!r} in path {path!r}") from exc
        elif isinstance(current, dict):
            if part not in current:
                raise KeyError(f"missing key {part!r} in path {path!r}")
            current = current[part]
        else:
            raise KeyError(f"cannot traverse {part!r} in path {path!r}")
    return current


def response_evidence(req: PreparedRequest, result: HttpResponse) -> dict[str, Any]:
    return {
        "request": {
            "actor": req.actor,
            "method": req.method,
            "url": req.url,
            "headers": redact_headers(req.headers),
            "body_preview": preview_bytes(req.body, 4096),
        },
        "response": {
            "status": result.status,
            "headers": redact_headers(result.headers),
            "body_preview": result.body_text[:PREVIEW_CHARS],
            "duration_ms": round(result.duration_ms, 3),
            "error": result.error,
        },
    }


def build_request(spec: dict[str, Any], ctx: Context, variables: dict[str, Any]) -> PreparedRequest:
    if not isinstance(spec, dict):
        raise HarnessError("request/step must be an object")
    actor = str(render(spec.get("actor", "default"), variables, "actor"))
    method = str(render(spec.get("method", "GET"), variables, "method")).upper()
    path_value = spec.get("path", spec.get("url"))
    if path_value is None:
        raise HarnessError("request needs path or url")
    rendered_path = str(render(path_value, variables, "path"))
    if rendered_path.startswith("http://") or rendered_path.startswith("https://"):
        url = rendered_path
    else:
        if not ctx.base_url:
            raise HarnessError("base_url is required for relative paths")
        url = ctx.base_url.rstrip("/") + "/" + rendered_path.lstrip("/")

    query = render(spec.get("query"), variables, "query") if "query" in spec else None
    if query:
        parsed = urllib.parse.urlsplit(url)
        if isinstance(query, dict):
            extra = urllib.parse.urlencode(query, doseq=True)
        else:
            extra = str(query)
        existing = parsed.query
        combined = "&".join(part for part in (existing, extra) if part)
        url = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, combined, parsed.fragment))

    headers = dict(ctx.actors.get(actor, {}))
    spec_headers = render(spec.get("headers") or {}, variables, "headers")
    if not isinstance(spec_headers, dict):
        raise HarnessError("headers must be an object")
    for key, value in spec_headers.items():
        set_header(headers, str(key), str(value))

    body = b""
    if "json" in spec:
        payload = render(spec["json"], variables, "json")
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        if header_lookup(headers, "content-type") is None:
            set_header(headers, "Content-Type", "application/json")
    elif "form" in spec:
        payload = render(spec["form"], variables, "form")
        if not isinstance(payload, dict):
            raise HarnessError("form must be an object")
        body = urllib.parse.urlencode(payload, doseq=True).encode("utf-8")
        if header_lookup(headers, "content-type") is None:
            set_header(headers, "Content-Type", "application/x-www-form-urlencoded")
    elif "body" in spec:
        payload = render(spec["body"], variables, "body")
        body = payload if isinstance(payload, bytes) else str(payload).encode("utf-8")

    return PreparedRequest(actor=actor, method=method, url=url, headers=headers, body=body)


def execute_http(req: PreparedRequest, ctx: Context) -> HttpResponse:
    data = req.body if (req.body or req.method in {"POST", "PUT", "PATCH"}) else None
    request = urllib.request.Request(req.url, data=data, headers=req.headers, method=req.method)
    start = time.perf_counter()
    try:
        response = ctx.opener.open(request, timeout=ctx.timeout)
        with response:
            status = int(getattr(response, "status", response.getcode()))
            body = response.read(MAX_CAPTURE_BYTES)
            resp_headers = {k: v for k, v in response.headers.items()}
        duration = (time.perf_counter() - start) * 1000.0
        body_text = body.decode("utf-8", "replace")
        try:
            json_body = json.loads(body_text) if body_text else None
        except json.JSONDecodeError:
            json_body = None
        return HttpResponse(status, resp_headers, body_text, json_body, None, duration)
    except urllib.error.HTTPError as exc:
        body = exc.read(MAX_CAPTURE_BYTES) if exc.fp is not None else b""
        duration = (time.perf_counter() - start) * 1000.0
        body_text = body.decode("utf-8", "replace")
        try:
            json_body = json.loads(body_text) if body_text else None
        except json.JSONDecodeError:
            json_body = None
        resp_headers = {k: v for k, v in exc.headers.items()} if exc.headers else {}
        return HttpResponse(int(exc.code), resp_headers, body_text, json_body, None, duration)
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        duration = (time.perf_counter() - start) * 1000.0
        reason = getattr(exc, "reason", exc)
        return HttpResponse(None, {}, "", None, f"{type(exc).__name__}: {reason}", duration)


def apply_extract(result: HttpResponse, extract_spec: dict[str, Any], variables: dict[str, Any]) -> None:
    if not isinstance(extract_spec, dict):
        raise HarnessError("extract must be an object")
    for name, expr in extract_spec.items():
        if not isinstance(expr, str):
            raise HarnessError(f"extract {name!r} must be a string")
        try:
            if expr == "status":
                value = result.status
            elif expr == "text":
                value = result.body_text
            elif expr == "json":
                value = result.json_body
            elif expr.startswith("json:"):
                value = extract_path(result.json_body, expr[5:])
            elif expr.startswith("header:"):
                header_name = expr[7:]
                value = header_lookup(result.headers, header_name)
                if value is None:
                    raise KeyError(f"response has no header {header_name!r}")
            else:
                raise ValueError(f"unsupported extract expression {expr!r}")
        except (KeyError, IndexError, ValueError) as exc:
            raise HarnessError(f"extract {name!r} ({expr}) failed: {exc}") from exc
        variables[name] = value


def status_list(value: Any) -> list[int]:
    values = value if isinstance(value, list) else [value]
    out: list[int] = []
    for item in values:
        try:
            out.append(int(item))
        except (TypeError, ValueError) as exc:
            raise HarnessError(f"invalid status code in expectation: {item!r}") from exc
    return out


def execute_step(
    step: dict[str, Any],
    ctx: Context,
    variables: dict[str, Any],
    phase: str,
) -> tuple[dict[str, Any], list[dict[str, Any]], HttpResponse]:
    if not isinstance(step, dict):
        raise HarnessError(f"{phase} step must be an object")
    request_obj = step.get("request") if isinstance(step.get("request"), dict) else step
    req = build_request(request_obj, ctx, variables)
    result = execute_http(req, ctx)
    findings: list[dict[str, Any]] = []
    evidence = response_evidence(req, result)
    evidence["phase"] = phase
    if step.get("name"):
        evidence["name"] = str(step["name"])

    if result.error:
        findings.append(
            {
                "code": "request_error",
                "message": f"{req.method} {req.url} failed: {result.error}",
                "phase": phase,
                "evidence": evidence,
            }
        )
        return evidence, findings, result

    if "extract" in step:
        try:
            apply_extract(result, step["extract"], variables)
        except HarnessError as exc:
            findings.append(
                {
                    "code": "extract_failed",
                    "message": str(exc),
                    "phase": phase,
                    "evidence": evidence,
                }
            )

    if "expect_status" in step:
        expected = status_list(render(step["expect_status"], variables, "expect_status"))
        if result.status not in expected:
            findings.append(
                {
                    "code": "unexpected_status",
                    "message": f"{req.method} {req.url} returned {result.status}; expected {expected}",
                    "phase": phase,
                    "evidence": evidence,
                }
            )

    for path, raw_expected in (step.get("assert_json") or {}).items():
        expected = render(raw_expected, variables, f"assert_json.{path}")
        try:
            actual = extract_path(result.json_body, str(path))
        except (KeyError, IndexError) as exc:
            actual = f"<missing: {exc}>"
        if actual != expected:
            findings.append(
                {
                    "code": "assert_json_mismatch",
                    "message": f"JSON path {path!r} was {actual!r}; expected {expected!r}",
                    "phase": phase,
                    "evidence": evidence,
                }
            )

    if "assert_count" in step:
        count_spec = render(step["assert_count"], variables, "assert_count")
        if not isinstance(count_spec, dict) or "path" not in count_spec:
            raise HarnessError("assert_count must be an object with path")
        try:
            items = extract_path(result.json_body, str(count_spec["path"]))
            if not isinstance(items, list):
                raise KeyError(f"value at {count_spec['path']!r} is not a list")
            where = count_spec.get("where") or {}
            matched = [
                item
                for item in items
                if isinstance(item, dict) and all(item.get(k) == v for k, v in where.items())
            ]
            actual_count = len(matched)
            ok = True
            if "equals" in count_spec:
                ok = ok and actual_count == int(count_spec["equals"])
            if "min" in count_spec:
                ok = ok and actual_count >= int(count_spec["min"])
            if "max" in count_spec:
                ok = ok and actual_count <= int(count_spec["max"])
            if not ok:
                findings.append(
                    {
                        "code": "assert_count_mismatch",
                        "message": f"count of {count_spec['path']!r} matching {where!r} was {actual_count}; spec={count_spec!r}",
                        "phase": phase,
                        "evidence": evidence,
                    }
                )
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            findings.append(
                {
                    "code": "assert_count_mismatch",
                    "message": f"count assertion failed: {exc}",
                    "phase": phase,
                    "evidence": evidence,
                }
            )

    return evidence, findings, result


def run_steps(
    steps: list[dict[str, Any]] | None,
    ctx: Context,
    variables: dict[str, Any],
    phase: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[HttpResponse]]:
    evidences: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []
    responses: list[HttpResponse] = []
    for step in steps or []:
        evidence, step_findings, result = execute_step(step, ctx, variables, phase)
        evidences.append(evidence)
        findings.extend(step_findings)
        responses.append(result)
    return evidences, findings, responses


def expand_matrix(matrix: Any) -> list[tuple[dict[str, Any], str | None]]:
    if not matrix:
        return [({}, None)]
    if not isinstance(matrix, dict):
        raise HarnessError("matrix must be an object")
    actors = matrix.get("actors")
    if actors is None:
        actor_values = [{}]
    else:
        if not isinstance(actors, list) or not actors:
            raise HarnessError("matrix.actors must be a non-empty list")
        actor_values = [{"actor": str(actor)} for actor in actors]
    vars_map = matrix.get("vars") or {}
    if not isinstance(vars_map, dict):
        raise HarnessError("matrix.vars must be an object")
    names = list(vars_map)
    value_lists = []
    for name in names:
        values = vars_map[name]
        if not isinstance(values, list) or not values:
            raise HarnessError(f"matrix.vars.{name} must be a non-empty list")
        value_lists.append(values)
    if not names:
        value_lists = [[]]
    out: list[tuple[dict[str, Any], str | None]] = []
    for actor_binding in actor_values:
        for combo in itertools.product(*value_lists):
            bindings = dict(actor_binding)
            bindings.update({name: value for name, value in zip(names, combo)})
            label = ",".join(f"{k}={v}" for k, v in bindings.items()) if bindings else None
            out.append((bindings, label))
    return out


def url_host_header(parsed: urllib.parse.SplitResult, port: int) -> str:
    host = parsed.hostname or ""
    authority = f"[{host}]" if ":" in host else host
    default = 443 if parsed.scheme == "https" else 80
    if port != default:
        authority += f":{port}"
    return authority


def build_raw_request(req: PreparedRequest, race_module: Any) -> tuple[Any, Any, str]:
    parsed = urllib.parse.urlsplit(req.url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise HarnessError(f"race request needs absolute http(s) URL, got {req.url!r}")
    try:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError as exc:
        raise HarnessError(f"invalid port in race URL {req.url!r}: {exc}") from exc
    if port < 1 or port > 65535:
        raise HarnessError(f"invalid port in race URL {req.url!r}")
    target = parsed.path or "/"
    if parsed.query:
        target += "?" + parsed.query
    headers = dict(req.headers)
    if header_lookup(headers, "transfer-encoding") is not None:
        raise HarnessError("race mode does not support Transfer-Encoding; send a concrete body")
    for name in ("host", "content-length", "connection"):
        for key in list(headers):
            if key.lower() == name:
                del headers[key]
    endpoint = race_module.Endpoint(
        scheme=parsed.scheme,
        host=parsed.hostname,
        port=port,
        host_header=url_host_header(parsed, port),
        tls=parsed.scheme == "https",
    )
    headers["Host"] = endpoint.host_header
    headers["Connection"] = "close"
    if req.body:
        headers["Content-Length"] = str(len(req.body))
    header_pairs = [(str(k).encode("latin-1"), str(v).encode("latin-1")) for k, v in headers.items()]
    raw = race_module.RawRequest(
        method=req.method,
        target=target,
        version="HTTP/1.1",
        headers=header_pairs,
        body=req.body,
    )
    return raw, endpoint, target


def run_h1_multi_request_burst(
    reqs: list[PreparedRequest],
    built: list[tuple[Any, Any, str]],
    count: int,
    ctx: Context,
    race_module: Any,
    settle_ms: float,
) -> list[dict[str, Any]]:
    """Send count H1 requests built from reqs in round-robin order with last-byte sync."""
    planned: list[dict[str, Any]] = []
    for index in range(count):
        request_index = index % len(reqs)
        raw_req, endpoint, target = built[request_index]
        wire = race_module.build_h1(raw_req, target, endpoint.host_header)
        if len(wire) < 2:
            raise HarnessError("race request is too short to synchronize")
        planned.append(
            {
                "index": index,
                "request_index": request_index,
                "endpoint": endpoint,
                "prefix": wire[:-1],
                "final": wire[-1:],
                "request_bytes": len(wire),
            }
        )
    sockets: list[Any] = []
    try:
        for item in planned:
            sockets.append(race_module.open_connection(item["endpoint"], ctx.timeout, ctx.insecure, ["http/1.1"]))
        for sock, item in zip(sockets, planned):
            sock.sendall(item["prefix"])
        if settle_ms > 0:
            time.sleep(settle_ms / 1000.0)
        t0 = time.perf_counter()
        for sock, item in zip(sockets, planned):
            sock.sendall(item["final"])
        t1 = time.perf_counter()
        send_spread_ms = (t1 - t0) * 1000.0
        with ThreadPoolExecutor(max_workers=min(count, 64)) as pool:
            futures = [
                pool.submit(race_module.read_h1_response, sock, item["index"], ctx.timeout, 4096, t1)
                for sock, item in zip(sockets, planned)
            ]
            records = [future.result() for future in futures]
        for record, item in zip(records, planned):
            record["round"] = 1
            record["request_bytes"] = item["request_bytes"]
            record["send_spread_ms"] = round(send_spread_ms, 3)
            record["request_index"] = item["request_index"]
        return records
    finally:
        for sock in sockets:
            try:
                sock.close()
            except OSError:
                pass


def summarize_statuses(records: list[dict[str, Any]], success_statuses: set[int]) -> tuple[dict[str, int], int]:
    counts = Counter(str(record.get("status")) for record in records)
    successes = sum(1 for record in records if record.get("status") in success_statuses)
    return dict(counts), successes


def duration_stats(records: list[dict[str, Any]]) -> dict[str, float | None]:
    durations = sorted(float(r["duration_ms"]) for r in records if isinstance(r.get("duration_ms"), (int, float)))
    if not durations:
        return {"min": None, "median": None, "max": None}
    mid = len(durations) // 2
    median = durations[mid] if len(durations) % 2 else (durations[mid - 1] + durations[mid]) / 2.0
    return {
        "min": round(durations[0], 3),
        "median": round(median, 3),
        "max": round(durations[-1], 3),
    }


def race_summary(
    records: list[dict[str, Any]],
    success_statuses: set[int],
    limit: int = 3,
    request_labels: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    counts, successes = summarize_statuses(records, success_statuses)
    samples = []
    for record in records[:limit]:
        samples.append(
            {
                "status": record.get("status"),
                "duration_ms": record.get("duration_ms"),
                "error": record.get("error"),
                "body_preview": str(record.get("body_preview", ""))[:200],
            }
        )
    summary: dict[str, Any] = {
        "status_counts": counts,
        "success_count": successes,
        "duration_ms": duration_stats(records),
        "sample_responses": samples,
    }
    if request_labels is not None:
        by_request = []
        for index, label in enumerate(request_labels):
            subset = [record for record in records if record.get("request_index") == index]
            subset_counts, subset_successes = summarize_statuses(subset, success_statuses)
            by_request.append(
                {
                    "index": index,
                    **label,
                    "status_counts": subset_counts,
                    "success_count": subset_successes,
                }
            )
        summary["by_request"] = by_request
    return summary


def run_race_attempt(
    test: dict[str, Any],
    ctx: Context,
    variables: dict[str, Any],
    race_module: Any,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    attempt: dict[str, Any] = {"variant": None, "kind": "race"}
    findings: list[dict[str, Any]] = []

    setup_evidence, setup_findings, _ = run_steps(test.get("setup"), ctx, variables, "setup")
    attempt["setup"] = setup_evidence
    if setup_findings:
        findings.extend(setup_findings)
        attempt["aborted"] = "setup_failed"
        return findings, attempt

    success_statuses_raw = test.get("success_statuses", DEFAULT_SUCCESS_STATUSES)
    success_statuses = set(status_list(render(success_statuses_raw, variables, "success_statuses")))
    baseline_info: dict[str, Any] | None = None
    baseline = test.get("baseline")
    request_spec = test.get("request")
    requests_spec = test.get("requests")
    multi_request = requests_spec is not None
    if multi_request:
        if request_spec is not None:
            raise HarnessError("race test must use either request or requests, not both")
        if baseline is not None:
            raise HarnessError("multi-request race does not support baseline; use max_success")
        if not isinstance(requests_spec, list) or len(requests_spec) < 2 or not all(isinstance(item, dict) for item in requests_spec):
            raise HarnessError("race requests must be a list of at least two request objects")
    elif not isinstance(request_spec, dict):
        raise HarnessError("race test needs a request object or a requests list")
    if baseline is not None:
        if not isinstance(baseline, dict) or not isinstance(baseline.get("request"), dict):
            raise HarnessError("race baseline must be an object with request")
        b_setup_ev, b_setup_findings, _ = run_steps(baseline.get("setup"), ctx, variables, "baseline_setup")
        attempt["baseline_setup"] = b_setup_ev
        findings.extend(b_setup_findings)
        b_ev, b_findings, b_result = execute_step(baseline["request"], ctx, variables, "baseline")
        attempt["baseline"] = b_ev
        findings.extend(b_findings)
        baseline_success = 1 if b_result.status in success_statuses else 0
        baseline_info = {
            "status": b_result.status,
            "success_count": baseline_success,
            "status_counts": {str(b_result.status): 1} if b_result.status is not None else {},
        }

    if multi_request:
        reqs = [build_request(item, ctx, variables) for item in requests_spec]
        attempt["requests"] = [
            {
                "actor": req.actor,
                "method": req.method,
                "url": req.url,
                "headers": redact_headers(req.headers),
                "body_preview": preview_bytes(req.body, 4096),
            }
            for req in reqs
        ]
        attempt["multi_request"] = True
    else:
        reqs = [build_request(request_spec, ctx, variables)]
        req = reqs[0]
        attempt["request"] = {
            "actor": req.actor,
            "method": req.method,
            "url": req.url,
            "headers": redact_headers(req.headers),
            "body_preview": preview_bytes(req.body, 4096),
        }
    try:
        default_count = len(reqs) if multi_request else 20
        count = int(render(test.get("count", default_count), variables, "count"))
        if not 2 <= count <= race_module.MAX_COUNT:
            raise HarnessError(f"race count must be between 2 and {race_module.MAX_COUNT}")
        if multi_request and count < len(reqs):
            raise HarnessError("race count must be at least the number of request variants")
        mode = str(render(test.get("mode", "h1"), variables, "mode")).lower()
        if mode not in {"h1", "h2"}:
            raise HarnessError("race mode must be h1 or h2")
        if multi_request and mode != "h1":
            raise HarnessError("multi-request race supports mode h1 only")
        settle_ms = float(render(test.get("settle_ms", 20.0), variables, "settle_ms"))
        if multi_request:
            built = [build_raw_request(req_item, race_module) for req_item in reqs]
            records = run_h1_multi_request_burst(reqs, built, count, ctx, race_module, settle_ms)
        else:
            raw, endpoint, target = build_raw_request(reqs[0], race_module)
            if mode == "h2" and not endpoint.tls:
                raise HarnessError("h2 race mode requires an https endpoint (ALPN h2)")
            args = argparse.Namespace(
                mode=mode,
                count=count,
                rounds=1,
                timeout=ctx.timeout,
                settle_ms=settle_ms,
                max_body=4096,
                insecure=ctx.insecure,
                quiet=True,
            )
            records = race_module.run_h1(args, raw, endpoint, target) if mode == "h1" else race_module.run_h2(args, raw, endpoint, target)
    except SystemExit as exc:
        findings.append({"code": "race_error", "message": str(exc.code or exc), "phase": "race"})
        attempt["race"] = {"error": str(exc.code or exc)}
        return findings, attempt
    except (HarnessError, ValueError, OSError) as exc:
        findings.append({"code": "race_error", "message": f"{type(exc).__name__}: {exc}", "phase": "race"})
        attempt["race"] = {"error": f"{type(exc).__name__}: {exc}"}
        return findings, attempt

    labels = [{"actor": req_item.actor, "method": req_item.method, "url": req_item.url} for req_item in reqs] if multi_request else None
    summary = race_summary(records, success_statuses, request_labels=labels)
    summary.update({"mode": mode, "count": count})
    if multi_request:
        summary.update({"multi_request": True, "request_count": len(reqs)})
    if baseline_info is not None:
        summary["baseline_success_count"] = baseline_info["success_count"]
        summary["baseline_status"] = baseline_info["status"]
        summary["diverged"] = summary["success_count"] > baseline_info["success_count"]
    attempt["race"] = summary

    max_success = test.get("max_success")
    if max_success is not None:
        limit = int(render(max_success, variables, "max_success"))
        if summary["success_count"] > limit:
            findings.append(
                {
                    "code": "race_success_limit",
                    "message": (
                        f"{summary['success_count']} of {count} concurrent requests were successful "
                        f"(allowed at most {limit}); statuses={summary['status_counts']}"
                    ),
                    "phase": "race",
                    "evidence": {"race": summary},
                }
            )
    elif baseline_info is not None and summary["success_count"] > baseline_info["success_count"]:
        findings.append(
            {
                "code": "race_diverges_from_baseline",
                "message": (
                    f"concurrent burst produced {summary['success_count']} successful responses vs "
                    f"baseline {baseline_info['success_count']}; statuses={summary['status_counts']}"
                ),
                "phase": "race",
                "evidence": {"race": summary},
            }
        )

    verify_ev, verify_findings, _ = run_steps(test.get("verify"), ctx, variables, "verify")
    attempt["verify"] = verify_ev
    findings.extend(verify_findings)
    return findings, attempt


def run_sequence_attempt(
    test: dict[str, Any],
    ctx: Context,
    variables: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    attempt: dict[str, Any] = {"variant": None, "kind": "sequence"}
    findings: list[dict[str, Any]] = []
    setup_ev, setup_findings, _ = run_steps(test.get("setup"), ctx, variables, "setup")
    attempt["setup"] = setup_ev
    if setup_findings:
        findings.extend(setup_findings)
        attempt["aborted"] = "setup_failed"
        return findings, attempt
    steps_ev, steps_findings, _ = run_steps(test.get("steps"), ctx, variables, "action")
    attempt["steps"] = steps_ev
    findings.extend(steps_findings)
    verify_ev, verify_findings, _ = run_steps(test.get("verify"), ctx, variables, "verify")
    attempt["verify"] = verify_ev
    findings.extend(verify_findings)
    return findings, attempt


def run_test(test: dict[str, Any], ctx: Context, race_module: Any, base_run_id: str) -> dict[str, Any]:
    if not isinstance(test, dict):
        raise HarnessError("test must be an object")
    test_id = str(test.get("id", "")).strip()
    if not test_id:
        raise HarnessError("test needs a non-empty id")
    kind = test.get("kind", "sequence")
    if kind not in {"sequence", "race"}:
        raise HarnessError(f"{test_id}: kind must be sequence or race")
    report: dict[str, Any] = {
        "id": test_id,
        "kind": kind,
        "description": test.get("description", ""),
        "status": "pass",
        "findings": [],
        "attempts": [],
    }
    cross_test_vars = dict(test.get("vars") or {})
    if not isinstance(cross_test_vars, dict):
        raise HarnessError(f"{test_id}: vars must be an object")
    variants = expand_matrix(test.get("matrix"))
    for index, (bindings, label) in enumerate(variants, start=1):
        suffix = f"-v{index}" if test.get("matrix") else ""
        variables: dict[str, Any] = {
            "run_id": base_run_id + suffix,
            "variant_index": index,
            **cross_test_vars,
            **bindings,
        }
        if kind == "race":
            findings, attempt = run_race_attempt(test, ctx, variables, race_module)
        else:
            findings, attempt = run_sequence_attempt(test, ctx, variables)
        if label is not None:
            attempt["variant"] = label
            for finding in findings:
                finding["variant"] = label
        report["attempts"].append(attempt)
        report["findings"].extend(findings)
    if report["findings"]:
        report["status"] = "finding"
    return report


def load_spec(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in {".yaml", ".yml"}:
        if yaml is None:
            raise HarnessError("YAML spec requires PyYAML; use JSON or install pyyaml")
        try:
            data = yaml.safe_load(text)
        except Exception as exc:  # noqa: BLE001
            raise HarnessError(f"cannot parse YAML spec {path}: {exc}") from exc
    else:
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise HarnessError(f"cannot parse JSON spec {path}: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("tests"), list):
        raise HarnessError("spec must be an object with a tests list")
    return data


def normalize_actors(raw: Any) -> dict[str, dict[str, str]]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise HarnessError("actors must be an object")
    out: dict[str, dict[str, str]] = {}
    for name, value in raw.items():
        if isinstance(value, dict) and isinstance(value.get("headers"), dict):
            headers = value["headers"]
        elif isinstance(value, dict):
            headers = value
        else:
            raise HarnessError(f"actor {name!r} must be an object of headers")
        out[str(name)] = {str(k): str(v) for k, v in headers.items()}
    return out


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run invariant and race tests from a workflow spec with actor sessions.",
    )
    parser.add_argument("--spec", required=True, help="JSON or YAML test spec")
    parser.add_argument("--session", help="session JSON from session-ingest.py")
    parser.add_argument("--base-url", help="override spec/session base URL")
    parser.add_argument("--output", help="write JSON report here")
    parser.add_argument("--timeout", type=float, default=10.0, help="per-request timeout seconds (default 10)")
    parser.add_argument("--insecure", action="store_true", help="skip TLS certificate verification (test endpoints)")
    parser.add_argument("--only", action="append", default=[], help="run only the named test id (repeatable)")
    parser.add_argument("--fail-on-finding", action="store_true", help="exit 3 when any invariant fails")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.timeout <= 0:
        raise SystemExit("--timeout must be > 0")
    try:
        spec = load_spec(Path(args.spec))
        session: dict[str, Any] = {}
        if args.session:
            try:
                session = json.loads(Path(args.session).read_text(encoding="utf-8"))
            except Exception as exc:  # noqa: BLE001
                raise HarnessError(f"cannot read session {args.session}: {exc}") from exc
        actors = normalize_actors(session.get("actors"))
        actors.update(normalize_actors(spec.get("actors")))
        base_url = (args.base_url or spec.get("base_url") or session.get("base_url") or "").rstrip("/")
        if not base_url:
            raise HarnessError("base URL is required (--base-url, spec.base_url, or session.base_url)")

        context = ssl.create_default_context()
        if args.insecure:
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
        opener = urllib.request.build_opener(
            NoRedirect(),
            urllib.request.HTTPSHandler(context=context),
        )
        ctx = Context(base_url=base_url, actors=actors, timeout=args.timeout, insecure=args.insecure, opener=opener)
        race_module = load_race_tester()

        only = set(args.only)
        tests = spec["tests"]
        if only:
            tests = [test for test in tests if str(test.get("id")) in only]
            missing = only - {str(test.get("id")) for test in tests}
            if missing:
                raise HarnessError(f"--only references unknown tests: {', '.join(sorted(missing))}")

        started = now_iso()
        base_run_id = str(int(time.time())) + "-" + secrets.token_hex(3)
        report = Report(spec_name=str(spec.get("name", Path(args.spec).name)), started_at=started)
        for test in tests:
            test_report = run_test(test, ctx, race_module, base_run_id)
            report.tests.append(test_report)
            line = f"[{test_report['status'].upper()}] {test_report['id']}"
            if test_report["findings"]:
                codes = sorted({f["code"] for f in test_report["findings"]})
                line += f" findings={len(test_report['findings'])} codes={','.join(codes)}"
            print(line)
            for attempt in test_report["attempts"]:
                race_data = attempt.get("race")
                if isinstance(race_data, dict) and "status_counts" in race_data:
                    extra = f" baseline_success={race_data.get('baseline_success_count')}" if "baseline_success_count" in race_data else ""
                    print(
                        f"  race[{race_data.get('mode')}] count={race_data.get('count')} "
                        f"success={race_data.get('success_count')} statuses={race_data['status_counts']}{extra}"
                    )
        data = report.to_dict()
        data["base_url"] = base_url
        data["actors"] = sorted(actors)
        data["finished_at"] = now_iso()
        if args.output:
            output = Path(args.output)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
            print(f"report: {output}")
        summary = data["summary"]
        print(
            f"summary: tests={summary['tests']} tests_with_findings={summary['tests_with_findings']} "
            f"findings={summary['findings']}"
        )
        print("Reminder: findings are invariant violations observed in this run; verify server state, baseline and impact before reporting.")
        if args.fail_on_finding and summary["findings"]:
            return 3
        return 0
    except HarnessError as exc:
        print(f"logic-harness: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
