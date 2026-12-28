"""Read-only HTTP workflow verification against caller-prepared local services."""
import argparse
import hashlib
import http.client
import json
from pathlib import Path
import re
import subprocess

from php_upgrade_proof import ProofError, expected_version, timeout_seconds, validate_version, save_new, run

SCHEMA = "php-upgrade-proof/http-v1"
MAX_BODY = 2 * 1024 * 1024
MAX_SPEC = 128 * 1024
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
PATH = re.compile(r"/[A-Za-z0-9._~!$&'()*+,;=:@%/?-]*")
SHA = re.compile(r"[0-9a-f]{64}")


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True).encode()).hexdigest()


def read_json(path, limit):
    with path.open("rb") as f:
        raw = f.read(limit + 1)
    if len(raw) > limit:
        raise ProofError("JSON file exceeds size limit.")
    try:
        def pairs(items):
            result = {}
            for key, value in items:
                if key in result:
                    raise ValueError("duplicate JSON key")
                result[key] = value
            return result
        return json.loads(raw, object_pairs_hook=pairs)
    except (UnicodeError, ValueError, RecursionError):
        raise ProofError("Invalid JSON file.") from None


def load_workflow(path):
    spec = read_json(path, MAX_SPEC)
    if not isinstance(spec, dict) or set(spec) != {"requests"}:
        raise ProofError("Workflow must contain only a requests array.")
    requests = spec["requests"]
    if not isinstance(requests, list) or not 1 <= len(requests) <= 50:
        raise ProofError("Workflow must contain 1–50 requests.")
    ids = set()
    for req in requests:
        if not isinstance(req, dict) or set(req) - {"id", "path", "status", "contains", "absent", "compare"}:
            raise ProofError("Unsupported HTTP request field.")
        name, path, status = (req.get(k) for k in ("id", "path", "status"))
        if not isinstance(name, str) or not ID.fullmatch(name) or name in ids:
            raise ProofError("Request IDs must be unique safe identifiers.")
        ids.add(name)
        if not isinstance(path, str) or len(path) > 2048 or not PATH.fullmatch(path) or path.startswith("//"):
            raise ProofError("Request path must be an ASCII origin-form path, not a URL.")
        if type(status) is not int or not 200 <= status <= 599:
            raise ProofError("Each request must specify an expected HTTP status (200–599).")
        if req.get("compare", "exact") not in ("exact", "assertions"):
            raise ProofError("compare must be exact or assertions.")
        for field in ("contains", "absent"):
            values = req.get(field, [])
            if not isinstance(values, list) or len(values) > 50:
                raise ProofError("Body assertions must be arrays of up to 50 strings.")
            if any(not isinstance(v, str) or not v or len(v) > 4096 for v in values):
                raise ProofError("Body assertions must be nonempty strings, up to 4096 characters.")
            try:
                for v in values:
                    v.encode("utf-8")
            except UnicodeError:
                raise ProofError("Body assertions must be valid UTF-8.") from None
        if req.get("compare") == "assertions" and not (req.get("contains") or req.get("absent")):
            raise ProofError("Assertion-only comparison requires at least one body assertion.")
    return requests


def port_number(value):
    try:
        port = int(value)
        if 1 <= port <= 65535:
            return port
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("port must be 1–65535")


class Transport:
    def __init__(self, args):
        self.port = args.port
        self.timeout = args.timeout
        self.container = None
        if args.container:
            if not ID.fullmatch(args.container):
                raise ProofError("Invalid container name or ID.")
            endpoint = self.docker(["context", "inspect", "--format", "{{.Endpoints.docker.Host}}"]).strip()
            if not endpoint.startswith((b"unix://", b"npipe://")):
                raise ProofError("Docker must use a local Unix-socket or named-pipe context.")
            identity = self.docker(["container", "inspect", "--format", "{{.Id}}", args.container]).strip()
            if not re.fullmatch(rb"[0-9a-f]{64}", identity):
                raise ProofError("Container not found.")
            self.container = identity.decode("ascii")

    def docker(self, args):
        try:
            result = run(["docker", *args], b"", self.timeout + 3, Path.cwd())
        except subprocess.TimeoutExpired:
            raise ProofError("Docker/HTTP request timed out.") from None
        if result.returncode:
            raise ProofError(f"Docker/HTTP command failed (exit {result.returncode}).")
        return result.stdout

    def get(self, path):
        if self.container:
            raw = self.docker(["exec", self.container, "curl", "--disable", "--silent",
                               "--show-error", "--noproxy", "*", "--http1.1",
                               "--max-time", str(self.timeout), "--max-filesize", str(MAX_BODY),
                               "--header", "Accept-Encoding: identity", "--include",
                               "http://127.0.0.1:" + str(self.port) + path])
            header, sep, body = raw.partition(b"\r\n\r\n")
            if not sep or len(header) > 65536:
                raise ProofError("Malformed HTTP response headers.")
            status_line, _, headers = header.partition(b"\r\n")
            match = re.fullmatch(rb"HTTP/1\.[01] ([0-9]{3})(?: [^\r\n]*)?", status_line)
            if not match:
                raise ProofError("Malformed HTTP status.")
            status = int(match.group(1))
            versions = [line.split(b":", 1)[1].strip().decode("latin-1")
                        for line in headers.split(b"\r\n")
                        if line.lower().startswith(b"x-powered-by:")]
        else:
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=self.timeout)
            try:
                conn.request("GET", path, headers={"Accept-Encoding": "identity",
                                                   "Connection": "close"})
                response = conn.getresponse()
                status = response.status
                versions = [v for k, v in response.getheaders() if k.lower() == "x-powered-by"]
                body = response.read(MAX_BODY + 1)
            except (OSError, http.client.HTTPException):
                raise ProofError("HTTP connection/response failed.") from None
            finally:
                conn.close()
        if len(body) > MAX_BODY:
            raise ProofError("HTTP response exceeds 2 MiB.")
        if not 200 <= status <= 599:
            raise ProofError("Incomplete or unsupported HTTP response.")
        version = None
        if len(versions) == 1 and versions[0].startswith("PHP/"):
            candidate = versions[0][4:]
            try:
                validate_version(candidate)
                version = candidate
            except ProofError:
                pass
        return status, body, version


