# PHP Upgrade Proof

[![Tests](https://github.com/awaisqarnise/php-upgrade-proof/actions/workflows/tests.yml/badge.svg)](https://github.com/awaisqarnise/php-upgrade-proof/actions/workflows/tests.yml)

**Your AI coding agent says the upgrade works. Does it still behave the same?**

PHP Upgrade Proof captures one real CLI or local HTTP workflow before an upgrade
and checks the upgraded version against that baseline. A successful exit code
or HTTP 200 is not enough: an exported identifier can lose leading zeros, a
report can select different records, or a page can quietly lose content.

This is a v0.1 preview for developers modernizing PHP applications, including
AI-assisted migrations. It is an independent check, not an upgrade agent.

## See it in action

A real [DokuWiki upgrade replay](examples/dokuwiki/README.md) moves from
PHP 5.6.40 to 8.4.28. The raw page export matches. A deliberately planted
source-only fault then loses leading zeros while both HTTP requests still
return 200; PHP Upgrade Proof rejects it. Try the reproducible demo.

## Install and use

Python 3.9+; no runtime Python dependencies. Install from source (or download the wheel from the GitHub Releases page). This preview is not published to PyPI.

```sh
git clone https://github.com/awaisqarnise/php-upgrade-proof.git
cd php-upgrade-proof
python3 -m pip install .
php-upgrade-proof --help
```

Prepare isolated copies of your app using your existing PHP runtimes, with the
same synthetic inputs. Run one explicit workflow before and after the upgrade.

```sh
php-upgrade-proof capture --app old-app --script export.php \
  --docker-image local-old-php --expect-version 5.6 --baseline /tmp/old.json
php-upgrade-proof check --app upgraded-app --script export.php \
  --docker-image local-new-php --expect-version 8.4 --baseline /tmp/old.json
```

For CLI stdin inputs add the same `--input fixture.csv` on both sides.
Or use the [HTTP adapter](HTTP-ADAPTER.md) with an explicit GET contract
against two prepared local servers. The old app need not be modified to install
a package. Exit 0 = match/capture; 1 = observed difference; 2 = no valid
comparison. Review differences; intentional changes may be acceptable.

- [CLI documentation](RUNTIME-ADAPTER.md)
- [HTTP documentation](HTTP-ADAPTER.md)
- [Public DokuWiki replay](examples/dokuwiki/README.md)
- [Verified release evidence and limitations](RELEASE-VALIDATION.md)

## Safety and limitations

Use disposable environments and fictional data. Legacy runtime images are
end-of-life and must not be deployed. CLI Docker mode uses preloaded, local
images, network-disabled, read-only app mounts and a non-root container.
HTTP mode checks a server you already prepared; it does not isolate the server.
No arbitrary app provisioning, database state diff, authenticated browser
flows, automatic code repairs or model-ranking claims. Verified versions are
listed in the release evidence, not all PHP releases. Matching one workflow
does not prove an entire application compatible.

```sh
python3 -m unittest discover -s tests -v
```

Contributions: report reproducible false matches or false differences with
synthetic data, exact versions, and a minimal workflow. Do not post private
application code or baseline data. See [CONTRIBUTING](CONTRIBUTING.md).
