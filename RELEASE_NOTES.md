# Release Notes — LibreOffice AI Copilot `v3.7.0`

**Release Date:** 2026-12-23  
**Publisher:** 2BigDev  
**Package:** `dist/lo-ai-copilot.oxt`

---

## What's New in `v3.7.0`
- **First-Install & Post-Update Release Notes Dialog**: Automatically shows a welcome & quick-start release notes dialog once when you install for the first time or update to a new version (`last_seen_version` tracked in `~/.lo_ai_copilot_config.json`).
- **Complete App Documentation**: Added [docs/USER_GUIDE.md](docs/USER_GUIDE.md), [RELEASE_NOTES.md](RELEASE_NOTES.md), and an overhauled [README.md](README.md) with full Windows/Ubuntu setup, MCP Server, Slash Skills, and Theme Studio guides.

## Highlights from `v3.1.0` – `v3.6.5`
- **Copilot Theme Tab & 1-Click Whole-App Sync (`v3.6.0`–`v3.6.1`)**: Dedicated `Copilot Theme` Sidebar tab with built-in curated themes, user-generated themes, AI theme generator, `↺ Reset Default`, and simultaneous LibreOffice 26.8 (`ApplicationAppearance`, `SymbolStyle`, `ColorSchemes`) + Copilot UI restyling.
- **Same-Window Proposal Insertion (`v3.6.2`)**: Approving a document proposal inserts headings, paragraphs, bullet lists, and tables directly into your active Writer window.
- **Non-Freezing Animated Loaders (`v3.6.3`)**: Background-threaded `UnoControlProgressBar` + live Braille spinner & elapsed timer in both `AI Copilot` and `Copilot Theme`.
- **Under-Bubble `✎ Edit` & `↻ Retry` (`v3.6.4`–`v3.6.5`)**: Edit or re-run your last prompt directly underneath your user message bubble.
- **Next-Gen Backend (`v3.1.0`–`v3.5.0`)**: SSE token streaming, Custom Personas & Project Workspaces, Word-level inline diffs, `mcp_server.py` stdio MCP server, Slash skills (`/help`, `/summarize`, `/table`, `/translate`, `/theme`), local multimodal Vision extraction, and cited workspace research.
