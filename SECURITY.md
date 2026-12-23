# Security Policy

## Supported Versions
| Version | Supported |
| --- | --- |
| `3.0.x` | Yes |
| `< 3.0.0` | Upgrade to `3.0.1+` |

## Security Architecture
- **No Macro / Shell Execution**: `MacroExecutionMode = 0` (`NEVER_EXECUTE`) and strict regex/schema guards block shell commands, `eval`, `vnd.sun.star.script:`, and dangerous Calc formulas (`=WEBSERVICE`, `=DDE`, `=SHELL`).
- **Local-First Privacy**: Startup validation refuses non-local `LANGUAGETOOL_URL` and `OLLAMA_URL` endpoints.
- **Auth & Rate Limiting**: Strong password policy (10+ chars, mixed case, digit, symbol), JWT bearer tokens (no plaintext passwords stored on disk by the `.oxt` extension), per-route RBAC, and sliding-window rate limits.

## Reporting a Vulnerability
Please **do not** open a public GitHub issue for security vulnerabilities. Report privately via GitHub Security Advisories on `https://github.com/ekutyebu/lo-ai-copilot/security/advisories/new`.
