# Security policy

## Reporting a vulnerability
Report privately via GitHub: **Security tab > Report a vulnerability**. Do not open a public issue.
Never post API keys, tokens, passwords or customer data in reports; redact them.

Expect an acknowledgement within a few days. This is a small team, so there is no formal SLA, but credential-exposure reports are handled first.

## Supported versions
Only the latest release on `main` receives fixes.

## If a secret leaks
Rotate immediately; see the "Rotating secrets" section of [docs/operations.md](docs/operations.md). Removing a secret from Git history does not make it safe again.

## Design notes
How the system is protected, and what it does not protect against: [docs/security.md](docs/security.md).
