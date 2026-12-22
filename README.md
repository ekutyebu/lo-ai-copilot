# Open-Source LibreOffice AI Copilot & Document Automation API

A local-first AI assistant, document automation REST API, and cross-platform LibreOffice `.oxt` extension (`Writer`, `Calc`, `Impress`) built around human-in-the-loop approval, immutable SHA-256 versioning, RBAC, offline workspace RAG, and local privacy.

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

## Quick Start (Windows Native — Zero Docker)
1. Copy `.env.example` to `.env` and configure `DATABASE_URL` and `JWT_SECRET`.
2. Activate `.venv` and install dependencies:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
3. Run PostgreSQL migrations & seed fictional users (`admin@copilot.local`, `editor@copilot.local`, `reviewer@copilot.local`, `reader@copilot.local`):
   ```powershell
   alembic upgrade head
   python -m app.seed
   ```
4. Start all local services (`LanguageTool :8081`, `LibreOffice UNO :2002`, `FastAPI :8000`):
   ```powershell
   .\scripts\start_services.ps1
   ```
5. Run automated tests:
   ```powershell
   pytest -v --tb=short
   ```
6. Build & install the LibreOffice extension:
   ```powershell
   .\scripts\build_oxt.ps1
   ```
   Then install `dist\lo-ai-copilot-2.7.0.oxt` via LibreOffice **Tools → Extension Manager → Add...** (see [docs/STORE_PUBLISHING.md](docs/STORE_PUBLISHING.md) for `extensions.libreoffice.org` submission).

## Documentation
- [docs/architecture.md](docs/architecture.md) — Architecture, Actor Matrix, ERD, and Sequence Diagrams
- [docs/REPORT_AND_EVIDENCE.md](docs/REPORT_AND_EVIDENCE.md) — Technical Report, LIVE/MOCK Provider Evidence, and 5 Mandatory Demos
- [docs/openapi.json](docs/openapi.json) — Exported OpenAPI 3.x Specification
- [docs/STORE_PUBLISHING.md](docs/STORE_PUBLISHING.md) — Windows Setup & LibreOffice Extensions Store Publishing Guide
