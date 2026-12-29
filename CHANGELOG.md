# Changelog

All notable changes to **LibreOffice AI Copilot (by 2BigDev)** are documented in this file.

## [Unreleased]

## [3.12.3] - 2026-12-29
### Changed
- Pointed the extension **`?` Help** button and default `help_url` to the live Vercel 3D portal (`https://2bigdev-web.vercel.app`).
- Updated `README.md`, `docs/USER_GUIDE.md`, and `RELEASE_NOTES.md` with the **Best AI to Use (Local Ollama + BYOK)** comparison guide, Vercel badge, and refreshed SEO tags.

## [3.12.2] - 2026-12-28
### Fixed
- Made `sqlite3` optional with automatic pure-Python JSON portable storage fallback in `local_history.py` because LibreOffice's embedded `soffice.bin` Python on Windows omits `_sqlite3.pyd` / `sqlite3.dll`. Fixes blank `AI Copilot` and `Copilot Theme` panels.

## [3.12.1] - 2026-12-28
### Fixed
- Fixed blank Sidebar / Theme tab in LibreOffice caused by `pythonloader` passing a `file://` URI in `__file__` when resolving sibling modules (`byok_providers.py`, `local_history.py`).

## [3.12.0] - 2026-12-28
### Added
- **Portable History Folder & PC Migration**: Choose any folder on your computer to store your local SQLite + JSON chat history (`Export Backup JSON` / `Import from Folder...`) for instant backup and cross-PC migration.
- **Personal DB Linking (BYODB)**: Link your own `sqlite:///`, `postgresql://`, `mysql://`, `libsql://` (Turso), or `mongodb+srv://` database URL with a 1-click **Test & Init** schema setup.
- **Zero-Knowledge Privacy Split**: Mandatory account authentication stays secure on the auth server, while chat history, prompts, and API keys are never shared with or logged by 2BigDev (`no_server_history: true`).
- **Universal BYOK Auto-Detection**: Paste any API key (OpenAI, Anthropic Claude, Google Gemini, Groq, OpenRouter, xAI Grok, Hugging Face, Perplexity, DeepSeek, Mistral, Together, Fireworks, Ollama, or Custom OpenAI-compatible) to auto-detect the agent, verify the key, and populate live models.
- **Reorganized 4-Section Settings & `?` Help Button**: Self-explanatory Settings UI plus a `?` Help & Updates button linking to `https://2bigdev-web.vercel.app`.
- **Friendly `502`/`503` Cold-Start Auto-Retry**: Automatically retries once after 4s when the cloud backend is waking up instead of showing raw HTML.

## [3.11.3] - 2026-12-23
### Fixed
- Increased extension HTTP JSON read timeout from `60s` to `150s` in `_http_json` so slower cloud LLM requests (e.g., `llama3.2:3b` or Render cold-starts) do not fail with `ERROR: The read operation timed out`.
- Increased Windows Speech Recognition PowerShell timeout from `10s` to `20s` (with `CREATE_NO_WINDOW` and clean error handling) so local voice dictation (`🎤`) no longer times out during PowerShell/SAPI initialization.

## [3.11.2] - 2026-12-23
### Fixed
- Fixed `503 Service Unavailable` when clicking `Grant Permission & Apply` on a document proposal while connected to the cloud Render backend: active Writer windows now insert directly via `_insert_plan_into_active_writer` without requiring remote headless UNO.

## [3.11.1] - 2026-12-23
### Changed
- Pointed default extension `api_url` to live hosted backend (`https://lo-ai-copilot-api.onrender.com`) backed by Neon PostgreSQL so Store users can Sign In / Create Account out of the box.

## [3.11.0] - 2026-12-23
### Added
- **`Actions ▾` Dropdown (`cmbActions`)**: Restored `✎ Proofread Selection`, `✦ + Proposal`, `↻ Rewrite Selection`, and chat mode switching (`Mode: auto/edit_doc/generate_doc/create_theme/chat`) in a clean dropdown.
- **`Model` Dropdown (`cmbModel`)**: Quick-switch between `llama3.2:1b`, `llama3.2:3b`, `qwen2.5:3b`, `qwen2.5:7b`, `mistral`, and `gemma2:2b` directly from the Sidebar.

