# Security Policy

The Kant Project is a local-first toolkit; the threat model is small (local
PDFs, a local Postgres, an outbound OpenRouter API call from `agent/`). Even
so, if you spot something that looks exploitable, please report it privately
before opening a public issue.

## Reporting a vulnerability

Email **ruskin.patel23@gmail.com** with:

- a description of the issue,
- the affected module(s) and version / commit,
- reproduction steps if you have them,
- and any proposed mitigation.

Please do not file public GitHub issues for vulnerabilities. I'll acknowledge
within a few days and work with you on a fix and disclosure timeline.

## Supported versions

The project is pre-1.0. Only `main` is supported; fixes land there.

## Scope

In scope:

- Anything that lets an attacker exfiltrate data, execute code, or reach
  external services from a local install.
- API-key handling in `agent/` (OpenRouter) — the key should never leave the
  user's machine except in the outbound API call.
- SQL injection or path-traversal in the PDF / database paths.

Out of scope:

- DoS by feeding the crawler an enormous or malformed PDF.
- Issues that require an attacker to already have shell access on the
  machine running the tools.
