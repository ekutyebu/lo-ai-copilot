# LibreOffice AI Copilot — User Guide (`v3.7.0`)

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
When you first send a prompt or open protected features, AI Copilot asks you to **Sign In** or **Create Account**:
1. Enter your **Email** and **Password** and click **Create Account** (or **Sign In**).
2. Your session stores only a **JWT token** in `~/.lo_ai_copilot_config.json` — plaintext passwords are never written to disk.

---

## 3. Using the `AI Copilot` Sidebar Tab
Open the right **Sidebar** (`Ctrl+F5` if hidden) and click the **AI Copilot** icon:

### Modes
- **`auto`**: Automatically detects whether you want to chat, generate a document proposal, or change LibreOffice's theme.
- **`edit_doc`**: Proposes a targeted edit to your open **Writer** paragraph, **Calc** cell/formula, or **Impress** slide.
- **`app_theme`**: Proposes a whole-LibreOffice icon & color scheme change.
- **`generate_doc`**: Builds a structured `DocumentPlan` (title, headings, paragraphs, bullet lists, tables).
- **`create_theme`**: Generates a custom `#RRGGBB` palette + LibreOffice theme.
- **`chat`**: General local AI Q&A and slash skills (`/help`, `/summarize`, `/table`, `/translate`, `/theme`).

### Workflow & Controls
1. Type a prompt (or click a quick chip: **`+ Proposal`**, **`Dark LO`**, **`Proofread`**) and click **`↑ Send`**.
2. A non-freezing **animated loader** (`✦ Thinking ⠋...` + progress bar) keeps LibreOffice responsive while Ollama generates.
3. Under your latest request bubble, use:
   - **`✎ Edit`** — loads your last prompt back into the input box so you can tweak and resend it.
   - **`↻ Retry`** — re-runs your last prompt immediately in 1 click.
4. When the AI proposes a document, edit, or theme, review it and click **`✓ Grant Permission & Apply`** (or **`Dismiss`**):
   - **Document Proposals** insert directly into your **current active Writer window** (or open a new document if none is open).
   - **Edits & Themes** apply immediately with full audit logging.

---

## 4. Using the `Copilot Theme` Tab (1-Click Whole-App Theming)
Click the **Copilot Theme** icon in the right Sidebar (or **AI Copilot -> Copilot Theme Gallery** in the top menu):

1. **Browse Default & User Themes**: Choose from built-in curated themes (*Obsidian Midnight*, *Nordic Slate*, *Academic Paper*, *Emerald Forest*, *Sunset Amber*) or your own saved custom themes.
2. **1-Click Sync**: Click **`✦ Apply to Copilot + LibreOffice (1 Click)`** to simultaneously update:
   - LibreOffice's **Appearance** (Light/Dark), **SymbolStyle** (icon pack), and **ColorSchemes** (`AppBackground`, `DocColor`, `FontColor`).
   - All open **Copilot Sidebar** panels (`AI Copilot` + `Copilot Theme`).
3. **Generate New Themes with AI**: Type any theme idea (e.g. `"Cyberpunk neon dark"`), click **`✨ Generate, Save & Select Theme`**, and it saves and applies automatically.
4. **Revert Anytime**: Click **`↺ Reset Default`** to restore LibreOffice's System/Default appearance.

---

## 5. Additional Features
- **Proofreading (`LanguageTool`)**: Select text in Writer and click **`Proofread`** (or **AI Copilot -> Proofread Selection**) for 100% local grammar checking.
- **Settings (`Settings`)**: Switch local models (`llama3.2:1b`, `llama3.2:3b`, `qwen2.5:3b/7b`, `mistral`, `gemma2:2b`), update API/Ollama/LanguageTool URLs, or switch accounts.
- **Auto-Updates**: LibreOffice checks `extension/update.xml` and notifies you whenever a new `.oxt` release is published on GitHub.
- **MCP Server (`mcp_server.py`)**: Expose `list_paragraphs`, `propose_rewrite`, `proofread_text`, and `compute_word_diff` over stdio JSON-RPC 2.0 to MCP-compatible clients.
