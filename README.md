# Open-Source LibreOffice AI Copilot & Document Automation API

[![CI & Release OXT](https://github.com/ekutyebu/lo-ai-copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/ekutyebu/lo-ai-copilot/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

A local-first AI assistant, document automation REST API, and cross-platform LibreOffice `.oxt` extension (`Writer`, `Calc`, `Impress`) by **2BigDev**, built around human-in-the-loop approval, immutable SHA-256 versioning, RBAC, offline workspace RAG, and local privacy.

## Core Principles
1. **Human Approval**: AI never edits files directly (`proposed -> approved -> applied` / `Grant Permission & Apply`).
2. **No Dangerous Execution**: No shell commands, no macros (`MacroExecutionMode = NEVER_EXECUTE`), no arbitrary tool calls.
3. **Privacy (Local-First)**: Documents stay on `localhost` (`Ollama` + self-hosted `LanguageTool`). Startup checks refuse external/public endpoints.
4. **Versioning**: Original files are preserved; every approved change creates `v2`, `v3`, etc. with SHA-256 hashes and `audit_events`.
5. **Ownership & RBAC**: Resource-level authorization (`admin`, `editor`, `reviewer`, `reader`).

## Features
- **FastAPI REST API (`/api/v1`)**: Auth/JWT, document import/templates, UNO paragraph/sheet/slide extraction, Ollama structured rewrites & full `DocumentPlan` blueprints, LanguageTool proofreading, Theme Studio, offline workspace RAG (`app/services/rag.py`), PDF export, version restore, and audit log (`GET /api/v1/copilot/audit`).
- **Web UI (`http://localhost:8000/`)**: Dark obsidian chat workspace with distinct user/AI message bubbles, permission review cards, version history, theme presets, settings modal, and security audit viewer.
- **LibreOffice `.oxt` Extension (`dist/lo-ai-copilot-2.7.0.oxt`)**: Docked Sidebar tab (`CopilotDeck`) for Writer, Calc, and Impress with message bubbles, quick-action chips, live document editing (`edit_doc`), theme application, and settings configuration.
- **CI/CD**: GitHub Actions workflow (`.github/workflows/ci.yml`) running Pytest and packaging `lo-ai-copilot.oxt`.

## Quick Start (Ubuntu Linux — Primary Target)
1. Install system packages (`python3-uno`, LibreOffice, PostgreSQL, Java JRE):
   ```bash
   sudo apt update
   sudo apt install -y git python3 python3-venv python3-pip python3-uno \
     libreoffice-writer libreoffice-calc libreoffice-impress default-jre curl postgresql
   ```
2. Copy `.env.example` to `.env`, create the `copilot` PostgreSQL user & database, and create the virtual environment with `--system-site-packages` (required for `uno`):
   ```bash
   cp .env.example .env
   python3 -m venv --system-site-packages .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   alembic upgrade head
   python -m app.seed
   ```
3. Start local services (Ollama `:11434`, LanguageTool `:8081`, LibreOffice headless `:2002`, FastAPI `:8000`):
   ```bash
   ollama pull llama3.2:1b
   soffice --headless --invisible --norestore -env:UserInstallation=file:///tmp/lo_profile_api --accept="socket,host=127.0.0.1,port=2002;urp;" &
   uvicorn app.main:app --reload
   ```
4. Run automated tests:
   ```bash
   pytest -v --tb=short
   ```
5. Install the cross-platform `.oxt` extension (`dist/lo-ai-copilot.oxt`, works on Ubuntu, macOS, and Windows) via LibreOffice **Tools → Extension Manager → Add...** (see [docs/STORE_PUBLISHING.md](docs/STORE_PUBLISHING.md) for `extensions.libreoffice.org` submission & auto-update setup).

## Documentation
- [docs/architecture.md](docs/architecture.md) — Architecture, Actor Matrix, ERD, and Sequence Diagrams
- [docs/REPORT_AND_EVIDENCE.md](docs/REPORT_AND_EVIDENCE.md) — Technical Report, LIVE/MOCK Provider Evidence, and 5 Mandatory Demos
- [docs/openapi.json](docs/openapi.json) — Exported OpenAPI 3.x Specification
- [docs/STORE_PUBLISHING.md](docs/STORE_PUBLISHING.md) — Setup & LibreOffice Extensions Store Publishing Guide
- [CHANGELOG.md](CHANGELOG.md) — Version History
- [CONTRIBUTING.md](CONTRIBUTING.md) — How to Contribute
- [SECURITY.md](SECURITY.md) — Security Model & Vulnerability Reporting

## Contributing
Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), and check open issues or submit a PR.
