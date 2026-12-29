# PHP Upgrade Proof

[![Tests](https://github.com/awaisqarnise/php-upgrade-proof/actions/workflows/tests.yml/badge.svg)](https://github.com/awaisqarnise/php-upgrade-proof/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/awaisqarnise/php-upgrade-proof)](https://github.com/awaisqarnise/php-upgrade-proof/releases)

**Your upgrade runs. Does it still behave the same?**

PHP Upgrade Proof saves the output of one real workflow before an upgrade, then
runs the same workflow on the upgraded app and compares. A clean exit code or an
HTTP 200 is not proof. An export can lose leading zeros, a report can pick
different rows, or a page can quietly lose content, and the script still exits 0.

It works for upgrades done by hand, by Rector, or by an AI coding agent. It is a
checker, not an upgrade tool.

![Demo: an unchanged copy matches, a copy with a planted leading-zero bug is flagged](docs/demo.gif)

## Try it in 60 seconds

You need Python 3.9+ and any PHP CLI. No Docker needed for this demo.

```sh
git clone https://github.com/awaisqarnise/php-upgrade-proof.git
cd php-upgrade-proof
python3 -m pip install .

cp -r examples/runtime-adapter/legacy old-app
cp -r examples/runtime-adapter/legacy same-app
cp -r examples/runtime-adapter/regression upgraded-app

php-upgrade-proof capture --app old-app --script export.php \
  --input examples/runtime-adapter/input.csv --php-bin "$(command -v php)" \
  --baseline /tmp/pup-baseline.json

php-upgrade-proof check --app same-app --script export.php \
  --input examples/runtime-adapter/input.csv --php-bin "$(command -v php)" \
  --baseline /tmp/pup-baseline.json

php-upgrade-proof check --app upgraded-app --script export.php \
  --input examples/runtime-adapter/input.csv --php-bin "$(command -v php)" \
  --baseline /tmp/pup-baseline.json --show-diff
```

The input file has an ID with leading zeros, `004217`. `upgraded-app` has one
planted change that strips them. Real output from PHP 8.4:

```text
Captured baseline on PHP 8.4.29 (45 output bytes).
Matched: PHP 8.4.29 → 8.4.29 (45 output bytes).
Mismatch: PHP 8.4.29 → 8.4.29; first difference on line 2, byte 23 (baseline: 45 bytes; upgrade: 43 bytes).
  Baseline near difference: b'uipment_id,quantity\n004217,248\n763512,555\n\n'
  Upgrade near difference:  b'uipment_id,quantity\n4217,248\n763512,555\n\n'
```

Both scripts exit 0. Only the comparison shows that `004217` became `4217`.

| Exit code | Meaning |
| --- | --- |
| 0 | Baseline saved, or the upgraded workflow matched |
| 1 | The workflow ran, but the output changed |
| 2 | Setup or runtime problem, so there is no valid comparison |

## Use it on your own app

1. Make disposable copies of the old app and the upgraded app, with fictional data.
2. Pick one workflow that prints what you care about, for example a CLI export.
3. Run `capture` on the old copy and `check` on the upgraded copy.
4. Read every difference. Some changes are intended. The tool tells you where to look.

For real legacy versions, use Docker with local images instead of `--php-bin`:

```sh
php-upgrade-proof capture --app old-app --script export.php \
  --docker-image local-old-php --expect-version 5.6 --baseline /tmp/old.json
php-upgrade-proof check --app upgraded-app --script export.php \
  --docker-image local-new-php --expect-version 8.4 --baseline /tmp/old.json
```

Docker mode uses images already on your machine. It never pulls, turns off
networking, mounts the app read-only, and runs as a non-root user.

For web apps, the [HTTP adapter](HTTP-ADAPTER.md) compares GET requests against
two local servers you start yourself.

## Real upgrades it was checked on

| Case | Result |
| --- | --- |
| [DokuWiki](examples/dokuwiki/README.md) 2018-04-22c to 2025-05-14b, PHP 5.6.40 to 8.4.28 | Raw page export matched byte for byte (124 bytes). A planted fault in the exporter still returned HTTP 200 but lost leading zeros (120 bytes). The tool rejected it. |
| [PHP Markdown](https://github.com/michelf/php-markdown) Extra Classic 1.2.8 to Lib 2.0.0, PHP 5.2.17 to 8.4.28 | HTML output matched exactly (94 bytes). |
| [TypiCMS](https://github.com/TypiCMS/TypiCMS/tree/a802122faa4f7af8c9284e935bb6a71a28b50cd4) on Laravel 4.2.17, PHP 5.6.40 | Public page and draft status checked. A deliberate template change returned 200 but lost content, and the tool flagged it. |
| Unchanged report script, PHP 5.2.17 vs 8.4.28 | `strtotime("last week")` picked different rows on the two versions. Both runs succeeded. The tool flagged the difference. |

The planted faults are controls I added on purpose. They are not AI-generated fixes.
Details are in [RELEASE-VALIDATION.md](RELEASE-VALIDATION.md).

## Why I built it

I ran a small benchmark of AI coding tools on legacy PHP upgrades: 45 runs across
5 cases, 3 repeats each, with a 20-minute cap. Passing the basic test was not
always the same as keeping the old behavior. That pushed me to build a check that
compares behavior, not just exit codes. The benchmark is separate from this tool,
and this repo does not rank any model.

## Limits

- It checks the workflows you give it. A match does not prove the whole app is compatible.
- No database diff, no logged-in browser flows, no automatic repairs.
- You prepare the PHP runtimes and app dependencies yourself.
- Verified versions: CLI on PHP 5.2.17, 5.6.40, 7.4.33 and 8.4.28. Web on PHP 5.6.40 and 8.4.28.
- CLI baselines store the raw output. Keep them private.
- Use disposable environments and fictional data. Old PHP versions are end-of-life.

## Install

From source, as shown above. Or download the wheel from the
[Releases page](https://github.com/awaisqarnise/php-upgrade-proof/releases).
Not on PyPI yet.

## Docs

- [CLI runner](RUNTIME-ADAPTER.md)
- [HTTP adapter](HTTP-ADAPTER.md)
- [DokuWiki replay](examples/dokuwiki/README.md)
- [Release validation and limitations](RELEASE-VALIDATION.md)

## Contributing

Bug reports with a small reproducible case are very welcome, especially a false
match or a false difference. Use synthetic data only. See [CONTRIBUTING](CONTRIBUTING.md).

```sh
python3 -m unittest discover -s tests -v
```

MIT license.
