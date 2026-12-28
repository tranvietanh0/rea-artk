import base64
import importlib.util
import json
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SESSION_INGEST = ROOT / "tools" / "web" / "session-ingest.py"
HARNESS = ROOT / "tools" / "web" / "logic-harness.py"
LAB_APP = ROOT / "lab" / "business-logic" / "app.py"


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(name, None)
        raise
    return module


class SessionIngestTests(unittest.TestCase):
    def test_har_base64_cookie_and_raw_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            body = b"code=SAVE10&note=hello"
            har = {
                "log": {
                    "version": "1.2",
                    "entries": [
                        {
                            "request": {
                                "method": "POST",
                                "url": "https://shop.example.test/api/redeem?x=1",
                                "headers": [
                                    {"name": "Authorization", "value": "Bearer alice-token"},
                                    {"name": "Content-Type", "value": "application/x-www-form-urlencoded"},
                                ],
                                "cookies": [{"name": "sid", "value": "alice-cookie"}],
                                "postData": {
                                    "mimeType": "application/x-www-form-urlencoded",
                                    "text": base64.b64encode(body).decode("ascii"),
                                    "encoding": "base64",
                                },
                            },
                            "response": {"status": 200},
                        },
                        {
                            "request": {
                                "method": "GET",
                                "url": "https://shop.example.test/api/me",
                                "headers": [{"name": "Authorization", "value": "Bearer alice-token"}],
                            },
                            "response": {"status": 200},
                        },
                    ],
                }
            }
            har_path = tmp_path / "alice.har"
            har_path.write_text(json.dumps(har), encoding="utf-8")
            output = tmp_path / "session.json"
            requests_dir = tmp_path / "requests"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SESSION_INGEST),
                    "--har",
                    f"alice={har_path}",
                    "--cookie",
                    "alice=theme=dark",
                    "--header",
                    "alice=X-CSRF-Token: csrf-123",
                    "--output",
                    str(output),
                    "--extract-requests",
                    str(requests_dir),
                ],
                capture_output=True,
                text=True,
                timeout=20,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            self.assertNotIn("alice-token", proc.stdout)
            session = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(session["base_url"], "https://shop.example.test")
            self.assertEqual(len(session["flows"]), 2)
            headers = {k.lower(): v for k, v in session["actors"]["alice"]["headers"].items()}
            self.assertEqual(headers["authorization"], "Bearer alice-token")
            self.assertEqual(headers["cookie"], "sid=alice-cookie; theme=dark")
            self.assertEqual(headers["x-csrf-token"], "csrf-123")
            flow = session["flows"][0]
            self.assertEqual(flow["path"], "/api/redeem?x=1")
            self.assertEqual(flow["body_text"], body.decode())
            manifest = json.loads((requests_dir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(len(manifest), 2)
            raw = (requests_dir / manifest[0]["file"]).read_bytes()
            self.assertTrue(raw.startswith(b"POST /api/redeem?x=1 HTTP/1.1\r\n"))
            self.assertIn(b"Host: shop.example.test\r\n", raw)
            self.assertIn(b"Cookie: sid=alice-cookie; theme=dark\r\n", raw)
            self.assertIn(f"Content-Length: {len(body)}".encode(), raw)
            self.assertTrue(raw.endswith(b"\r\n\r\n" + body))

    def test_binary_har_body_and_burp_xml(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            binary = b"\x00\xff\x10payload"
            har = {
                "log": {
                    "entries": [
                        {
                            "request": {
                                "method": "POST",
                                "url": "https://bin.example.test/upload",
                                "headers": [{"name": "Authorization", "value": "Bearer bin-token"}],
                                "postData": {"text": base64.b64encode(binary).decode("ascii"), "encoding": "base64"},
                            }
                        }
                    ]
                }
            }
            har_path = tmp_path / "bin.har"
            har_path.write_text(json.dumps(har), encoding="utf-8")

            raw_bob = b"GET /api/orders/ord-1 HTTP/1.1\r\nHost: shop.example.test\r\nCookie: bob_sid=bob-cookie\r\n\r\n"
            raw_carol = b"GET /api/wallet HTTP/1.1\r\nHost: shop.example.test\r\nCookie: carol_sid=carol-cookie\r\n\r\n"
            burp_plain = raw_bob.decode("latin-1")
            burp_xml = f"""<?xml version="1.0"?>
<items>
  <item><request base64="true">{base64.b64encode(raw_carol).decode("ascii")}</request></item>
  <item><request>{burp_plain}</request></item>
</items>"""
            xml_path = tmp_path / "burp.xml"
            xml_path.write_bytes(burp_xml.encode("utf-8"))

            output = tmp_path / "session.json"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SESSION_INGEST),
                    "--har",
                    f"bin={har_path}",
                    "--burp",
                    f"bob={xml_path}",
                    "--output",
                    str(output),
                ],
                capture_output=True,
                text=True,
                timeout=20,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            session = json.loads(output.read_text(encoding="utf-8"))
            bin_flow = next(f for f in session["flows"] if f["actor"] == "bin")
            self.assertEqual(base64.b64decode(bin_flow["body_b64"]), binary)
            bob_headers = {k.lower(): v for k, v in session["actors"]["bob"]["headers"].items()}
            self.assertEqual(bob_headers["cookie"], "bob_sid=bob-cookie")
            self.assertEqual(len([f for f in session["flows"] if f["actor"] == "bob"]), 2)

    def test_raw_request_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            raw_dir = tmp_path / "raw"
            raw_dir.mkdir()
            (raw_dir / "01.http").write_bytes(
                b"POST /api/orders HTTP/1.1\r\nHost: api.example.test\r\n"
                b"Authorization: Bearer raw-token\r\nContent-Type: application/json\r\n\r\n"
                b'{"amount": 5}'
            )
            output = tmp_path / "session.json"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SESSION_INGEST),
                    "--raw",
                    f"rawuser={raw_dir}",
                    "--output",
                    str(output),
                ],
                capture_output=True,
                text=True,
                timeout=20,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            session = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(session["base_url"], "http://api.example.test")
            self.assertEqual(session["flows"][0]["body_text"], '{"amount": 5}')
            self.assertEqual(
                {k.lower(): v for k, v in session["actors"]["rawuser"]["headers"].items()}["authorization"],
                "Bearer raw-token",
            )


class HarnessHelperTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.harness = load_module(HARNESS, "artk_logic_harness_test")

    def test_expand_matrix_cartesian_product(self):
        variants = self.harness.expand_matrix({"actors": ["alice", "bob"], "vars": {"role": ["admin", "superadmin"]}})
        self.assertEqual(len(variants), 4)
        self.assertEqual(variants[0][0], {"actor": "alice", "role": "admin"})
        self.assertEqual(variants[3][0], {"actor": "bob", "role": "superadmin"})
        self.assertEqual(self.harness.expand_matrix(None), [({}, None)])

    def test_render_preserves_whole_value_type_and_rejects_missing(self):
        variables = {"order_id": "ord-1", "amount": 42}
        self.assertEqual(self.harness.render("{{amount}}", variables), 42)
        self.assertEqual(self.harness.render("order-{{order_id}}", variables), "order-ord-1")
        self.assertEqual(self.harness.render({"count": "{{amount}}"}, variables), {"count": 42})
        with self.assertRaises(self.harness.HarnessError):
            self.harness.render("{{missing}}", variables)

    def test_extract_path_and_status_list(self):
        data = {"orders": [{"id": "ord-1"}], "count": 2}
        self.assertEqual(self.harness.extract_path(data, "orders.0.id"), "ord-1")
        self.assertEqual(self.harness.status_list([200, "201"]), [200, 201])
        with self.assertRaises(KeyError):
            self.harness.extract_path(data, "orders.5.id")


    def test_race_summary_groups_multi_request_counts(self):
        records = [
            {"status": 200, "request_index": 0, "duration_ms": 1.0, "body_preview": "ok", "error": None},
            {"status": 409, "request_index": 1, "duration_ms": 1.2, "body_preview": "conflict", "error": None},
            {"status": 409, "request_index": 0, "duration_ms": 1.3, "body_preview": "conflict", "error": None},
            {"status": 200, "request_index": 1, "duration_ms": 1.4, "body_preview": "ok", "error": None},
        ]
        labels = [
            {"actor": "carol", "method": "POST", "url": "http://lab/api/orders/o1/refund"},
            {"actor": "carol", "method": "POST", "url": "http://lab/api/orders/o1/cancel"},
        ]
        summary = self.harness.race_summary(records, {200}, request_labels=labels)
        self.assertEqual(summary["status_counts"], {"200": 2, "409": 2})
        self.assertEqual(summary["success_count"], 2)
        self.assertEqual(len(summary["by_request"]), 2)
        self.assertEqual(summary["by_request"][0]["status_counts"], {"200": 1, "409": 1})
        self.assertEqual(summary["by_request"][0]["success_count"], 1)
        self.assertEqual(summary["by_request"][0]["url"], "http://lab/api/orders/o1/refund")
        self.assertEqual(summary["by_request"][1]["status_counts"], {"200": 1, "409": 1})

    def test_multi_request_race_validation_rejects_mixed_or_short_requests(self):
        race_module = self.harness.load_race_tester()
        ctx = self.harness.Context(base_url="http://127.0.0.1:1", actors={}, timeout=1.0, insecure=False, opener=None)
        mixed = {
            "id": "mixed",
            "kind": "race",
            "request": {"actor": "carol", "method": "POST", "path": "/x"},
            "requests": [
                {"actor": "carol", "method": "POST", "path": "/x"},
                {"actor": "carol", "method": "POST", "path": "/y"},
            ],
        }
        with self.assertRaisesRegex(self.harness.HarnessError, "either request or requests"):
            self.harness.run_race_attempt(mixed, ctx, {}, race_module)
        too_short = {
            "id": "short",
            "kind": "race",
            "requests": [{"actor": "carol", "method": "POST", "path": "/x"}],
        }
        with self.assertRaisesRegex(self.harness.HarnessError, "at least two request objects"):
            self.harness.run_race_attempt(too_short, ctx, {}, race_module)


class AdvancedLabIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp.name)
        self.procs: list[subprocess.Popen[bytes]] = []
        self.log_handles = []

    def tearDown(self):
        for proc in self.procs:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)
        for handle in self.log_handles:
            handle.close()
        self.tmp.cleanup()

    def _free_port(self) -> int:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            return int(sock.getsockname()[1])

    def _start_lab(self, safe: bool) -> str:
        port = self._free_port()
        cmd = [sys.executable, str(LAB_APP), "--port", str(port), "--delay", "0.05"]
        if safe:
            cmd.append("--safe")
        log_path = self.tmp_path / ("safe.log" if safe else "vulnerable.log")
        log_handle = log_path.open("w", encoding="utf-8")
        self.log_handles.append(log_handle)
        proc = subprocess.Popen(cmd, stdout=log_handle, stderr=subprocess.STDOUT)
        self.procs.append(proc)
        base_url = f"http://127.0.0.1:{port}"
        expected_mode = "safe" if safe else "vulnerable"
        deadline = time.time() + 8
        while time.time() < deadline:
            if proc.poll() is not None:
                self.fail(f"lab exited early ({proc.returncode}): {log_path.read_text(errors='replace')}")
            try:
                with urllib.request.urlopen(base_url + "/api/health", timeout=0.5) as response:
                    health = json.loads(response.read().decode("utf-8"))
                if health.get("status") == "ok" and health.get("mode") == expected_mode:
                    return base_url
            except Exception:
                pass
            time.sleep(0.05)
        self.fail(f"lab did not become healthy: {log_path.read_text(errors='replace')}")

    def _write_session(self, base_url: str) -> Path:
        actors = {}
        for username, password in (("carol", "carol-pass-123"), ("admin", "admin-pass-123")):
            request = urllib.request.Request(
                base_url + "/api/login",
                data=json.dumps({"username": username, "password": password}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=5) as response:
                token = json.loads(response.read().decode("utf-8"))["token"]
            actors[username] = {"headers": {"Authorization": f"Bearer {token}"}}
        session_path = self.tmp_path / "session.json"
        session_path.write_text(json.dumps({"base_url": base_url, "actors": actors}), encoding="utf-8")
        return session_path

    def _run(self, base_url: str) -> tuple[int, dict, str]:
        spec = {
            "name": "advanced-integration",
            "tests": [
                {
                    "id": "refund-over-amount",
                    "kind": "sequence",
                    "setup": [
                        {
                            "actor": "carol",
                            "method": "POST",
                            "path": "/api/orders",
                            "json": {"title": "over-refund", "amount": 50},
                            "expect_status": [201],
                            "extract": {"order_id": "json:id"},
                        },
                        {
                            "actor": "admin",
                            "method": "POST",
                            "path": "/api/orders/{{order_id}}/approve",
                            "expect_status": [200],
                        },
                    ],
                    "steps": [
                        {
                            "actor": "carol",
                            "method": "POST",
                            "path": "/api/orders/{{order_id}}/refund",
                            "json": {"amount": 80},
                            "expect_status": [200, 400, 409],
                        }
                    ],
                    "verify": [
                        {
                            "actor": "carol",
                            "method": "GET",
                            "path": "/api/wallet",
                            "expect_status": [200],
                            "assert_json": {"balance": 0},
                            "assert_count": {
                                "path": "ledger",
                                "where": {"kind": "refund", "ref": "{{order_id}}"},
                                "equals": 0,
                            },
                        }
                    ],
                },
                {
                    "id": "refund-cancel-race",
                    "kind": "race",
                    "setup": [
                        {
                            "actor": "carol",
                            "method": "POST",
                            "path": "/api/orders",
                            "json": {"title": "refund-cancel-race", "amount": 50},
                            "expect_status": [201],
                            "extract": {"order_id": "json:id"},
                        }
                    ],
                    "requests": [
                        {
                            "actor": "carol",
                            "method": "POST",
                            "path": "/api/orders/{{order_id}}/refund",
                            "json": {"amount": 50},
                        },
                        {"actor": "carol", "method": "POST", "path": "/api/orders/{{order_id}}/cancel"},
                    ],
                    "count": 4,
                    "mode": "h1",
                    "settle_ms": 20,
                    "max_success": 1,
                },
            ],
        }
        spec_path = self.tmp_path / "spec.json"
        spec_path.write_text(json.dumps(spec), encoding="utf-8")
        report_path = self.tmp_path / "report.json"
        if report_path.exists():
            report_path.unlink()
        proc = subprocess.run(
            [
                sys.executable,
                str(HARNESS),
                "--spec",
                str(spec_path),
                "--session",
                str(self._write_session(base_url)),
                "--output",
                str(report_path),
                "--timeout",
                "5",
                "--fail-on-finding",
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        report = json.loads(report_path.read_text(encoding="utf-8"))
        return proc.returncode, report, proc.stdout + proc.stderr

    def test_vulnerable_lab_surfaces_over_refund_and_multi_request_race(self):
        base_url = self._start_lab(safe=False)
        code, report, output = self._run(base_url)
        self.assertEqual(code, 3, output)
        tests = {test["id"]: test for test in report["tests"]}
        self.assertEqual(tests["refund-over-amount"]["status"], "finding")
        race_test = tests["refund-cancel-race"]
        self.assertEqual(race_test["status"], "finding")
        race = race_test["attempts"][0]["race"]
        self.assertTrue(race["multi_request"])
        self.assertEqual(race["request_count"], 2)
        self.assertEqual(len(race["by_request"]), 2)
        self.assertGreaterEqual(race["success_count"], 2)
        self.assertIn("race_success_limit", {finding["code"] for finding in race_test["findings"]})

    def test_safe_lab_has_zero_findings_for_over_refund_and_multi_request_race(self):
        base_url = self._start_lab(safe=True)
        code, report, output = self._run(base_url)
        self.assertEqual(code, 0, output)
        tests = {test["id"]: test for test in report["tests"]}
        self.assertEqual(tests["refund-over-amount"]["status"], "pass")
        race_test = tests["refund-cancel-race"]
        self.assertEqual(race_test["status"], "pass")
        race = race_test["attempts"][0]["race"]
        self.assertTrue(race["multi_request"])
        self.assertEqual(race["success_count"], 1)
        self.assertEqual(sum(item["success_count"] for item in race["by_request"]), 1)
        self.assertEqual({item["index"] for item in race["by_request"]}, {0, 1})
        self.assertEqual(report["summary"]["tests_with_findings"], 0)


if __name__ == "__main__":
    unittest.main()