## [3.10.0] - 2026-12-23
### Added & Fixed
- **Upload (`📎`) & Voice Chat (`🎤`) in Sidebar**: Attach images (via `/api/v1/copilot/vision/extract`) or documents directly from the input bar, or dictate prompts locally using Windows Speech Recognition (`System.Speech`).
- **`+ New` Chat & `History ▾` Dropdown**: Antigravity-style `+ New` chat button and `History ▾` dropdown for recent chats, switching Project Workspaces, and creating new projects (`+ New Project...`).
- **Dark Theme Toolbar Icon Contrast Fix**: Automatically selects crisp light-toolbar-compatible icons when the host OS toolbar chrome is light (fixing **Ubuntu Yaru Dark** icon visibility).
- Updated `README.md`, `docs/USER_GUIDE.md`, and `RELEASE_NOTES.md`.

## [3.9.1] - 2026-12-23
### Fixed
- Fixed **Ubuntu Yaru Dark** toolbar icon visibility by switching `symbol_style` from `breeze_dark` to high-contrast `colibre_dark`.
- Enabled `LibreOfficeTheme = 1` and extended `ColorSchemes` chrome tokens (`WindowColor`, `MenuBarColor`, `MenuColor`, `ButtonColor`, etc.) for LibreOffice 26.8 dark/light toolbar theming.

## [3.9.0] - 2026-12-23
### Added & Changed
- **Curated OS & Office Themes Only**: Removed legacy presets and kept **Copilot Midnight/Daylight** (auto-matched to OS Light/Dark), **Ubuntu Yaru (Dark/Light)**, **macOS Sonoma (Dark/Light)**, and **Microsoft Office 365 (Dark/Light)**.
- **Microsoft Office Tabbed Ribbon Mode**: Applying **Microsoft Office 365** switches LibreOffice's toolbar layout (`ToolbarMode`) to `notebookbar.ui` (Tabbed Ribbon), while OS/Default themes use `Default` Standard + Sidebar.
- **Rounded Bubble & Input Painting**: Added UNO `XPaintListener` (`drawRoundedRect`) rounded cards behind chat bubbles and the bottom input bar for crisp rounded edges and high contrast.

## [3.8.2] - 2026-12-23
### Fixed
- Fixed `ValueError` 5-tuple unpack in `_layout_bubbles()` so `CopilotSidebarPanel` renders cleanly.

## [3.8.1] - 2026-12-23
### Changed
- Matched the screenshot UI 1:1: clean `✦ AI Copilot` + `⚙` header, `✦` avatar beside assistant bubbles, hidden-until-pending `🛡 Grant Permission & Apply` bar, and automatic upgrade from legacy `Obsidian Midnight` to `Copilot Midnight (Default Dark)`.

## [3.8.0] - 2026-12-23
### Added & Changed
- **Redesigned Copilot Sidebar UI**: Matches the sleek midnight/daylight screenshot layout with borderless chat bubbles (`#1E2430` assistant, `#1D63D8` user), clean single-line header (`✦ AI Copilot`, `History`, `⚙`), teal `🛡 Grant Permission & Apply` button (`#1E4D5C`), and clean `➤` send bar.
- **OS Light/Dark Auto-Detection (`_detect_system_dark_mode`)**: Automatically picks **Copilot Midnight (Default Dark)** or **Copilot Daylight (Default Light)** matching Windows/Ubuntu/LibreOffice system mode, plus built-in **Ubuntu Yaru Dark** & **Ubuntu Yaru Light** themes.
- **First-Install Theme Manager Onboarding (`_show_theme_onboarding_dialog`)**: Prompts on first install whether to use AI Copilot as your LibreOffice Theme Manager and apply the system-matched default theme.

## [3.7.0] - 2026-12-23
### Added
- **First-Install & Post-Update Release Notes Dialog**: Automatically displays `What's New` + quick-start guide once after first installation or any extension update (`last_seen_version` in `~/.lo_ai_copilot_config.json`), plus **AI Copilot -> Release Notes & User Guide** menu entry.
- **Full Documentation Suite**: Added [docs/USER_GUIDE.md](docs/USER_GUIDE.md), [RELEASE_NOTES.md](RELEASE_NOTES.md), and overhauled [README.md](README.md) with badges, screenshots, setup guides, and GitHub discoverability optimizations.

