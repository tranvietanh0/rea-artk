import base64
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SESSION_INGEST = ROOT / "tools" / "web" / "session-ingest.py"
HARNESS = ROOT / "tools" / "web" / "logic-harness.py"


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


if __name__ == "__main__":
    unittest.main()
