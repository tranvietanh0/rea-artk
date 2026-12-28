#!/usr/bin/env python3
"""End-to-end benchmark for session-ingest.py + logic-harness.py against the local lab.

The same harness spec is executed against:
- a freshly started vulnerable lab server (expected to surface all nine flawed flows)
- a freshly started --safe lab server (expected to surface zero invariant violations)

The benchmark also injects real HAR captures through session-ingest.py so session
extraction and raw request export are exercised, not mocked.
"""

from __future__ import annotations

import argparse
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
TOOLKIT = HERE.parent.parent
SESSION_INGEST = TOOLKIT / "tools" / "web" / "session-ingest.py"
HARNESS = TOOLKIT / "tools" / "web" / "logic-harness.py"
APP = HERE / "app.py"
SPEC = HERE / "spec.json"

EXPECTED = {
    "idor-read-order": {"unexpected_status"},
    "unauthorized-approve": {"unexpected_status"},
    "mass-assignment-admin": {"assert_json_mismatch"},
    "coupon-race": {"race_success_limit"},
    "refund-over-amount": {"assert_json_mismatch"},
    "refund-pending-order": {"assert_json_mismatch"},
    "cancel-approved-order": {"assert_json_mismatch"},
    "transfer-race": {"race_success_limit"},
    "refund-cancel-race": {"race_success_limit"},
}
RACE_CHECKS = {
    "coupon-race": {"baseline": True, "vulnerable_min_success": 2, "safe_success": 1},
    "transfer-race": {"baseline": True, "vulnerable_min_success": 2, "safe_success": 1},
    "refund-cancel-race": {"baseline": False, "multi": True, "vulnerable_min_success": 2, "safe_success": 1},
}
ACTORS = {
    "alice": "alice-pass-123",
    "bob": "bob-pass-123",
    "carol": "carol-pass-123",
    "dave": "dave-pass-123",
    "admin": "admin-pass-123",
}


def free_ports(count: int) -> list[int]:
    sockets = []
    ports: list[int] = []
    try:
        for _ in range(count):
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.bind(("127.0.0.1", 0))
            sockets.append(sock)
            ports.append(sock.getsockname()[1])
    finally:
        for sock in sockets:
            sock.close()
    return ports


def post_json(url: str, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8") or "{}")


def wait_health(base_url: str, proc: subprocess.Popen[Any], log_path: Path, expected_mode: str) -> None:
    deadline = time.time() + 8
    last_error = ""
    while time.time() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"lab server exited early ({proc.returncode}): {log_path.read_text(errors='replace')}")
        try:
            with urllib.request.urlopen(base_url + "/api/health", timeout=0.5) as response:
                data = json.loads(response.read().decode("utf-8"))
            if response.status == 200 and data.get("status") == "ok" and data.get("mode") == expected_mode:
                return
            last_error = f"unexpected health payload: {data!r}"
        except Exception as exc:  # noqa: BLE001
            last_error = f"{type(exc).__name__}: {exc}"
        time.sleep(0.1)
    raise RuntimeError(f"lab server did not become healthy: {last_error}; log: {log_path.read_text(errors='replace')}")


def make_har(base_url: str, actor: str, token: str) -> dict[str, Any]:
    now = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())
    return {
        "log": {
            "version": "1.2",
            "creator": {"name": "artk-business-logic-benchmark", "version": "1.0"},
            "entries": [
                {
                    "startedDateTime": now,
                    "time": 1,
                    "request": {
                        "method": "GET",
                        "url": base_url + "/api/me",
                        "httpVersion": "HTTP/1.1",
                        "cookies": [{"name": "lab_actor", "value": actor}],
                        "headers": [
                            {"name": "Authorization", "value": f"Bearer {token}"},
                            {"name": "Accept", "value": "application/json"},
                        ],
                        "queryString": [],
                        "headersSize": -1,
                        "bodySize": 0,
                    },
                    "response": {
                        "status": 200,
                        "statusText": "OK",
                        "httpVersion": "HTTP/1.1",
                        "cookies": [],
                        "headers": [{"name": "Content-Type", "value": "application/json"}],
                        "content": {"size": 0, "mimeType": "application/json"},
                        "redirectURL": "",
                        "headersSize": -1,
                        "bodySize": 0,
                    },
                    "cache": {},
                    "timings": {"send": 0, "wait": 1, "receive": 0},
                }
            ],
        }
    }