## [3.6.5] - 2026-12-23
### Changed
- Positioned **`✎ Edit`** and **`↻ Retry`** buttons directly underneath the latest user request bubble inside the chat stream, and restored the full **`✓ Grant Permission & Apply`** + **`Dismiss`** action bar.

## [3.6.4] - 2026-12-23
### Added
- Added **`✎ Edit`** (`on_edit`) and **`↻ Retry`** (`on_retry`) buttons in the AI Copilot Sidebar so users can edit or re-run their last prompt in 1 click.

## [3.6.3] - 2026-12-23
### Added
- Non-freezing background-threaded animated loaders (`UnoControlProgressBar` + live Braille spinner & elapsed timer) and button busy states in both `CopilotSidebarPanel` (`AI Copilot`) and `CopilotThemePanel` (`Copilot Theme`).

## [3.6.2] - 2026-12-23
### Fixed
- Approving a document proposal (`on_approve`) now inserts the title, headings, paragraphs, bullet lists, and tables directly into the **current active LibreOffice Writer window** instead of opening a new `_blank` window.

## [3.6.1] - 2026-12-23
### Changed
- Upgraded `_apply_libreoffice_app_theme` for LibreOffice 26.8 (`ApplicationAppearance`, `UseOnlyWhiteDocBackground`, `SymbolStyle` fallback, and custom `AppBackground`/`DocColor`/`FontColor` in `ColorSchemes`).
- Polished `CopilotPanel` and `CopilotThemePanel` with flat `Border = 2` square styling, auto-contrast button/bubble text (`_contrast_fg`), and a 1-click `↺ Reset Default` button (`_reset_libreoffice_default`).

## [3.6.0] - 2026-12-23
### Added
- **Copilot Theme Sidebar Tab (`CopilotThemeDeck` / `CopilotThemePanel`)**: Dedicated LibreOffice Sidebar tab & menu entry (`Copilot Theme Gallery`) listing all built-in default themes and user-generated themes, plus an in-tab AI theme generator.
- **1-Click Unified Copilot + LibreOffice Theming (`_apply_unified_theme`)**: Selecting and applying any theme updates both LibreOffice's whole-app icon/color scheme and every active Copilot Sidebar panel simultaneously, persisting `active_theme` across restarts.
- Expanded `/api/v1/copilot/themes/curated` with `Emerald Forest` and `Sunset Amber` default themes.
- All planned roadmap phases (A-E) completed.

## [3.5.0] - 2026-12-23
### Added
- **Phase E (Local Multimodal Vision & Cited Research)**:
  - Added `propose_plan_from_image` in `app/adapters/ollama_adapter.py` and `POST /api/v1/copilot/vision/extract` in `app/routers/copilot.py`.
  - Added `POST /api/v1/copilot/research` for multi-source cited workspace synthesis.
  - Added **📷 Vision** upload button in `frontend/index.html` and bumped `.oxt` to `v3.5.0`.
  - Added `test_vision_extract_and_cited_research` in `tests/test_api.py`.

## [3.4.0] - 2026-12-23
### Added
- **Phase D (MCP Server & Modular `/slash` Skills)**:
  - Added `mcp_server.py` (Model Context Protocol JSON-RPC 2.0 server exposing `list_paragraphs`, `propose_rewrite`, `proofread_text`, and `compute_word_diff`).
  - Added modular `/slash` skill dispatcher (`app/services/skills.py`: `/help`, `/summarize`, `/table`, `/translate`, `/theme`) wired into `/api/v1/copilot/chat`.
  - Added `test_slash_skills_and_mcp_server_tools` in `tests/test_api.py`.

## [3.3.0] - 2026-12-23
### Added
- **Phase C (Interactive Word-Level Diff & Canvas Preview)**:
  - Added `compute_word_diff` in `app/services/diff_utils.py` and `POST /api/v1/copilot/diff`.
  - Embedded word-level diff tokens into `edit_doc` proposals and rendered green/red inline word highlights in `frontend/index.html`.
  - Added `test_word_level_diff_service_and_endpoint` in `tests/test_api.py`.

