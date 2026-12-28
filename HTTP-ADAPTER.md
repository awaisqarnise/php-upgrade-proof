# Verify a web workflow

PHP Upgrade Proof v0.1 compares a small, explicit contract against two locally
prepared versions of your app. You do not install a package into old PHP.

1. Prepare an isolated old app with fictional data; start its local HTTP server.
2. Write a JSON contract describing the GET requests and expected behavior.
3. Capture once (two passes are performed). An unstable exact response or a
   failed assertion rejects the baseline.
4. Upgrade the app using your normal tools, preserving the test inputs. Start
   the upgraded copy and run the same contract.

Example contract (see `examples/http/`):

```json
{"requests":[
 {"id":"export","path":"/export?id=004217","status":200,
  "contains":["004217"],"compare":"exact"},
 {"id":"draft","path":"/draft","status":404,
  "absent":["Private draft"],"compare":"assertions"}
]}
```

```sh
php-upgrade-proof http-capture --workflow workflow.json --baseline old.json \
  --container old-app --port 8080 --expect-version 5.6.40
php-upgrade-proof http-check --workflow workflow.json --baseline old.json \
  --container upgraded-app --port 8080 --expect-version 8.4.28
```

The service and its dependencies must already be running. `--container` uses
curl **inside** the existing Docker container, targeting its loopback. No
published port is needed. Without `--container`, the client connects directly
to host 127.0.0.1 on the specified port. No URLs, redirects, credentials, custom
headers, POST operations or cookie sessions are supported. Use only an isolated,
trusted test service, never a production service. The tool does not sandbox an
already-running server. A GET endpoint itself may have side effects: use
disposable state. Docker requests require curl on the container.

- `exact` (default): status plus SHA-256 of the response body must match.
- `assertions`: status and explicitly listed UTF-8 byte substrings must be
  present/absent. Body differences outside the assertions are intentionally
  ignored. An assertion is not a DOM/JSON semantic parser.
- `--expect-version`: requires a matching PHP X-Powered-By response header
  on each request. This is a server-declared header, not tamper-proof runtime
  attestation. Omit it if the service suppresses that header; verify the
  interpreter separately.
- Exit 0: capture/check passed; 1: completed response violated the contract;
  2: invalid/unstable baseline, connection/tool/runtime error or invalid input.
  A new HTTP 500 with a recognizable version is a response mismatch, not
  successful-output drift.

HTTP baselines store response status, length, SHA-256 and reported PHP header
rather than raw response bodies; workflow hashes bind the exact request and
assertions. CLI baselines store raw Base64 output. Neither is encrypted. Keep
all snapshots and test data private. Selected checks do not prove compatibility
for the whole application, databases, jobs, side effects, or security. The
tool does not provision arbitrary app runtimes, fix code, or benchmark models.
