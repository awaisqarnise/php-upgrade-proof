"""Run one application-owned PHP workflow and compare its observable output."""
import argparse
import base64
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import uuid

SCHEMA = "php-upgrade-proof/stdout-v1"
MINIMUM = (5, 2)
VERSION = re.compile(r"([0-9]+)\.([0-9]+)\.([0-9]+)(?:[-+.]?[a-zA-Z0-9][a-zA-Z0-9.+~-]*)?")
PINNED_ID = re.compile(r"sha256:[0-9a-f]{64}")
IMAGE_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9_./:@-]*")


class ProofError(Exception):
    """A setup problem or an unsuccessful workflow, not a valid difference."""


def digest(data):
    return hashlib.sha256(data).hexdigest()


def version_parts(value):
    match = VERSION.fullmatch(value)
    if not match:
        raise ProofError("PHP did not report a recognizable PHP_VERSION.")
    return tuple(int(x) for x in match.groups())


def validate_version(value, expected=None):
    parts = version_parts(value)
    if parts[:2] < MINIMUM:
        raise ProofError(f"PHP {value} is below the PHP 5.2 minimum.")
    if expected:
        prefix = tuple(map(int, expected.split(".")))
        if parts[:len(prefix)] != prefix:
            raise ProofError(f"Expected PHP {expected}, but the selected runtime reported {value}.")
    return parts


def expected_version(value):
    if not re.fullmatch(r"[0-9]+\.[0-9]+(?:\.[0-9]+)?", value):
        raise argparse.ArgumentTypeError("use MAJOR.MINOR or MAJOR.MINOR.PATCH")
    return value


def timeout_seconds(value):
    try:
        seconds = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError("timeout must be a number") from None
    if not math.isfinite(seconds) or not 0 < seconds <= 3600:
        raise argparse.ArgumentTypeError("timeout must be greater than 0 and at most 3600 seconds")
    return seconds


def run(command, data, timeout, cwd):
    return subprocess.run(
        command, input=data, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=timeout, env={"PATH": os.environ.get("PATH", os.defpath),
                              "LANG": "C", "LC_ALL": "C", **docker_env(command)},
    )


def docker_env(command):
    if command[0] == "docker" and "HOME" in os.environ:
        # Docker Desktop uses the current user's configured local context.
        return {"HOME": os.environ["HOME"]}
    return {}


def app_paths(app_arg, script_arg):
    app = Path(app_arg).resolve(strict=True)
    relative = Path(script_arg)
    if not app.is_dir() or relative.is_absolute() or ".." in relative.parts:
        raise ProofError("--script must be a relative path inside the application directory.")
    script = (app / relative).resolve(strict=True)
    if not script.is_file() or not script.is_relative_to(app):
        raise ProofError("--script must resolve to a regular file inside the application directory.")
    return app, script.relative_to(app).as_posix()


class Runtime:
    def __init__(self, args, app):
        self.app = app
        self.timeout = args.timeout
        self.platform = args.platform
        if args.php_bin is not None:
            if args.platform:
                raise ProofError("--platform is only used with --docker-image.")
            found = shutil.which(args.php_bin)
            if not found:
                raise ProofError("PHP executable not found; give its full path or an installed command.")
            self.binary = str(Path(found).absolute())
            self.image = None
        else:
            self.binary = None
            if not IMAGE_REF.fullmatch(args.docker_image):
                raise ProofError("--docker-image must be an existing local Docker image reference.")
            if any(c in str(app) for c in (",", '"', "\r", "\n")):
                raise ProofError("Docker application paths cannot contain commas, double quotes, or newlines.")
            self.image = self.local_image_id(args.docker_image)

    def local_image_id(self, reference):
        # Remote Docker daemons cannot bind the local checkout. Refuse them before running.
        try:
            context = run(["docker", "context", "inspect", "--format",
                           "{{.Endpoints.docker.Host}}"], b"", self.timeout, self.app)
            endpoint = context.stdout.decode("ascii").strip()
            if context.returncode or not endpoint.startswith(("unix://", "npipe://")):
                raise ProofError("Docker must use a local Unix-socket or named-pipe context.")
            result = run(["docker", "image", "inspect", "--format", "{{.Id}}", reference],
                         b"", self.timeout, self.app)
            identity = result.stdout.decode("ascii").strip()
        except subprocess.TimeoutExpired:
            raise ProofError("Docker inspection timed out.") from None
        if result.returncode or not PINNED_ID.fullmatch(identity):
            raise ProofError("Docker image not available locally. Start Docker and prepare the image separately.")
        return identity

    def execute(self, arguments, data=b"", phase="Workflow"):
        if self.binary:
            command = [self.binary, *arguments]
            name = None
        else:
            name = "php-proof-" + uuid.uuid4().hex
            command = [
                "docker", "run", "--rm", "--interactive", "--name", name,
                "--pull=never", "--network=none", "--read-only", "--cap-drop=ALL",
                "--security-opt=no-new-privileges", "--user=65534:65534",
                "--pids-limit=64", "--memory=512m", "--cpus=1",
                "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=32m,mode=1777",
                "--mount", f"type=bind,source={self.app},target=/app,readonly",
                "--workdir=/app", "--entrypoint=php",
            ]
            if self.platform:
                command += ["--platform", self.platform]
            command += [self.image, *arguments]
        try:
            result = run(command, data, self.timeout, self.app)
        except (subprocess.TimeoutExpired, KeyboardInterrupt) as error:
            if name:
                try:
                    run(["docker", "rm", "-f", name], b"", 5, self.app)
                except (OSError, subprocess.TimeoutExpired):
                    pass
            if isinstance(error, KeyboardInterrupt):
                raise
            raise ProofError(f"{phase} timed out.") from None
        if result.returncode:
            if name and result.returncode == 125:
                raise ProofError(f"{phase}: Docker could not start the container. Check platform, image, permissions, and Docker Desktop.")
            raise ProofError(f"{phase} exited with code {result.returncode}; no valid comparison was made.")
        return result.stdout

    def probe(self, expected):
        raw = self.execute(["-r", "echo PHP_VERSION;"], phase="PHP version probe")
        try:
            version = raw.decode("ascii").strip()
        except UnicodeDecodeError:
            raise ProofError("PHP version probe did not return ASCII.") from None
        validate_version(version, expected)
        return {"version": version, **({"image_id": self.image} if self.image else {})}

    def observe(self, script, data):
        return self.execute(["-f", script], data)