## [3.2.0] - 2026-12-23
### Added
- **Phase B (Custom Personas / "Gems" & Project Workspaces)**:
  - Added `Persona` and `ProjectWorkspace` SQLAlchemy models + Alembic migration (`add_personas_and_workspaces`).
  - Added `GET/POST /api/v1/copilot/personas` (with built-in *Executive Writer*, *Academic Reviewer*, *Calc Formula Expert*) and `GET/POST /api/v1/copilot/workspaces`.
  - Wired `persona_id` and `workspace_id` context injection into `/copilot/chat` and `/copilot/chat/stream`, plus Persona selector in `frontend/index.html`.
  - Added `test_personas_and_workspaces_crud_and_chat_context` in `tests/test_api.py`.

## [3.1.0] - 2026-12-23
### Added
- **Phase A (Real-Time SSE Streaming & Live Step Checklists)**:
  - Added `stream_chat_events` in `app/adapters/ollama_adapter.py` and `POST /api/v1/copilot/chat/stream` in `app/routers/copilot.py`.
  - Added live step progress (`Step 1/3` → `3/3`) and real-time token rendering in `frontend/index.html` (`sendChatStream`).
  - Added `test_copilot_chat_stream_sse` in `tests/test_api.py`.

## [3.0.2] - 2026-12-23
### Added
- Antigravity-style **Theme Studio**: expanded `ThemeSpec` with full semantic palette tokens (`bg_primary`, `bg_surface`, `border_color`, `text_primary`, `text_muted`, `symbol_style`, `color_scheme`) and `GET /api/v1/copilot/themes/curated` (*Obsidian Midnight*, *Nordic Slate*, *Academic Paper*).
- Live 1-click theme preview in Web UI (`applyWebTheme`) and unified whole-LibreOffice + Sidebar theme application in `.oxt` `v3.0.2`.

## [3.0.1] - 2026-12-23
### Changed
- Fixed `.github/workflows/ci.yml`: moved `permissions: contents: write` to job level and switched to `python -m pytest -v --tb=short` so `app` package resolves cleanly on Linux runners.
- Open-source contributor setup (`LICENSE`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, `CHANGELOG.md`, GitHub issue/PR templates).
- Simplified LibreOffice extension Sign In / Create Account dialog by removing the `API URL` field (kept in Settings).
- Published Release `3.0.1` to `extensions.libreoffice.org` (Extension ID 99932).

## [3.0.0] - 2026-12-23
### Added
- Mandatory account authentication (`POST /api/v1/auth/register`, `GET /api/v1/auth/me`) with `plan_tier`, `monthly_quota`, and `requests_used` in PostgreSQL (`alembic/versions/dd45df2c3b8b_add_user_plan_and_quota.py`).
- Max security hardening: strong password validation, login/chat rate limiting (`HTTP 429`), security response headers, dangerous Calc formula blocking, and zero plaintext password storage on disk.
- Whole-LibreOffice app theme switching (`_apply_libreoffice_app_theme` via `ConfigurationProvider`: `SymbolStyle` + `CurrentColorScheme`).
- Multi-model selector (`llama3.2:1b`, `llama3.2:3b`, `qwen2.5:3b`, `qwen2.5:7b`, `mistral`, `gemma2:2b`) and Writer/Calc/Impress worker support.

## [2.7.2] - 2026-12-22
### Added
- Credited `2BigDev` as publisher, added project logo and LibreOffice Writer screenshot, and added standalone zero-DB Ollama/LanguageTool fallback in the `.oxt` extension.

## [2.7.0 - 2.7.1] - 2026-12-22
### Added
- Auto-update feed (`extension/update.xml` + `<update-information>`) and GitHub Release CI workflow.
- Security & Audit Log viewer (`GET /api/v1/copilot/audit`) and Calc/Impress Sidebar context registration.

## [2.0.0 - 2.6.0] - 2026-12-22
### Added
- Docked LibreOffice Sidebar (`Sidebar.xcu`, `Factories.xcu`) with distinct user/AI message bubbles.
- Antigravity-inspired obsidian Web UI (`frontend/index.html`), Theme Studio, Document Blueprint builder, and offline workspace RAG (`app/services/rag.py`).

## [1.0.0] - 2026-12-22
### Added
- Initial FastAPI backend (`/api/v1`), 9-table PostgreSQL schema, JWT/RBAC, UNO/Ollama/LanguageTool adapters, Pytest suite, and initial `.oxt` extension.
