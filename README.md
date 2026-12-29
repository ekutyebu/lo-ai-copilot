<div align="center">
  <img src="docs/screenshots/logo.jpg" alt="LibreOffice AI Copilot Logo" width="96" />
  <h1>LibreOffice AI Copilot &amp; Theme Studio</h1>
  <p><strong>100% Local-First AI Copilot, Voice &amp; Vision Assistant, and 1-Click OS/Office Theme Studio for LibreOffice Writer, Calc &amp; Impress — by 2BigDev.</strong></p>

  <p>
    <a href="https://github.com/ekutyebu/lo-ai-copilot/actions/workflows/ci.yml"><img src="https://github.com/ekutyebu/lo-ai-copilot/actions/workflows/ci.yml/badge.svg" alt="CI & Release OXT" /></a>
    <a href="https://github.com/ekutyebu/lo-ai-copilot/releases/latest"><img src="https://img.shields.io/github/v/release/ekutyebu/lo-ai-copilot?color=3B82F6" alt="Latest Release" /></a>
    <a href="https://extensions.libreoffice.org/en/extensions/show/99932"><img src="https://img.shields.io/badge/LibreOffice%20Extensions-Published-18A303" alt="LibreOffice Extensions Store" /></a>
    <a href="https://lo-ai-copilot-api.onrender.com/docs"><img src="https://img.shields.io/badge/Live%20API-Render%20%2B%20Neon-46E3B7" alt="Live API Docs" /></a>
    <a href="https://2bigdev-web.vercel.app"><img src="https://img.shields.io/badge/Vercel-2BigDev%20Live%20Portal-000000?logo=vercel&logoColor=white" alt="Deployed on Vercel — 2BigDev Portal" /></a>
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-green.svg" alt="License: MIT" /></a>
    <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB" alt="Python 3.11+" />
    <img src="https://img.shields.io/badge/AI-Ollama%20Local%20LLM-0B0C0E" alt="Ollama Local LLM" />
    <a href="CONTRIBUTING.md"><img src="https://img.shields.io/badge/PRs-welcome-brightgreen.svg" alt="PRs Welcome" /></a>
    <a href="SPONSORS.md"><img src="https://img.shields.io/badge/Sponsor-%E2%9D%A4-ea4aaa?logo=githubsponsors" alt="Sponsor this project" /></a>
    <a href="https://m8ven.ai/mcp/ekutyebu/lo-ai-copilot"><img src="https://img.shields.io/badge/M8ven-Trust%20Index-0EA5E9" alt="M8ven Trust Index" /></a>
    <a href="https://antigravity.google"><img src="https://img.shields.io/badge/AI--Assisted%20by-Google%20Antigravity-4285F4?logo=google&logoColor=white" alt="AI-Assisted by Google Antigravity" /></a>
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
| **100% Local & Private (No Cloud Data Leak)** | ✅ | ❌ |
| **Works in Writer, Calc & Impress** | ✅ | ✅ |
| **1-Click Whole-App & MS Office Ribbon Themes** | ✅ | ❌ |
| **Voice Dictation (`🎤`) & Vision Upload (`📎`)** | ✅ | Partial |
| **Free & Open Source (MIT)** | ✅ | ❌ |

---

## Key Features (`v3.12.2`)
- **Docked `AI Copilot` Sidebar (`Writer`, `Calc`, `Impress`)**:
  - Rounded high-contrast chat UI matching modern AI IDEs.
  - **`+ New`** chat, **`History ▾`** dropdown (recent chats, Project Workspaces, `+ New Project...`), **`?`** Help & Live Updates button, **`⚙`** 4-section Settings, **`Actions ▾`** dropdown (`✎ Proofread Selection`, `✦ + Proposal`, `↻ Rewrite Selection`, and chat modes), and live **`Model`** dropdown.
  - **`📎` Upload** (images via `/api/v1/copilot/vision/extract` + documents) and **`🎤` Voice Chat** (local offline dictation).
  - Same-window proposal insertion (`Title`, `Heading 1/2`, paragraphs, bullet lists, native tables), non-freezing animated loaders, `502`/`503` cold-start auto-retry, and under-bubble **`✎ Edit`** & **`↻ Retry`**.
- **Zero-Knowledge Privacy, Portable History Folder & Personal DB (BYODB)**:
  - Mandatory account authentication keeps access secure, while **all chat history, workspaces, and API keys stay 100% private on your device or personal database** (`no_server_history: true` — never shared with or logged by 2BigDev).
  - Choose **any local folder** (`Export Backup JSON` / `Import from Folder...`) to copy your entire history between computers, or link your own **`sqlite:///`**, **`postgresql://`**, **`mysql://`**, **`libsql://` (Turso)**, or **`mongodb+srv://`** database with 1-click **Test & Init**.
