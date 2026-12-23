---
title: Lo Ai Copilot
emoji: ✦
colorFrom: indigo
colorTo: blue
sdk: gradio
sdk_version: 6.34.0
python_version: '3.11'
app_file: hf_entry.py
pinned: false
license: mit
---

<div align="center">
  <img src="docs/screenshots/logo.jpg" alt="LibreOffice AI Copilot Logo" width="96" />
  <h1>LibreOffice AI Copilot &amp; Theme Studio</h1>
  <p><strong>100% Local-First AI Copilot, Voice &amp; Vision Assistant, and 1-Click OS/Office Theme Studio for LibreOffice Writer, Calc &amp; Impress â€” by 2BigDev.</strong></p>

  <p>
    <a href="https://github.com/ekutyebu/lo-ai-copilot/actions/workflows/ci.yml"><img src="https://github.com/ekutyebu/lo-ai-copilot/actions/workflows/ci.yml/badge.svg" alt="CI & Release OXT" /></a>
    <a href="https://github.com/ekutyebu/lo-ai-copilot/releases/latest"><img src="https://img.shields.io/github/v/release/ekutyebu/lo-ai-copilot?color=3B82F6" alt="Latest Release" /></a>
    <a href="https://extensions.libreoffice.org/en/extensions/show/99932"><img src="https://img.shields.io/badge/LibreOffice%20Extensions-Published-18A303" alt="LibreOffice Extensions Store" /></a>
    <a href="https://lo-ai-copilot-api.onrender.com/docs"><img src="https://img.shields.io/badge/Live%20API-Render%20%2B%20Neon-46E3B7" alt="Live API Docs" /></a>
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-green.svg" alt="License: MIT" /></a>
    <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB" alt="Python 3.11+" />
    <img src="https://img.shields.io/badge/AI-Ollama%20Local%20LLM-0B0C0E" alt="Ollama Local LLM" />
    <a href="CONTRIBUTING.md"><img src="https://img.shields.io/badge/PRs-welcome-brightgreen.svg" alt="PRs Welcome" /></a>
  </p>
</div>

<p align="center">
  <img src="docs/screenshots/screenshot_writer_copilot.png" alt="LibreOffice AI Copilot Sidebar in Writer" width="760" />
</p>

---

## Why LibreOffice AI Copilot?

Cloud office copilots upload your private documents, charge monthly fees, and never customize your workspace. **LibreOffice AI Copilot** runs **100% locally** (`Ollama` + self-hosted `LanguageTool` + `LibreOffice UNO`), protects every file with **human-in-the-loop approval**, and transforms LibreOffice with **1-click OS & Microsoft Office themes** (including Tabbed Ribbon UI).

| Feature | LibreOffice AI Copilot | Cloud Office Copilots |
| :--- | :---: | :---: |
| **100% Local & Private (No Cloud Data Leak)** | âœ… | âŒ |
| **Works in Writer, Calc & Impress** | âœ… | âœ… |
| **1-Click Whole-App & MS Office Ribbon Themes** | âœ… | âŒ |
| **Voice Dictation (`ðŸŽ¤`) & Vision Upload (`ðŸ“Ž`)** | âœ… | Partial |
| **Free & Open Source (MIT)** | âœ… | âŒ |

---

## Key Features (`v3.11.0`)
- **Docked `AI Copilot` Sidebar (`Writer`, `Calc`, `Impress`)**:
  - Rounded high-contrast chat UI matching modern AI IDEs.
  - **`+ New`** chat, **`History â–¾`** dropdown (recent chats, Project Workspaces, `+ New Project...`), **`Actions â–¾`** dropdown (`âœŽ Proofread Selection`, `âœ¦ + Proposal`, `â†» Rewrite Selection`, and chat modes), and live **`Model`** dropdown.
  - **`ðŸ“Ž` Upload** (images via `/api/v1/copilot/vision/extract` + documents) and **`ðŸŽ¤` Voice Chat** (local offline dictation).
  - Same-window proposal insertion (`Title`, `Heading 1/2`, paragraphs, bullet lists, native tables), non-freezing animated loaders, and under-bubble **`âœŽ Edit`** & **`â†» Retry`**.
- **1-Click `Copilot Theme` Tab**:
  - Curated themes: **Copilot Midnight/Daylight** (auto-matched to Windows/Ubuntu OS Light/Dark mode), **Ubuntu Yaru (Dark/Light)**, **macOS Sonoma (Dark/Light)**, and **Microsoft Office 365 (Dark/Light)** â€” plus custom AI-generated themes.
  - **Microsoft Office Tabbed Ribbon Mode**: Selecting **Microsoft Office 365** automatically switches LibreOffice to Tabbed Ribbon (`notebookbar.ui`).
- **FastAPI REST API (`/api/v1`), MCP Server & Slash Skills**:
  - Mandatory JWT Auth + RBAC, Neon/PostgreSQL persistence, immutable SHA-256 document versioning, SSE streaming, Personas, Word-level diffs, and cited RAG.
  - Stdio JSON-RPC 2.0 MCP server ([mcp_server.py](mcp_server.py)) + slash skills (`/help`, `/summarize`, `/table`, `/translate`, `/theme`).

