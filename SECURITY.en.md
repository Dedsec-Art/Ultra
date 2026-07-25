# Security Policy

**Language:** [Deutsch](SECURITY.md) · English

## Supported Versions

Security fixes are prepared for the current `2.x` release.

## Reporting a Vulnerability

Do not post credentials, private disc information, or technical details of an
unresolved vulnerability in a public issue. Instead, use GitHub's enabled
[private vulnerability reporting](https://github.com/Dedsec-Art/Ultra/security/advisories/new)
feature so that the report reaches the project owner confidentially.

A report should include the affected version, reproducible steps, the potential
impact, and, if available, a minimal test case. Remove or fully redact real API
keys, personal paths, logs, and media files before submitting the report.

## Handling Accidentally Published Secrets

Treat every published key as compromised: first revoke or rotate it with the
provider, then remove it from both the working tree and the Git history. Merely
deleting it in a later commit is not sufficient.