def build_session(base_url: str, workdir: Path) -> Path:
    capture_dir = workdir / "captures"
    capture_dir.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, str(SESSION_INGEST)]
    for actor, password in ACTORS.items():
        status, payload = post_json(base_url + "/api/login", {"username": actor, "password": password})
        if status != 200 or not payload.get("token"):
            raise RuntimeError(f"login failed for {actor}: status={status}")
        har_path = capture_dir / f"{actor}.har"
        har_path.write_text(json.dumps(make_har(base_url, actor, payload["token"])), encoding="utf-8")
        cmd.extend(["--har", f"{actor}={har_path}"])
    session_path = workdir / "session.json"
    requests_dir = workdir / "requests"
    cmd.extend(["--base-url", base_url, "--output", str(session_path), "--extract-requests", str(requests_dir)])
    ingest = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if ingest.returncode != 0:
        raise RuntimeError(f"session-ingest failed: {ingest.stderr or ingest.stdout}")

    session = json.loads(session_path.read_text(encoding="utf-8"))
    for actor in ACTORS:
        headers = {k.lower(): v for k, v in session.get("actors", {}).get(actor, {}).get("headers", {}).items()}
        if "authorization" not in headers or "cookie" not in headers:
            raise RuntimeError(f"session-ingest missed Authorization/Cookie for {actor}: keys={sorted(headers)}")
    manifest = json.loads((requests_dir / "manifest.json").read_text(encoding="utf-8"))
    if len(manifest) != len(ACTORS) or not all((requests_dir / item["file"]).is_file() for item in manifest):
        raise RuntimeError("session-ingest raw request export is incomplete")
    return session_path


def run_harness(base_url: str, session_path: Path, report_path: Path) -> tuple[dict[str, Any], str, str]:
    cmd = [
        sys.executable,
        str(HARNESS),
        "--spec",
        str(SPEC),
        "--session",
        str(session_path),
        "--base-url",
        base_url,
        "--output",
        str(report_path),
        "--timeout",
        "10",
    ]
    run = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    if run.returncode != 0:
        raise RuntimeError(f"logic-harness failed ({run.returncode}): {run.stderr or run.stdout}")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    return report, run.stdout, run.stderr


def analyze(
    report: dict[str, Any],
    expected: dict[str, set[str]],
    race_checks: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    tests = {test["id"]: test for test in report["tests"]}
    detected: list[str] = []
    missing_codes: dict[str, list[str]] = {}
    details: dict[str, Any] = {}
    for test_id, test in tests.items():
        codes = {finding.get("code") for finding in test.get("findings", [])}
        details[test_id] = {
            "status": test["status"],
            "finding_count": len(test.get("findings", [])),
            "codes": sorted(code for code in codes if code),
        }
        if test["status"] == "finding":
            detected.append(test_id)
        expected_codes = expected.get(test_id)
        if expected_codes:
            missing = sorted(expected_codes - codes)
            if missing:
                missing_codes[test_id] = missing
        elif codes:
            missing_codes[test_id] = []
    missed = sorted(set(expected) - set(detected))
    false_positives = sorted(set(detected) - set(expected))
    race_ok = True
    race_stats: dict[str, Any] = {}
    for test_id, rule in (race_checks or {}).items():
        test = tests.get(test_id)
        attempts = test.get("attempts", []) if test else []
        race = attempts[0].get("race", {}) if attempts and isinstance(attempts[0], dict) else {}
        success_count = race.get("success_count")
        baseline_success = race.get("baseline_success_count")
        stats = {
            "success_count": success_count,
            "status_counts": race.get("status_counts"),
            "baseline_success_count": baseline_success,
            "diverged": race.get("diverged"),
            "mode": race.get("mode"),
            "multi_request": bool(race.get("multi_request")),
            "by_request": race.get("by_request"),
        }
        ok = test is not None
        if expected:
            ok = ok and isinstance(success_count, int) and success_count >= int(rule.get("vulnerable_min_success", 2))
            if rule.get("baseline"):
                ok = ok and baseline_success == 1 and race.get("diverged") is True
            if rule.get("multi"):
                ok = ok and bool(race.get("multi_request")) and bool(race.get("by_request"))
        else:
            ok = ok and test.get("status") == "pass" and success_count == int(rule.get("safe_success", 1))
            if rule.get("baseline"):
                ok = ok and baseline_success == 1 and race.get("diverged") is False
        stats["ok"] = bool(ok)
        race_stats[test_id] = stats
        race_ok = race_ok and bool(ok)
    passed = not missed and not false_positives and not missing_codes and race_ok
    return {
        "passed": passed,
        "expected_tests": sorted(expected),
        "detected_tests": sorted(detected),
        "missed_tests": missed,
        "false_positives": false_positives,
        "missing_expected_codes": missing_codes,
        "race_check_passed": race_ok,
        "race": race_stats.get("coupon-race", {}),
        "races": race_stats,
        "tests": details,
    }


def start_lab(port: int, safe: bool, log_path: Path) -> subprocess.Popen[Any]:
    cmd = [sys.executable, str(APP), "--port", str(port), "--delay", "0.18"]
    if safe:
        cmd.append("--safe")
    log = log_path.open("w", encoding="utf-8")
    proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT)
    proc._artk_log = log  # type: ignore[attr-defined]
    return proc


