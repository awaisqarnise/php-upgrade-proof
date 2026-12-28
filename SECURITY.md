# Security

This preview is intended only for isolated, disposable non-production test
environments. Never expose end-of-life PHP or supply production credentials.
The CLI can execute trusted native PHP without isolation if requested; avoid
that mode for untrusted code. The HTTP adapter does not sandbox the application
or verify that GET has no side effects. It uses IPv4 loopback only. Response
version headers are not cryptographic attestations. Baselines are not encrypted.

Do not attach secrets, customer records, proprietary code or raw baselines to
public issues. For security-sensitive problems use GitHub private vulnerability
reporting when enabled; otherwise do not publish exploit details.
