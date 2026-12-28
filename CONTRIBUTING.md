# Contributing

Use a small public or original fixture, synthetic input and exact runtime
versions. A useful issue includes the expected behavior, the actual observed
result and steps to reproduce. A silent behavioral change is especially useful.

Run `python3 -m unittest discover -s tests -v` before proposing changes.
For a new feature, add a matching case, a deliberately failing control and
a setup-error case; distinguish runtime errors from successful-output changes.
Do not add downloaded third-party source, private holdouts, customer code,
credentials or actual user data. Explain any new dependency and license.

No published ranking is claimed. Contributions should improve reproducibility
and real workflow verification.
