# Contributing to LibreOffice AI Copilot (by 2BigDev)

Thank you for helping build a local-first, privacy-respecting AI Copilot for LibreOffice!

## Core Architectural Rules (Must Be Preserved)
1. **Human Approval**: AI never mutates documents without explicit user confirmation.
2. **No Dangerous Execution**: Never execute shell commands, macros (`MacroExecutionMode = 0`), or unvalidated formulas (`=WEBSERVICE`, `=DDE`, `=SHELL`).
3. **Local-First Privacy**: Never send document content to external endpoints by default (`validate_local_privacy()`).
4. **Immutable Versioning**: Every applied edit creates a new version (`v2`, `v3`, ...) with SHA-256 and an `audit_events` record.
5. **Resource Ownership & RBAC**: Enforce `get_owned_document` and role checks on every route.

## Development Setup (Ubuntu Linux — Primary)
```bash
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip python3-uno \
  libreoffice-writer libreoffice-calc libreoffice-impress default-jre postgresql

cp .env.example .env
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
python -m app.seed
```

## Running Tests & Building the `.oxt` Extension
```bash
# Run full automated test suite
pytest -v --tb=short

# Package LibreOffice .oxt extension (Linux/macOS/Windows)
python -c "
import pathlib, zipfile
ext = pathlib.Path('extension')
pathlib.Path('dist').mkdir(exist_ok=True)
with zipfile.ZipFile('dist/lo-ai-copilot.oxt', 'w', zipfile.ZIP_DEFLATED) as zf:
    for p in sorted(ext.rglob('*')):
        if p.is_file() and p.name != 'update.xml':
            zf.write(p, p.relative_to(ext).as_posix())
"
```

## Pull Request Guidelines
- Keep PRs focused and small.
- Add or update tests in `tests/test_api.py` for any new endpoint or security rule.
- Document every user-facing change under `[Unreleased]` in `CHANGELOG.md`.
- Never commit `.env`, `workspace/`, or personal credentials.
