# LibreOffice AI Copilot — User Guide (`v3.12.3`)

Welcome to **LibreOffice AI Copilot** by **2BigDev** — a local-first AI assistant, whole-app Theme Studio, and document automation suite for **Writer**, **Calc**, and **Impress**.

---

## 1. Installation

### Option A: Install from `.oxt` (Windows, Ubuntu Linux, macOS)
1. Download `lo-ai-copilot.oxt` from [GitHub Releases](https://github.com/ekutyebu/lo-ai-copilot/releases/latest) or the LibreOffice Extensions Store.
2. Open **LibreOffice** -> **Tools** -> **Extension Manager...** -> **Add...** and select `lo-ai-copilot.oxt`.
3. Restart LibreOffice completely (close all open LibreOffice windows).
4. On your first launch after installing or updating, a **What's New & How to Use** dialog will appear automatically once.

### Option B: Start Local AI & Backend Services
- **Windows:** Run `.\scripts\start_services.ps1` (starts Ollama `:11434`, LanguageTool `:8081`, Headless UNO `:2002`, and FastAPI `:8000`).
- **Ubuntu Linux:** Start Ollama (`ollama serve`), LanguageTool (`:8081`), Headless UNO (`:2002`), and FastAPI (`uvicorn app.main:app --reload`).

---

## 2. Account Sign In & Registration
The extension connects automatically to the live cloud API (`https://lo-ai-copilot-api.onrender.com`) backed by Neon PostgreSQL and Cloud Ollama (`https://huggingface.co/spaces/2BigDev/lo-ai-copilot`):
1. Enter your **Email** and **Password** and click **Create Account** (or sign in with the demo account `editor@copilot.local` / `EditorPass123!`).
2. Your session stores only a **JWT token** in `~/.lo_ai_copilot_config.json` — plaintext passwords are never written to disk.
3. No local servers are required! *(If you prefer 100% offline inference, you can optionally run Ollama locally on `:11434`.)*

---

## 3. Using the `AI Copilot` Sidebar Tab
Open the right **Sidebar** (`Ctrl+F5` if hidden) and click the **AI Copilot** icon:

### Modes & Quick Actions (`Actions ▾` & `Model` Dropdowns)
Use the **`Actions ▾`** dropdown right below the header:
- **`✎ Proofread Selection`**: Runs 100% local LanguageTool grammar & spelling checks on your selected text.
- **`✦ + Proposal`**: Pre-fills a 1-page project proposal with a budget table.
- **`↻ Rewrite Selection`**: Rewrites your selected text with human-in-the-loop approval.
- **`Mode: auto / edit_doc / generate_doc / create_theme / chat`**: Switch how Copilot interprets your prompt.

Use the **`Model`** dropdown to switch local Ollama models anytime:
- **`llama3.2:1b`** *(Default)* — Fastest on 8 GB RAM / CPU laptops.
- **`qwen2.5:3b`** — Best speed-to-accuracy balance for JSON plans, tables, and themes.
- **`qwen2.5:7b`** — Best overall quality for complex documents (16 GB+ RAM).
- **`llama3.2:3b`** — Great everyday Writer prose & tone.
- **`gemma2:2b`** — Very fast summarization & concise edits.
- **`mistral`** — Strong long-form prose and multilingual support.

### Workflow & Controls
1. Use **`+ New`** to start a fresh chat, or **`History ▾`** to load recent chats, switch **Project Workspaces**, or create a **`+ New Project...`**.
2. Type a prompt, click **`📎`** to attach an image (Vision extraction) or document, or click **`🎤`** for local voice dictation, then press **`➤`**.
3. A non-freezing **animated loader** (`✦ Thinking ⠋...` + progress bar) keeps LibreOffice responsive while Ollama generates.
4. Under your latest request bubble, use **`✎ Edit`** (tweak & resend) or **`↻ Retry`** (re-run immediately).
5. When the AI proposes a document, edit, or theme, review it and click **`🛡 Grant Permission & Apply`** (or **`Dismiss`**):
   - **Document Proposals** insert directly into your **current active Writer window** (or open a new document if none is open).
   - **Edits & Themes** apply immediately with full audit logging.

---

## 4. Using the `Copilot Theme` Tab (1-Click Whole-App Theming)
Click the **Copilot Theme** icon in the right Sidebar (or **AI Copilot -> Copilot Theme Gallery** in the top menu):

1. **Browse Curated OS/Office & User Themes**: Choose from **Copilot Midnight/Daylight** (auto-matched to your OS Light/Dark mode), **Ubuntu Yaru (Dark/Light)**, **macOS Sonoma (Dark/Light)**, **Microsoft Office 365 (Dark/Light)**, or your own saved custom themes.
2. **1-Click Sync & Microsoft Office Ribbon Mode**: Click **`✦ Apply to Copilot + LibreOffice (1 Click)`** to simultaneously update LibreOffice's Appearance, Icons, ColorSchemes, and Copilot Sidebar — and when using **Microsoft Office 365**, LibreOffice automatically switches to **Tabbed Ribbon** mode (`notebookbar.ui`).
3. **Generate New Themes with AI**: Type any theme idea (e.g. `"Cyberpunk neon dark"`), click **`✨ Generate, Save & Select Theme`**, and it saves and applies automatically.
4. **Revert Anytime**: Click **`↺ Reset Default`** to restore LibreOffice's System/Default appearance.

---

## 5. Settings, Privacy, Portable History & BYOK (`⚙` & `?`)

Click **`⚙`** in the Sidebar header to open the organized 4-section Settings dialog, or click **`?`** anytime to open the online guide & live updates page (`https://2bigdev-web.vercel.app`):

1. **Account & Access (`Auth Only`)**:
   - Sign in or create an account (required for extension access).
   - Your account credentials stay on the auth server; **your chats, documents, and API keys are never shared with or monitored by 2BigDev**.
2. **AI Agent & API Keys (`BYOK`)**:
   - Choose **`Built-in Free Cloud Demo`** (zero setup) or **`Own API Key / Local Agent (BYOK)`**.
   - Paste **any** API key (and optional Base URL) and click **`Detect & Verify`**: automatically recognizes **OpenAI**, **Anthropic Claude**, **Google Gemini**, **Groq**, **OpenRouter**, **xAI Grok**, **Hugging Face**, **Perplexity**, **DeepSeek**, **Mistral**, **Together AI**, **Fireworks**, **Local Ollama**, or any custom OpenAI-compatible server, and populates live models in the Sidebar **`Model`** dropdown.
   - **Quick AI Picks**: Use **Groq (`llama-3.3-70b-versatile`)** for blazing-fast free replies, **Google Gemini (`gemini-2.5-flash`)** for long docs & JSON, **Claude (`claude-3-7-sonnet`)** for polished writing, **OpenAI (`gpt-4o-mini`)** for reliable all-around tasks, **OpenRouter** for 100+ models on one key, or **Local Ollama (`qwen2.5:3b` / `llama3.2:1b`)** for 100% offline privacy.
3. **History Backup Folder & Personal DB (`BYODB`)**:
   - **Local Portable Folder**: Click **`Browse...`** to pick any folder on your PC (e.g. `Documents/CopilotHistory` or a cloud-synced/USB folder). Use **`Export Backup JSON`** and **`Import from Folder...`** to copy your history to a new computer and restore all projects and chats in one click.
   - **Personal Database URL**: Paste your own `sqlite:///`, `postgresql://`, `mysql://`, `libsql://` (Turso), or `mongodb+srv://` connection string and click **`Test & Init`** to store history in your own database.
4. **Additional Features**:
   - **Proofreading (`LanguageTool`)**: Select text in Writer and click **`Actions ▾ -> ✎ Proofread Selection`** for local grammar checking.
   - **Auto-Updates**: LibreOffice checks `extension/update.xml` and notifies you whenever a new `.oxt` release is published on GitHub.
   - **MCP Server (`mcp_server.py`)**: Expose `list_paragraphs`, `propose_rewrite`, `proofread_text`, and `compute_word_diff` over stdio JSON-RPC 2.0 to MCP-compatible clients.