def stop_lab(proc: subprocess.Popen[Any] | None) -> None:
    if proc is None:
        return
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
    log = getattr(proc, "_artk_log", None)
    if log is not None:
        log.close()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Benchmark session-ingest.py + logic-harness.py on the local vulnerable/safe lab.")
    parser.add_argument("--output", help="write benchmark summary JSON")
    parser.add_argument("--artifacts-dir", help="keep generated HARs/session/reports here instead of a temp directory")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.artifacts_dir:
        workdir = Path(args.artifacts_dir).resolve()
        if workdir.exists():
            shutil.rmtree(workdir)
        workdir.mkdir(parents=True, exist_ok=True)
        temp_ctx = None
    else:
        temp_ctx = tempfile.TemporaryDirectory(prefix="artk-bizlogic-")
        workdir = Path(temp_ctx.name)

    summary: dict[str, Any] = {"spec": str(SPEC), "runs": {}}
    exit_code = 1
    try:
        ports = free_ports(2)
        vulnerable_proc: subprocess.Popen[Any] | None = None
        safe_proc: subprocess.Popen[Any] | None = None
        try:
            vulnerable_dir = workdir / "vulnerable"
            safe_dir = workdir / "safe"
            vulnerable_dir.mkdir(parents=True, exist_ok=True)
            safe_dir.mkdir(parents=True, exist_ok=True)

            vulnerable_url = f"http://127.0.0.1:{ports[0]}"
            vulnerable_proc = start_lab(ports[0], False, vulnerable_dir / "server.log")
            wait_health(vulnerable_url, vulnerable_proc, vulnerable_dir / "server.log", "vulnerable")
            session_path = build_session(vulnerable_url, vulnerable_dir)
            report, harness_stdout, harness_stderr = run_harness(
                vulnerable_url, session_path, vulnerable_dir / "report.json"
            )
            summary["runs"]["vulnerable"] = {
                "base_url": vulnerable_url,
                "analyzed": analyze(report, EXPECTED, RACE_CHECKS),
                "summary": report["summary"],
            }
            (vulnerable_dir / "harness.log").write_text(harness_stdout + harness_stderr, encoding="utf-8")

            safe_url = f"http://127.0.0.1:{ports[1]}"
            safe_proc = start_lab(ports[1], True, safe_dir / "server.log")
            wait_health(safe_url, safe_proc, safe_dir / "server.log", "safe")
            safe_session = build_session(safe_url, safe_dir)
            safe_report, safe_stdout, safe_stderr = run_harness(
                safe_url, safe_session, safe_dir / "report.json"
            )
            summary["runs"]["safe"] = {
                "base_url": safe_url,
                "analyzed": analyze(safe_report, {}, RACE_CHECKS),
                "summary": safe_report["summary"],
            }
            (safe_dir / "harness.log").write_text(safe_stdout + safe_stderr, encoding="utf-8")

            vulnerable_ok = summary["runs"]["vulnerable"]["analyzed"]["passed"]
            safe_ok = summary["runs"]["safe"]["analyzed"]["passed"]
            summary["passed"] = bool(vulnerable_ok and safe_ok)
            exit_code = 0 if summary["passed"] else 1

            print("business-logic harness benchmark")
            for label in ("vulnerable", "safe"):
                analyzed = summary["runs"][label]["analyzed"]
                print(
                    f"{label}: {'PASS' if analyzed['passed'] else 'FAIL'} "
                    f"expected={len(analyzed['expected_tests'])} detected={len(analyzed['detected_tests'])} "
                    f"missed={len(analyzed['missed_tests'])} false_positives={len(analyzed['false_positives'])} "
                    f"race_success={analyzed['race'].get('success_count')} "
                    f"baseline={analyzed['race'].get('baseline_success_count')} "
                    f"diverged={analyzed['race'].get('diverged')}"
                )
                for test_id, info in sorted(analyzed["tests"].items()):
                    print(f"  {test_id}: {info['status']} findings={info['finding_count']} codes={','.join(info['codes']) or '-'}")
                if analyzed["missing_expected_codes"]:
                    print(f"  missing expected codes: {analyzed['missing_expected_codes']}")
                for race_id, race_info in sorted(analyzed["races"].items()):
                    print(
                        f"  race {race_id}: ok={race_info['ok']} success={race_info['success_count']} "
                        f"baseline={race_info['baseline_success_count']} diverged={race_info['diverged']} "
                        f"statuses={race_info['status_counts']} multi={race_info['multi_request']}"
                    )
            print("result:", "PASS" if summary["passed"] else "FAIL")
        finally:
            stop_lab(vulnerable_proc)
            stop_lab(safe_proc)
    except Exception as exc:  # noqa: BLE001
        summary["passed"] = False
        summary["error"] = f"{type(exc).__name__}: {exc}"
        print(f"benchmark error: {summary['error']}", file=sys.stderr)
        exit_code = 1
    finally:
        if args.output:
            output = Path(args.output)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
            print(f"summary: {output}")
        if temp_ctx is not None:
            temp_ctx.cleanup()
        elif args.artifacts_dir:
            print(f"artifacts kept in: {workdir} (contains live lab tokens from the benchmark run)")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