def save_new(path, snapshot):
    # Create an owner-readable snapshot atomically, without replacing an existing baseline.
    if path.exists() or path.is_symlink():
        raise ProofError("Baseline already exists; select a new path rather than replacing it.")
    stage = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=".php-proof-", delete=False) as stream:
            stage = Path(stream.name)
            json.dump(snapshot, stream, indent=2)
            stream.write("\n")
        try:
            os.link(stage, path)
        except FileExistsError:
            raise ProofError("Baseline already exists; no bytes were replaced.") from None
    finally:
        if stage is not None:
            stage.unlink(missing_ok=True)


def load_snapshot(path, script, data):
    try:
        snapshot = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(snapshot, dict) or snapshot.get("schema") != SCHEMA:
            raise ValueError
        original = base64.b64decode(snapshot["stdout_base64"], validate=True)
        baseline_version = snapshot["runtime"]["version"]
        validate_version(baseline_version)
        if snapshot["stdout_sha256"] != digest(original):
            raise ValueError
    except (AttributeError, ValueError, TypeError, KeyError, ProofError):
        raise ProofError("Invalid or unsupported baseline snapshot.") from None
    if snapshot.get("script") != script or snapshot.get("stdin_sha256") != digest(data):
        raise ProofError("The script path or fixture input differs from the baseline; no comparison was made.")
    return baseline_version, original


def excerpt(blob, offset):
    return repr(blob[max(0, offset - 20):offset + 40]) if offset < len(blob) else "(end of output)"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action, help_text in (("capture", "save a legacy baseline"), ("check", "compare with a saved baseline")):
        command = commands.add_parser(action, help=help_text)
        command.add_argument("--app", required=True, help="application directory")
        command.add_argument("--script", required=True, help="application-relative CLI workflow script")
        command.add_argument("--input", type=Path, help="optional file passed byte-for-byte to PHP stdin")
        command.add_argument("--baseline", required=True, type=Path, help="private baseline JSON location")
        runtime = command.add_mutually_exclusive_group(required=True)
        runtime.add_argument("--docker-image", help="preloaded local image with PHP CLI; never pulled")
        runtime.add_argument("--php-bin", help="trusted local PHP CLI executable; no Docker isolation")
        command.add_argument("--platform", choices=["linux/amd64", "linux/arm64"], help="Docker platform")
        command.add_argument("--expect-version", type=expected_version, help="assert MAJOR.MINOR[.PATCH]")
        command.add_argument("--timeout", type=timeout_seconds, default=30, help="seconds for each run")
        if action == "check":
            command.add_argument("--show-diff", action="store_true", help="print small raw output excerpts")
    import php_proof_http
    php_proof_http.add_commands(commands)
    args = parser.parse_args(argv)
    try:
        if args.action.startswith("http-"):
            return php_proof_http.execute(args)
        app, script = app_paths(args.app, args.script)
        data = args.input.read_bytes() if args.input else b""
        if args.action == "check":
            baseline_version, original = load_snapshot(args.baseline, script, data)
        elif args.baseline.exists() or args.baseline.is_symlink():
            raise ProofError("Baseline already exists; select a new path rather than replacing it.")
        runtime = Runtime(args, app)
        identity = runtime.probe(args.expect_version)
        observed = runtime.observe(script, data)
        if args.action == "capture":
            save_new(args.baseline, {
                "schema": SCHEMA, "runtime": identity, "script": script, "stdin_sha256": digest(data),
                "stdout_sha256": digest(observed), "stdout_base64": base64.b64encode(observed).decode("ascii"),
            })
            print(f"Captured baseline on PHP {identity['version']} ({len(observed)} output bytes).")
            return 0
        versions = f"PHP {baseline_version} → {identity['version']}"
        if original == observed:
            print(f"Matched: {versions} ({len(observed)} output bytes).")
            return 0
        offset = next((i for i, (a, b) in enumerate(zip(original, observed)) if a != b),
                      min(len(original), len(observed)))
        line = original.count(b"\n", 0, offset) + 1
        print(f"Mismatch: {versions}; first difference on line {line}, byte {offset + 1} "
              f"(baseline: {len(original)} bytes; upgrade: {len(observed)} bytes).")
        if args.show_diff:
            print(f"  Baseline near difference: {excerpt(original, offset)}")
            print(f"  Upgrade near difference:  {excerpt(observed, offset)}")
        return 1
    except (OSError, ProofError) as error:
        print(f"Not run: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Interrupted; no valid comparison was made.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.modules.setdefault("php_upgrade_proof", sys.modules[__name__])
    sys.exit(main())