---

## Which AI Model Should You Choose? (Model Comparison)

Switch models anytime using the **`Model`** dropdown in the Sidebar (`ollama pull <model>`):

| Model | Best For | Speed (CPU / 8 GB RAM) | Recommendation |
| :--- | :--- | :--- | :--- |
| **`llama3.2:1b`** | Fast drafting, quick proposals, low-RAM laptops | âš¡ Fastest (~10â€“15 tok/s) | **Best Default for 8 GB RAM / CPU** |
| **`qwen2.5:3b`** | Structured JSON `DocumentPlan`, tables, Calc formulas, themes | ðŸš€ Fast | **Best Accuracy-to-Speed Balance** |
| **`qwen2.5:7b`** | Complex multi-section reports, JSON schemas, reasoning | ðŸ¢ Moderate (16 GB+ RAM) | **Best Overall Quality (16 GB+ RAM)** |
| **`llama3.2:3b`** | Natural Writer prose, email/letter tone, rewrites | ðŸš€ Fast | Great all-rounder for Writer |
| **`gemma2:2b`** | Crisp summarization, bullet points, concise edits | âš¡ Very Fast | Ideal for quick summaries |
| **`mistral`** | Long-form writing, nuanced tone, European languages | ðŸ¢ Moderate (16 GB+ RAM) | Strong prose & multilingual tasks |

> **TL;DR:** On an **8 GB RAM / CPU-only** machine, use **`llama3.2:1b`** for speed or **`qwen2.5:3b`** for the sharpest tables/themes. On **16 GB+ RAM or GPU**, **`qwen2.5:7b`** delivers the highest overall quality.

---

## Live Links
- **LibreOffice Extensions Store:** [LibreOffice AI Copilot (Extension #99932)](https://extensions.libreoffice.org/en/extensions/show/99932)
- **GitHub Latest `.oxt` Release:** [github.com/ekutyebu/lo-ai-copilot/releases/latest](https://github.com/ekutyebu/lo-ai-copilot/releases/latest)
- **Live Cloud API & Interactive Swagger Docs:** [lo-ai-copilot-api.onrender.com/docs](https://lo-ai-copilot-api.onrender.com/docs) ([Health Check](https://lo-ai-copilot-api.onrender.com/health))
- **Demo Account:** `editor@copilot.local` / `EditorPass123!` (or click **Create Account** in the extension)

---

## Quick Start

### 1. Install the LibreOffice Extension (`.oxt` â€” Windows, Ubuntu, macOS)
1. Download `lo-ai-copilot.oxt` from [**Latest Release**](https://github.com/ekutyebu/lo-ai-copilot/releases/latest) or the [**LibreOffice Extensions Store**](https://extensions.libreoffice.org/en/extensions/show/99932).
2. In LibreOffice: **Tools â†’ Extension Manager... â†’ Add...** -> select `lo-ai-copilot.oxt`.
3. Restart LibreOffice completely and open the Sidebar (`Ctrl+F5`).
4. **Sign In** (`editor@copilot.local` / `EditorPass123!` or **Create Account**) â€” connects automatically to the live `https://lo-ai-copilot-api.onrender.com` backend + Neon PostgreSQL! For local AI generation, make sure [Ollama](https://ollama.com) is running (`ollama pull llama3.2:1b`).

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
- [**User Guide (`docs/USER_GUIDE.md`)**](docs/USER_GUIDE.md) â€” Installing, chatting, `Actions â–¾`, `Model` selection, `ðŸ“Ž` Upload, `ðŸŽ¤` Voice, and 1-click theming.
- [**Release Notes (`RELEASE_NOTES.md`)**](RELEASE_NOTES.md) â€” What's new in `v3.11.0` and recent releases.
- [**Architecture (`docs/architecture.md`)**](docs/architecture.md) â€” System architecture, ERD, and sequence diagrams.
- [**OpenAPI Spec (`docs/openapi.json`)**](docs/openapi.json) â€” Exported OpenAPI 3.x schema.
- [**Store Publishing (`docs/STORE_PUBLISHING.md`)**](docs/STORE_PUBLISHING.md) â€” LibreOffice Extensions Store & auto-update feed guide.
- [**Changelog (`CHANGELOG.md`)**](CHANGELOG.md) | [**Contributing (`CONTRIBUTING.md`)**](CONTRIBUTING.md) | [**Security (`SECURITY.md`)**](SECURITY.md)

---

## Contributing & Community
If this project helps you, **â­ Star the repo** so more LibreOffice & local-AI users can discover it!  
Ways to contribute (see [CONTRIBUTING.md](CONTRIBUTING.md)):
- Add new OS/IDE theme presets or icon refinements.
- Improve Calc formula / Impress slide generation prompts.
- Add Linux/macOS offline voice backends (`vosk` / `whisper.cpp`).
- Report bugs or share feature ideas in **GitHub Issues**.

