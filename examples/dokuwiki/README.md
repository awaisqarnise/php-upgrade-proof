# Public DokuWiki migration replay

This is a real, publicly available file-based wiki, not an invented app.
The replay uses two historical releases, the same fictional wiki page,
and two user-facing GET workflows: rendered page and raw page export.

- [2018-04-22c](https://github.com/dokuwiki/dokuwiki/tree/release-2018-04-22c)
  on PHP 5.6.40 (linux/amd64).
- [2025-05-14b](https://github.com/dokuwiki/dokuwiki/releases/tag/release-2025-05-14b)
  on PHP 8.4.28 (linux/arm64 in the verified run).

See `replay.py` for archive URLs, recorded checksums (the modern checksum
matches the publisher's GitHub asset digest) and exact runtime digests.
DokuWiki is GPL-licensed and is downloaded separately; no third-party source
or binaries are shipped in this repository. The replay uses disposable copies.

## Run

Requires Docker Desktop/local Docker, Python 3.9+, and the two pinned PHP
images already present locally. On Apple Silicon:

```sh
docker pull --platform linux/amd64 php@sha256:6ce95208609dc66df163ab936c970b3b34cd901b85c747102c5999f08ade9143
docker pull --platform linux/arm64 php@sha256:150f2510d8d74a01a9dffa2fcaf1ec59050b9b8d6cf5c29ffa32b668f4fa0f01
python3 examples/dokuwiki/replay.py --download --work /tmp/php-proof-dokuwiki-demo
```

Use a new scratch directory every run. For an x86 Linux target, supply
a reviewed local PHP 8.4.28 amd64 image with `--new-image` and
`--new-platform linux/amd64` (that platform combination has not been verified).
The replay checks the PHP response header. The optional download flag fetches
only archives; execution uses no container network and exposes no port.
Never deploy these old runtimes.

## Verified outcome (2026-12-28)

| Run | Rendered page | Raw export | Verifier exit |
|---|---|---|---|
| Original releases, PHP 5.6.40 | HTTP 200; selected assertions pass | HTTP 200; 124 bytes | 0 (capture) |
| New release, PHP 8.4.28 | HTTP 200; selected assertions pass | HTTP 200; exactly the same 124 bytes | 0 |
| Planted source-only raw-export fault, PHP 8.4.28 | HTTP 200; assertions pass | HTTP 200; 120 bytes; leading zeros lost | 1 |

The raw-export baseline SHA-256 was
`af4a7fc0131c22de3ad45883a30a4873786f2f6034d5573d50f2839e3b806395`.
The public replay was executed from freshly extracted, checksum-verified
archives, and all three expected outcomes were verified. The modern code
mutation changes only raw export output, not the fixture page; it is a
deliberately planted negative control, **not an AI-generated repair**.
The rendered page comparison is assertion-only because the surrounding UI
changes between releases. The raw export is byte-exact.

This demonstrates a real whole-release migration with an observable workflow,
not a migration of a production data directory, a PHP-only causal experiment,
or proof of all DokuWiki features. Neither upstream project endorses this tool.