def observe(requests, transport, expected):
    observations, failures = {}, []
    for req in requests:
        name = req["id"]
        status, body, version = transport.get(req["path"])
        if expected:
            if version is None:
                raise ProofError(f"{name}: no recognizable PHP X-Powered-By response header.")
            validate_version(version, expected)
        if req["status"] != status:
            failures.append(f"{name}: expected HTTP {req['status']}, got {status}")
        for field, present in (("contains", True), ("absent", False)):
            for i, content in enumerate(req.get(field, []), 1):
                if (content.encode("utf-8") in body) != present:
                    failures.append(f"{name}: {field} assertion {i} failed")
        observations[name] = {"status": status, "php_header": version,
                              "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}
    return observations, failures


def compare(requests, reference, observed):
    differences = []
    for req in requests:
        name = req["id"]
        before, after = reference[name], observed[name]
        if before["status"] != after["status"]:
            differences.append(f"{name}: HTTP status changed")
        if req.get("compare", "exact") == "exact" and before["sha256"] != after["sha256"]:
            differences.append(f"{name}: body changed ({before['bytes']} → {after['bytes']} bytes)")
    return differences


def read_baseline(path, requests):
    data = read_json(path, MAX_SPEC)
    if not isinstance(data, dict) or data.get("schema") != SCHEMA or data.get("workflow_sha256") != fingerprint(requests):
        raise ProofError("Invalid baseline or changed workflow.")
    records = data.get("observations")
    if not isinstance(records, dict) or set(records) != {r["id"] for r in requests}:
        raise ProofError("Invalid baseline observations.")
    for req in requests:
        rec = records[req["id"]]
        if (not isinstance(rec, dict) or rec.get("status") != req["status"]
                or not isinstance(rec.get("sha256"), str) or not SHA.fullmatch(rec["sha256"])
                or type(rec.get("bytes")) is not int or not 0 <= rec["bytes"] <= MAX_BODY):
            raise ProofError("Invalid baseline observation.")
    return records


def execute(args):
    requests = load_workflow(args.workflow)
    capture = args.action == "http-capture"
    if capture and (args.baseline.exists() or args.baseline.is_symlink()):
        raise ProofError("Baseline already exists; use a new path.")
    reference = None if capture else read_baseline(args.baseline, requests)
    transport = Transport(args)
    observed, failures = observe(requests, transport, args.expect_version)
    if capture:
        repeat, repeat_failures = observe(requests, transport, args.expect_version)
        failures += repeat_failures + compare(requests, observed, repeat)
        if failures:
            print("Baseline rejected: " + "; ".join(failures))
            return 2
        save_new(args.baseline, {"schema": SCHEMA, "workflow_sha256": fingerprint(requests),
                                 "observations": observed})
        print(f"Captured stable HTTP contract across two passes ({len(requests)} requests).")
        return 0
    failures += compare(requests, reference, observed)
    if failures:
        print("Mismatch: " + "; ".join(failures))
        return 1
    print(f"Matched HTTP contract ({len(requests)} requests; selected comparisons only).")
    return 0


def add_commands(commands):
    for name in ("http-capture", "http-check"):
        command = commands.add_parser(name, help="capture/check a prepared local HTTP workflow")
        command.add_argument("--workflow", required=True, type=Path)
        command.add_argument("--baseline", required=True, type=Path)
        command.add_argument("--port", required=True, type=port_number, help="local IPv4 loopback port")
        command.add_argument("--container", help="existing local container; execute curl on its loopback")
        command.add_argument("--expect-version", type=expected_version,
                             help="require matching PHP X-Powered-By on every response")
        command.add_argument("--timeout", type=timeout_seconds, default=15)
