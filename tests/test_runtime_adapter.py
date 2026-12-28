import base64
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import php_upgrade_proof as proof


class VersionPolicy(unittest.TestCase):
    def test_floor_not_a_hardcoded_allowlist(self):
        for version in ("5.2.0", "5.2.17", "5.6.40", "7.4.33", "8.4.28", "9.0.0-dev"):
            self.assertEqual(len(proof.validate_version(version)), 3)
        for version in ("5.1.9", " 5.2.17", "PHP 5.2.17", "5.2"):
            with self.assertRaises(proof.ProofError):
                proof.validate_version(version)
        self.assertEqual(proof.validate_version("5.2.17", "5.2"), (5, 2, 17))
        with self.assertRaises(proof.ProofError):
            proof.validate_version("5.6.40", "5.2")


class LocalWorkflow(unittest.TestCase):
    def setUp(self):
        if " " in sys.executable:
            self.skipTest("Fixture shebang cannot contain spaces")
        self.work = TemporaryDirectory(prefix="php-proof-test-")
        self.addCleanup(self.work.cleanup)
        self.base = Path(self.work.name)
        self.root = Path(__file__).resolve().parents[1]
        self.app = self.base / "app"
        self.app.mkdir()
        self.fixture = self.base / "fixture.csv"
        self.fixture.write_bytes(b"004217,248\n")
        self.snapshot = self.base / "baseline.json"
        (self.app / "export.php").write_text("same")
        self.php = self.base / "php-double"
        self.php.write_text(f"#!{sys.executable}\n" + """import pathlib
import sys
if sys.argv[1] == '-r':
    assert sys.argv[2] == 'echo PHP_VERSION;'
    print('5.2.17', end='')
elif sys.argv[1] == '-f':
    script = pathlib.Path(sys.argv[2]).read_text()
    if script == 'exit':
        sys.exit(45)
    data = sys.stdin.buffer.read()
    sys.stdout.buffer.write(data if script == 'same' else data.lstrip(b'0'))
else:
    sys.exit(99)
""")
        self.php.chmod(0o700)

    def invoke(self, verb, extra=(), script="export.php"):
        return subprocess.run(
            [sys.executable, "-B", str(self.root / "php_upgrade_proof.py"), verb,
             "--app", str(self.app), "--script", script, "--input", str(self.fixture),
             "--baseline", str(self.snapshot), "--php-bin", str(self.php), "--expect-version", "5.2",
             *extra],
            capture_output=True, text=True, timeout=10,
        )

    def capture(self):
        result = self.invoke("capture")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_match_and_mismatch_and_opt_in_data(self):
        self.capture()
        self.assertEqual(self.snapshot.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.invoke("check").returncode, 0)
        (self.app / "export.php").write_text("change")
        res = self.invoke("check")
        self.assertEqual(res.returncode, 1)
        self.assertIn("line 1, byte 1", res.stdout)
        self.assertNotIn("004217", res.stdout)
        reveal = self.invoke("check", ["--show-diff"])
        self.assertIn("004217", reveal.stdout)
        self.assertIn("4217,248", reveal.stdout)

    def test_no_overwrite(self):
        self.capture()
        content = self.snapshot.read_bytes()
        self.assertEqual(self.invoke("capture").returncode, 2)
        self.assertEqual(self.snapshot.read_bytes(), content)

    def test_fixture_changed_invalidates_check(self):
        self.capture()
        self.fixture.write_bytes(b"new input")
        result = self.invoke("check")
        self.assertEqual(result.returncode, 2)
        self.assertIn("fixture input differs", result.stderr)

    def test_tampered_baseline(self):
        self.capture()
        s = json.loads(self.snapshot.read_text())
        s["stdout_base64"] = base64.b64encode(b"bad").decode()
        self.snapshot.write_text(json.dumps(s))
        result = self.invoke("check")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Invalid", result.stderr)

    def test_workflow_failure_is_not_a_behavior_mismatch(self):
        self.capture()
        (self.app / "export.php").write_text("exit")
        result = self.invoke("check")
        self.assertEqual(result.returncode, 2)
        self.assertIn("exited with code 45", result.stderr)

    def test_disallow_app_path_escape(self):
        outside = self.base / "outside.php"
        outside.write_text("same")
        (self.app / "link.php").symlink_to(outside)
        self.assertEqual(self.invoke("capture", script="../outside.php").returncode, 2)
        self.assertEqual(self.invoke("capture", script="link.php").returncode, 2)
        self.assertFalse(self.snapshot.exists())

    def test_version_check_before_capture(self):
        result = self.invoke("capture", ["--expect-version", "8.4"])
        self.assertEqual(result.returncode, 2)
        self.assertIn("reported 5.2.17", result.stderr)
        self.assertFalse(self.snapshot.exists())


class DockerPolicy(unittest.TestCase):
    def context(self, host):
        return subprocess.CompletedProcess(["docker"], 0, host.encode(), b"")

    def test_reject_remote_docker(self):
        from types import SimpleNamespace
        args = SimpleNamespace(timeout=5, platform=None, php_bin=None, docker_image="local/php:5.2")
        with patch.object(proof, "run", return_value=self.context("ssh://remote")) as run:
            with self.assertRaisesRegex(proof.ProofError, "local Unix-socket"):
                proof.Runtime(args, Path.cwd())
            self.assertEqual(run.call_count, 1)

    def test_pins_image_and_disables_network(self):
        from types import SimpleNamespace
        identity = "sha256:" + "c" * 64
        args = SimpleNamespace(timeout=5, platform="linux/amd64", php_bin=None, docker_image="local/php:5.2")
        values = [self.context("unix:///local/socket"), self.context(identity), self.context("5.2.17")]
        with patch.object(proof, "run", side_effect=values) as run:
            runtime = proof.Runtime(args, Path.cwd())
            self.assertEqual(runtime.probe("5.2"), {"version":"5.2.17", "image_id":identity})
            command = run.call_args.args[0]
        for flag in ("--pull=never", "--network=none", "--read-only", "--user=65534:65534", identity):
            self.assertIn(flag, command)
        self.assertNotIn("local/php:5.2", command)


if __name__ == "__main__":
    unittest.main()