- **Universal BYOK (Bring Your Own Key) — Auto-Detects Any AI Agent**:
  - Paste any API key (plus optional Base URL) and click **Detect & Verify** to connect **OpenAI**, **Anthropic Claude**, **Google Gemini**, **Groq**, **OpenRouter**, **xAI Grok**, **Hugging Face**, **Perplexity**, **DeepSeek**, **Mistral**, **Together AI**, **Fireworks**, **Local Ollama**, **LM Studio**, or **vLLM** directly from your computer.
- **1-Click `Copilot Theme` Tab**:
  - Curated themes: **Copilot Midnight/Daylight** (auto-matched to Windows/Ubuntu OS Light/Dark mode), **Ubuntu Yaru (Dark/Light)**, **macOS Sonoma (Dark/Light)**, and **Microsoft Office 365 (Dark/Light)** — plus custom AI-generated themes.
  - **Microsoft Office Tabbed Ribbon Mode**: Selecting **Microsoft Office 365** automatically switches LibreOffice to Tabbed Ribbon (`notebookbar.ui`).
- **FastAPI REST API (`/api/v1`), MCP Server & Slash Skills**:
  - Mandatory JWT Auth + RBAC, Neon/PostgreSQL persistence, immutable SHA-256 document versioning, SSE streaming, Personas, Word-level diffs, and cited RAG.
  - Stdio JSON-RPC 2.0 MCP server ([mcp_server.py](mcp_server.py)) + slash skills (`/help`, `/summarize`, `/table`, `/translate`, `/theme`).

---

## Which AI Model Should You Choose? (Model Comparison)

Switch models anytime using the **`Model`** dropdown in the Sidebar (`ollama pull <model>`):

| Model | Best For | Speed (CPU / 8 GB RAM) | Recommendation |
| :--- | :--- | :--- | :--- |
| **`llama3.2:1b`** | Fast drafting, quick proposals, low-RAM laptops | ⚡ Fastest (~10–15 tok/s) | **Best Default for 8 GB RAM / CPU** |
| **`qwen2.5:3b`** | Structured JSON `DocumentPlan`, tables, Calc formulas, themes | 🚀 Fast | **Best Accuracy-to-Speed Balance** |
| **`qwen2.5:7b`** | Complex multi-section reports, JSON schemas, reasoning | 🐢 Moderate (16 GB+ RAM) | **Best Overall Quality (16 GB+ RAM)** |
| **`llama3.2:3b`** | Natural Writer prose, email/letter tone, rewrites | 🚀 Fast | Great all-rounder for Writer |
| **`gemma2:2b`** | Crisp summarization, bullet points, concise edits | ⚡ Very Fast | Ideal for quick summaries |
| **`mistral`** | Long-form writing, nuanced tone, European languages | 🐢 Moderate (16 GB+ RAM) | Strong prose & multilingual tasks |

> **TL;DR:** On an **8 GB RAM / CPU-only** machine, use **`llama3.2:1b`** for speed or **`qwen2.5:3b`** for the sharpest tables/themes. On **16 GB+ RAM or GPU**, **`qwen2.5:7b`** delivers the highest overall quality.

### Best AI Provider to Use (BYOK — Paste Any Key in `⚙` Settings)

| Provider | Best Model(s) | Free Tier | Best For | Why Pick It |
| :--- | :--- | :---: | :--- | :--- |
| **Groq** | `llama-3.3-70b-versatile` | ✅ Generous | Fastest Writer & chat replies | Ultra-low latency (~300+ tok/s), zero waiting |
| **Google Gemini** | `gemini-2.5-flash` / `gemini-2.5-pro` | ✅ Yes | Long documents, tables & Vision | Huge context window + strong structured JSON |
| **Anthropic Claude** | `claude-3-7-sonnet` / `claude-3-5-haiku` | Paid | Academic/legal prose & rewrites | Most natural, nuanced long-form editing |
| **OpenAI** | `gpt-4o-mini` / `gpt-4o` / `o3-mini` | Paid | All-around drafting & Calc formulas | Reliable instruction-following & JSON output |
| **OpenRouter** | Any (`openai/*`, `anthropic/*`, `:free`) | ✅ Free models | Trying 100+ models with 1 key | Single key unlocks free & frontier models |
| **DeepSeek** | `deepseek-chat` / `deepseek-reasoner` | Low cost | Complex reasoning & structured plans | High quality at fraction of frontier cost |
| **Local Ollama** | `llama3.2:1b` / `qwen2.5:3b` | ✅ 100% Free | Maximum offline privacy | Zero data leaves your computer |

