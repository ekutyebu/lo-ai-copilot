<div align="center">
  <img src="docs/screenshots/logo.jpg" alt="LibreOffice AI Copilot Logo" width="96" />
  <h1>LibreOffice AI Copilot &amp; Theme Studio</h1>
  <p><strong>Local-first AI Copilot, 1-click whole-app Theme Studio, and Document Automation Suite for LibreOffice Writer, Calc &amp; Impress — by 2BigDev.</strong></p>

  <p>
    <a href="https://github.com/ekutyebu/lo-ai-copilot/actions/workflows/ci.yml"><img src="https://github.com/ekutyebu/lo-ai-copilot/actions/workflows/ci.yml/badge.svg" alt="CI & Release OXT" /></a>
    <a href="https://github.com/ekutyebu/lo-ai-copilot/releases/latest"><img src="https://img.shields.io/github/v/release/ekutyebu/lo-ai-copilot?color=3B82F6" alt="Latest Release" /></a>
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-green.svg" alt="License: MIT" /></a>
    <img src="https://img.shields.io/badge/LibreOffice-Writer%20%7C%20Calc%20%7C%20Impress-18A303" alt="LibreOffice Support" />
    <img src="https://img.shields.io/badge/AI-Ollama%20Local%20LLM-0B0C0E" alt="Ollama Local LLM" />
    <a href="CONTRIBUTING.md"><img src="https://img.shields.io/badge/PRs-welcome-brightgreen.svg" alt="PRs Welcome" /></a>
  </p>
</div>

<p align="center">
  <img src="docs/screenshots/screenshot_writer_copilot.jpg" alt="LibreOffice AI Copilot Sidebar in Writer" width="760" />
</p>

---

## Why LibreOffice AI Copilot?

Most AI office plugins send your private documents to cloud APIs and overwrite files without guardrails. **LibreOffice AI Copilot** runs **100% locally** (`Ollama` + self-hosted `LanguageTool` + `LibreOffice UNO`), keeps you in control with **human-in-the-loop approval**, and brings an **Antigravity-inspired Sidebar & Theme Studio** directly into LibreOffice.

### Key Features
- **Docked `AI Copilot` Sidebar (`Writer`, `Calc`, `Impress`)**:
  - Rounded high-contrast chat UI with **`+ New`** chat, **`History ▾`** dropdown (recent chats + Project Workspaces + `+ New Project...`), **`📎` File/Vision Upload**, and **`🎤` Local Voice Input**.
  - Same-window proposal insertion (`Title`, `Heading 1/2`, paragraphs, bullet lists, native tables), non-freezing animated loaders, and under-bubble **`✎ Edit`** & **`↻ Retry`** controls.
  - Multi-model selector (`llama3.2:1b`, `llama3.2:3b`, `qwen2.5:3b/7b`, `mistral`, `gemma2:2b`).
  - First-install Theme Manager onboarding & post-update **What's New & How to Use** release notes dialog.
- **1-Click `Copilot Theme` Tab**:
  - Curated OS & Office themes: **Copilot Midnight/Daylight** (auto-matched to OS Light/Dark), **Ubuntu Yaru (Dark/Light)**, **macOS Sonoma (Dark/Light)**, and **Microsoft Office 365 (Dark/Light)** — plus user-generated themes and in-tab AI theme generator.
  - **Microsoft Office Tabbed Ribbon Mode**: Applying **Microsoft Office 365** switches LibreOffice's toolbar layout to `notebookbar.ui` (Tabbed Ribbon), while OS/Default themes use Standard Toolbar + Sidebar.
- **FastAPI REST API (`/api/v1`) & Web Studio**:
  - Mandatory JWT Auth + RBAC (`admin`, `editor`, `reviewer`, `reader`), Neon/PostgreSQL persistence, immutable SHA-256 document versioning, and audit logging.
  - SSE streaming (`/api/v1/copilot/chat/stream`), Custom Personas & Project Workspaces, Word-level inline diffs, local Vision extraction, and cited workspace RAG.
- **MCP Server & Slash Skills**:
  - Stdio JSON-RPC 2.0 MCP server ([mcp_server.py](mcp_server.py)) exposing `list_paragraphs`, `propose_rewrite`, `proofread_text`, and `compute_word_diff`.
  - Built-in slash skills: `/help`, `/summarize`, `/table`, `/translate`, `/theme`.

---

## Core Security & Privacy Rules
1. **Human Approval**: AI never edits files directly (`proposed -> approved -> applied` / `✓ Grant Permission & Apply`).
2. **No Dangerous Execution**: Shell commands, macros (`MacroExecutionMode = NEVER_EXECUTE`), and dangerous spreadsheet formulas (`=WEBSERVICE`, `=DDE`, `=SHELL`) are blocked.
3. **Local-First Privacy**: Documents and prompts stay on `127.0.0.1` (`Ollama` + local `LanguageTool`).
4. **Immutable Versioning**: Every approved change creates a new SHA-256-hashed version (`v1`, `v2`, ...) with `audit_events`.
5. **RBAC & Ownership**: Strict per-user resource ownership and role checks.

---

## Quick Start

### 1. Install the LibreOffice Extension (`.oxt` — Windows, Ubuntu, macOS)
1. Download `lo-ai-copilot.oxt` from [**Latest Release**](https://github.com/ekutyebu/lo-ai-copilot/releases/latest) (or the LibreOffice Extensions Store).
2. In LibreOffice: **Tools → Extension Manager... → Add...** -> select `lo-ai-copilot.oxt`.
3. Restart LibreOffice completely and open the Sidebar (`Ctrl+F5`).

### 2. Run Local Services (Windows)
```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
ollama pull llama3.2:1b
.\scripts\start_services.ps1
```

### 3. Run Local Services (Ubuntu Linux)
```bash
sudo apt update && sudo apt install -y python3-uno libreoffice-writer libreoffice-calc libreoffice-impress default-jre postgresql
cp .env.example .env
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
ollama pull llama3.2:1b
uvicorn app.main:app --reload
```

### 4. Run Automated Tests
```bash
pytest -v --tb=short
```

---

## Documentation
- [**User Guide (`docs/USER_GUIDE.md`)**](docs/USER_GUIDE.md) — Step-by-step guide for installing, chatting, editing, retrying, and 1-click theming.
- [**Release Notes (`RELEASE_NOTES.md`)**](RELEASE_NOTES.md) — What's new in `v3.7.0` and recent releases.
- [**Architecture (`docs/architecture.md`)**](docs/architecture.md) — System architecture, ERD, and sequence diagrams.
- [**OpenAPI Spec (`docs/openapi.json`)**](docs/openapi.json) — Exported OpenAPI 3.x schema.
- [**Store Publishing (`docs/STORE_PUBLISHING.md`)**](docs/STORE_PUBLISHING.md) — LibreOffice Extensions Store & auto-update feed guide.
- [**Changelog (`CHANGELOG.md`)**](CHANGELOG.md) | [**Contributing (`CONTRIBUTING.md`)**](CONTRIBUTING.md) | [**Security (`SECURITY.md`)**](SECURITY.md)

---

## Contributing & Support
If you find this project useful, please **⭐ Star the repository** on GitHub!  
PRs, theme presets, and bug reports are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).
