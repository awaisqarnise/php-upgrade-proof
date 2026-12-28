# PHP Upgrade Proof: CLI workflow runner

The runner accepts **PHP 5.2.0 and newer** without a hardcoded maximum or a list of accepted versions. This is a design target, not a compatibility certification: it uses a caller-provided PHP CLI and does not ship, download or install a legacy runtime. A real PHP 5.2.17 CLI fixture has now been verified; the full release-line matrix and arbitrary application support remain unverified.

## What you provide once

- A disposable app checkout with a small CLI script that exercises one real workflow. Keep the same app-relative script path in both checkouts.
- A deterministic synthetic fixture, optionally passed to the script via stdin. Have the script print the result you care about to stdout (for example: an exported CSV). Avoid random, clock-based, interactive, or environment-dependent output.
- An existing PHP CLI for each version. Use a **locally prepared Docker image** for legacy versions and untrusted application code. Prefer an approved pinned image ID or reference. The app must be readable by an unprivileged container user, must include any needed local dependencies, and must not require writable source, external network/services or production secrets.

## Run from this checkout (Python 3.9+)

```sh
python3 -B php_upgrade_proof.py --help
python3 -B -m unittest discover -s tests -v
```

Once each image is prepared, from the checkout root with paths and image names replaced:

```sh
python3 php_upgrade_proof.py capture --app /path/to/old-copy \
  --script tools/export.php --input /path/to/synthetic.csv \
  --docker-image your-reviewed-php52-image --expect-version 5.2 \
  --baseline /path/to/private-baseline.json

python3 php_upgrade_proof.py check --app /path/to/new-copy \
  --script tools/export.php --input /path/to/synthetic.csv \
  --docker-image your-reviewed-target-image --expect-version 8.4 \
  --baseline /path/to/private-baseline.json
```

On Apple Silicon, choose `--platform linux/amd64` for an x86 Linux image when appropriate and supported by your Docker setup. The runner queries the exact PHP version first, resolves Docker images to installed IDs, does not pull them, and uses a non-root, read-only, network-disabled container. No application is deployed.

For a **trusted** installed PHP CLI, replace the Docker flag with `--php-bin /path/to/php`. That mode is not a sandbox and is unsuitable for old or untrusted code on a host with sensitive data. No tool wraps or upgrades the app automatically.

As a quick demonstration, use `examples/runtime-adapter/legacy` for both captures/checks with `--script export.php` and `--input examples/runtime-adapter/input.csv`. Then check `examples/runtime-adapter/regression` instead: the first export keeps `004217`; the planted bad change emits `4217`. Use dummy data only.

| Exit | Meaning |
| --- | --- |
| 0 | Baseline captured, or the upgraded workflow matched byte for byte |
| 1 | The upgraded script ran but the captured output differs |
| 2 | Setup, invalid input/baseline, timeout, or run failure; no valid result |

Reports show the location of the first changed byte. Use `--show-diff` only on review-safe fixtures. The baseline stores exact stdout in Base64 **without encryption**; keep it private. It records the script path, PHP identity and fixture hash and never overwrites an existing baseline. App exception handling, exit status, and deterministic output define the contract; a successful exit with only an error on stderr can otherwise look like a match. The separate [HTTP adapter](HTTP-ADAPTER.md) verifies explicitly described GET requests. Database side effects, automatic runtime provisioning and dependency discovery are not implemented.

## Coverage and next step

December 12, 2026: real Docker runs captured on PHP 5.6.40 and matched on 7.4.33 and 8.4.28. The planted leading-zero regression on 8.4.28 correctly failed. The wheel also built and installed offline in an isolated Python environment. These tests cover one synthetic workflow, not arbitrary applications. A subsequent PHP 5.2.17 CLI fixture run is documented below.

Unit tests simulate version responses to verify the 5.2 boundary and no arbitrary upper limit; a simulated response is not a real runtime test. Prior benchmark coverage is separate from adapter coverage. Next automate runtime provisioning and run the same positive and negative controls on each supported PHP release line (not every historical patch build). Record exact versions/platforms, distinguish match from mismatch or infrastructure failure, before claiming wider coverage.


### December 22, 2026: first real PHP 5.2.17 CLI verification

A source-built PHP 5.2.17 CLI (Linux amd64) was packaged into a private local Docker image. Two independent CSV captures were identical. The unchanged fixture matched on PHP 8.4.28, while the deliberately changed ID `004217` → `4217` was flagged (exit 1).

An additional fictional report (`examples/runtime-adapter/report-cutoff/report.php`) runs unchanged on both versions. Both finish successfully; PHP 5.2.17 includes one record for `last week`, while PHP 8.4.28 includes three. The explicit `-1 week` control includes one record on both. This reproduces the historical [PHP date interpretation change](https://bugs.php.net/bug.php?id=52143), not an AI-agent failure. The adapter correctly flags the changed output. A person must decide whether to preserve the old behavior or accept the revised meaning.

This is verified CLI workflow coverage, not full PHP 5.2 application, web, dependency, or all-version support. The experimental image is local only and requires a separate provisioning step. Exact build provenance and commands are in the local private engineering record.
