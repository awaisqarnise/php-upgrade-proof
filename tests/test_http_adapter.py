import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

import php_proof_http as http
from php_upgrade_proof import ProofError


class App(BaseHTTPRequestHandler):
    body = b"<h1>004217</h1>"
    status = 200
    version = "5.6.40"
    unstable = False
    count = 0
    def do_GET(self):
        type(self).count += 1
        body = type(self).body
        if self.unstable:
            body += str(type(self).count).encode()
        self.send_response(self.status)
        self.send_header("X-Powered-By", "PHP/" + self.version)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Location", "http://example.invalid/")
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *_):
        pass


class HTTPWorkflow(unittest.TestCase):
    def setUp(self):
        App.body, App.status, App.version, App.unstable, App.count = b"<h1>004217</h1>", 200, "5.6.40", False, 0
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.spec = self.base / "workflow.json"
        self.baseline = self.base / "baseline.json"
        self.req = {"id":"page", "path":"/", "status":200, "contains":["004217"]}
        self.write()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), App)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(self.server.shutdown)

    def write(self):
        self.spec.write_text(json.dumps({"requests":[self.req]}))

    def cli(self, action, version="5.6"):
        return subprocess.run([sys.executable, "-B", str(Path(http.__file__).with_name("php_upgrade_proof.py")),
                               action, "--workflow", str(self.spec), "--baseline", str(self.baseline),
                               "--port", str(self.server.server_port), "--expect-version", version],
                              capture_output=True, text=True, timeout=10)

    def capture(self):
        result = self.cli("http-capture")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertEqual(App.count, 2)
        self.assertEqual(self.baseline.stat().st_mode & 0o777, 0o600)
        self.assertNotIn("004217", self.baseline.read_text())

    def test_positive_and_silent_loss(self):
        self.capture()
        App.version = "8.4.28"
        self.assertEqual(self.cli("http-check", "8.4").returncode, 0)
        App.body = b"<h1>4217</h1>"
        result = self.cli("http-check", "8.4")
        self.assertEqual(result.returncode, 1)
        self.assertIn("assertion 1 failed", result.stdout)
        self.assertNotIn("004217", result.stdout)

    def test_exact_catches_other_changes(self):
        self.capture()
        App.body += b"extra"
        self.assertEqual(self.cli("http-check").returncode, 1)

    def test_assertions_mode_explicit(self):
        self.req["compare"] = "assertions"
        self.write()
        self.capture()
        App.body += b"extra"
        self.assertEqual(self.cli("http-check").returncode, 0)

    def test_bad_baseline_not_saved(self):
        App.unstable = True
        self.assertEqual(self.cli("http-capture").returncode, 2)
        self.assertFalse(self.baseline.exists())

    def test_version_mismatch_and_wrong_workflow(self):
        self.capture()
        self.assertEqual(self.cli("http-check", "8.4").returncode, 2)
        self.req["path"] = "/different"
        self.write()
        self.assertEqual(self.cli("http-check").returncode, 2)

    def test_redirect_not_followed(self):
        self.capture()
        App.status = 302
        prior = App.count
        self.assertEqual(self.cli("http-check").returncode, 1)
        self.assertEqual(App.count, prior + 1)

    def test_invalid_workflow_no_network(self):
        for path in ("//evil.invalid", "https://evil.invalid", "/x\r\nHeader: x", "/#fragment"):
            self.req["path"] = path
            self.write()
            self.assertEqual(self.cli("http-capture").returncode, 2)
        self.assertEqual(App.count, 0)

    def test_no_overwrite(self):
        self.capture()
        before = self.baseline.read_bytes()
        self.assertEqual(self.cli("http-capture").returncode, 2)
        self.assertEqual(self.baseline.read_bytes(), before)

    def test_missing_service_is_not_mismatch(self):
        self.capture()
        self.server.shutdown()
        self.server.server_close()
        self.assertEqual(self.cli("http-check").returncode, 2)


class DockerHTTP(unittest.TestCase):
    def test_docker_exec_uses_local_context_and_pinned_id(self):
        from types import SimpleNamespace
        result = lambda output: subprocess.CompletedProcess([], 0, output, b"")
        identity = b"a"*64
        with patch.object(http, "run", side_effect=[result(b"unix:///local"),
                         result(identity),result(b"HTTP/1.1 200 OK\r\nX-Powered-By: PHP/5.6.40\r\n\r\nbody")]) as run:
            t = http.Transport(SimpleNamespace(port=8080,timeout=2,container="app"))
            self.assertEqual(t.get("/"),(200,b"body","5.6.40"))
            self.assertEqual(run.call_args.args[0][:4],["docker","exec",identity.decode(),"curl"])
            self.assertEqual(run.call_args.args[0][-1],"http://127.0.0.1:8080/")
            self.assertNotIn("--location", run.call_args.args[0])

    def test_remote_docker_rejected(self):
        from types import SimpleNamespace
        with patch.object(http, "run", return_value=subprocess.CompletedProcess([],0,b"ssh://remote",b"")):
            with self.assertRaises(ProofError):
                http.Transport(SimpleNamespace(port=8080,timeout=2,container="app"))