---

## Live Links
- **2BigDev 3D Website & Docs Portal (Vercel):** [2bigdev-web.vercel.app](https://2bigdev-web.vercel.app)
- **LibreOffice Extensions Store:** [LibreOffice AI Copilot (Extension #99932)](https://extensions.libreoffice.org/en/extensions/show/99932)
- **GitHub Latest `.oxt` Release:** [github.com/ekutyebu/lo-ai-copilot/releases/latest](https://github.com/ekutyebu/lo-ai-copilot/releases/latest)
- **Live Cloud API & Interactive Swagger Docs:** [lo-ai-copilot-api.onrender.com/docs](https://lo-ai-copilot-api.onrender.com/docs) ([Health Check](https://lo-ai-copilot-api.onrender.com/health))
- **Cloud Ollama Engine (ZeroGPU):** [huggingface.co/spaces/2BigDev/lo-ai-copilot](https://huggingface.co/spaces/2BigDev/lo-ai-copilot)
- **Demo Account:** `editor@copilot.local` / `EditorPass123!` (or click **Create Account** in the extension)

---

## Quick Start

### 1. Install the LibreOffice Extension (`.oxt` — Zero Local Setup!)
1. Download `lo-ai-copilot.oxt` from [**Latest Release**](https://github.com/ekutyebu/lo-ai-copilot/releases/latest) or the [**LibreOffice Extensions Store**](https://extensions.libreoffice.org/en/extensions/show/99932).
2. In LibreOffice: **Tools → Extension Manager... → Add...** -> select `lo-ai-copilot.oxt`.
3. Restart LibreOffice completely and open the Sidebar (`Ctrl+F5`).
4. **Sign In** (`editor@copilot.local` / `EditorPass123!` or **Create Account**) — connects automatically to `https://lo-ai-copilot-api.onrender.com` + Neon PostgreSQL + Cloud Ollama (`2BigDev/lo-ai-copilot`) with **no local servers required**! *(Optional: run Ollama locally if you want 100% offline/air-gapped inference.)*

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
- [**User Guide (`docs/USER_GUIDE.md`)**](docs/USER_GUIDE.md) — Installing, chatting, `Actions ▾`, `Model` selection, `📎` Upload, `🎤` Voice, and 1-click theming.
- [**Release Notes (`RELEASE_NOTES.md`)**](RELEASE_NOTES.md) — What's new in `v3.11.0` and recent releases.
- [**Architecture (`docs/architecture.md`)**](docs/architecture.md) — System architecture, ERD, and sequence diagrams.
- [**OpenAPI Spec (`docs/openapi.json`)**](docs/openapi.json) — Exported OpenAPI 3.x schema.
- [**Store Publishing (`docs/STORE_PUBLISHING.md`)**](docs/STORE_PUBLISHING.md) — LibreOffice Extensions Store & auto-update feed guide.
- [**Changelog (`CHANGELOG.md`)**](CHANGELOG.md) | [**Contributing (`CONTRIBUTING.md`)**](CONTRIBUTING.md) | [**Security (`SECURITY.md`)**](SECURITY.md) | [**Sponsors (`SPONSORS.md`)**](SPONSORS.md)

---

## Sponsor & Support This Project

**LibreOffice AI Copilot** is free, MIT-licensed, and built in the open to give everyone a **private, zero-subscription alternative** to proprietary office copilots.

If this extension saves you time or helps your team:
- **Sponsor via GitHub / Open Collective / Polar / Ko-fi**: See [**SPONSORS.md**](SPONSORS.md) for sponsorship tiers, transparent fund allocation, and links (or click the **Sponsor** button at the top of this repo).
- **Corporate & Enterprise Backers**: Sponsor Calc/Impress feature milestones, custom themes, or hosted inference capacity.

---

## Contributing & Community
If this project helps you, **⭐ Star the repo** so more LibreOffice & local-AI users can discover it!  
Ways to contribute (see [CONTRIBUTING.md](CONTRIBUTING.md)):
- Add new OS/IDE theme presets or icon refinements.
- Improve Calc formula / Impress slide generation prompts.
- Add Linux/macOS offline voice backends (`vosk` / `whisper.cpp`).
- Report bugs or share feature ideas in **GitHub Issues**.
