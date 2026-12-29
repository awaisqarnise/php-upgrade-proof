# v0.1 release validation

Scope: CLI and local HTTP GET workflow verification. This is a small
open-source preview, designed as an independent behavior check for AI-assisted
and human-written upgrades. No model leaderboard is included.

| Test | Actual result |
|---|---|
| [PHP Markdown](https://github.com/michelf/php-markdown), Extra Classic 1.2.8 → Lib 2.0.0, PHP 5.2.17 → 8.4.28 | Two old captures matched; target HTML matched exactly (94 bytes). Versions of library and interpreter both changed. |
| [TypiCMS Laravel 4.2.17](https://github.com/TypiCMS/TypiCMS/tree/a802122faa4f7af8c9284e935bb6a71a28b50cd4), PHP 5.6.40 + MySQL 5.7.44 | 55 locked runtime packages installed offline, 21 migrations, public page 200 and draft 404. Packaged HTTP capture passed twice. Separate deliberate template change returned 200 but verifier flagged missing content (2,119 → 2,113 bytes). No modern TypiCMS upgrade was performed. |
| [DokuWiki](examples/dokuwiki/README.md), 2018-04-22c → 2025-05-14b, PHP 5.6.40 → 8.4.28 | Real page and raw-export HTTP contract matched. A deliberately changed raw exporter returned HTTP 200 but lost leading zeros; verifier rejected it (124 → 120 bytes). Reproduction script included. |
| Synthetic CLI workflow, PHP 5.2.17 → 8.4.28 | Identical file export matched; planted leading-zero loss failed. |
| CLI PHP date behavior, unchanged code | PHP 5.2.17 vs 8.4.28 selected different report rows for "last week", a documented [language behavior change](https://bugs.php.net/bug.php?id=52143). Explicit "-1 week" matched. A difference is a review signal, not automatically a bug. |

Exact verified CLI runtimes: PHP 5.2.17, 5.6.40, 7.4.33, 8.4.28.
Exact verified web runtimes: PHP 5.6.40, 8.4.28. Other versions are not yet
certified; the CLI accepts version 5.2 and later when a compatible runtime
is supplied. Legacy PHP 5.2 web support and dependency provisioning are not
implemented. No client or employer source, data or credentials were used.
Third-party source and test archives are not redistributed.

The historical benchmark investigation (45 runs, 3 contestants, 5 scored
cases, 3 repeats) remains separate from the released tool. It motivated
independent behavior verification, not a claim of model superiority.

## Package verification

The clean release tree passed 21 automated tests on Python 3.11. An offline
wheel was built and installed into a fresh virtual environment; its installed
CLI reproduced the public Markdown 94-byte match and its installed HTTP
command matched the real upgraded DokuWiki contract. After publication, [GitHub Actions](https://github.com/awaisqarnise/php-upgrade-proof/actions/runs/52413101596) confirmed all 21 tests pass on Python 3.9, 3.11, and 3.13 using Ubuntu 24.04. The original Ubuntu-latest runner did not provide Python 3.9; the matrix was pinned to a compatible runner.
