# Deep Research: LibreOffice User Pain Points & Product Roadmap

*Research compiled for **LibreOffice AI Copilot & Theme Studio** (`v3.11.3`) — by **2BigDev**.*  
*Scope: Analysis of recurring user complaints across `r/libreoffice`, `r/linuxsucks`, The Document Foundation Bugzilla, and existing LibreOffice AI extensions (`LocalWriter`, `LibreThinker`), mapped to concrete improvements for this project.*

---

## Executive Summary

While LibreOffice is praised for being free, open-source, and privacy-respecting, millions of users migrating from Microsoft Office—or trying community AI extensions—hit the **same five structural pain points**. **LibreOffice AI Copilot** is uniquely positioned to solve all five because it combines a native UNO Sidebar, a FastAPI backend, and whole-app theming.

| Priority | User Pain Point | Current Gap in Ecosystem | Opportunity for `lo-ai-copilot` |
| :---: | :--- | :--- | :--- |
| **P0** | **Cloud/Local Latency, Cold Starts & Timeout UX** | Blocking requests time out or show raw HTML `502` errors | Wire `/api/v1/copilot/chat/stream` SSE streaming + auto wake-up retry + BYOK option |
| **P0** | **AI Extensions Are Writer-Only & Destroy Formatting** | `LocalWriter` & others ignore Calc/Impress and paste plain text | Dedicated **Calc** (formulas/data) & **Impress** (slides) modes + format-preserving inline diffs |
| **P1** | **Out-of-Box "Windows 98" UI & Dark Mode Frustrations** | Dark OS forces dark page canvas; poor HiDPI & invisible icons | Add **Dark UI + White Paper Page** toggle, HiDPI icon presets, and 1-click MS Office onboarding |
| **P1** | **MS Office (`.docx`/`.xlsx`/`.pptx`) Round-Trip Breakage** | Shifted margins, jumping images, missing Calibri/Arial fonts | Automated **MS Office Compatibility Scanner** (font remap, image anchoring, table split fixes) |
| **P2** | **Windows-Only Voice & Long-Document Truncation** | Linux/macOS lack voice; 1B/3B models truncate long docs | Add `vosk`/`whisper.cpp` voice backend for Ubuntu/macOS + smart cursor/heading context chunking |

---

## 1. UI, "Windows 98" Look & Dark Mode Frustrations

### What Users Complain About
- **Dated Default UI**: New users migrating from Microsoft Word/Excel complain on Reddit that LibreOffice's default toolbar looks like "Windows 98" and spend months not realizing **View → User Interface → Tabbed** (Ribbon) exists.
- **Dark Mode Canvas Trap (Bugzilla)**: Users want a **Dark UI chrome** (toolbars/sidebars) paired with a **Light/White document page** ("Dark UI / Light Page"), rather than forcing both UI and page dark or tying everything rigidly to the OS theme.
- **HiDPI & Multi-Monitor Scaling**: Icons and sidebar controls often look cramped or blurry on 4K/mixed-DPI Linux and Windows displays.
- **Hidden Preferences**: Users repeatedly request a search bar inside LibreOffice's massive Options dialog because theme, icon, and layout settings are buried.

### How `lo-ai-copilot` Can Solve It
1. **Canvas Mode Toggle in `Copilot Theme`**: Add a 1-click switch for `Dark UI + White Paper` vs. `Full Dark Canvas` alongside the existing OS/Office presets.
2. **HiDPI Icon & Toolbar Density Presets**: Let users pick `Compact / Standard / HiDPI Large` icon sizes directly from `Copilot Theme` via UNO `ConfigurationProvider`.
3. **1-Click "MS Office Migration" Preset**: Combine the **Microsoft Office 365** theme + **Tabbed Ribbon** (`notebookbar.ui`) + metric-compatible default fonts (`Carlito`/`Liberation Sans`) in a single onboarding button.

---

## 2. Existing AI Extensions Are Writer-Only & Clunky

### What Users Complain About
- **Writer-Only Silos**: Community plugins like `LocalWriter` only support Writer. **Calc** (spreadsheets) and **Impress** (presentations) have virtually no local AI support—making Microsoft Copilot in Excel feel miles ahead.
- **Plain-Text Replacement Destroys Styles**: Existing AI tools use modal pop-ups and dump unformatted text at the cursor, wiping out bold/italic/headings/lists.
- **Setup Friction**: Local-only plugins require users to install Ollama, pull models manually, configure ports, and debug `.oxt` errors.

### How `lo-ai-copilot` Can Solve It
1. **Context-Aware `Calc` Mode**:
   - Detect when the active frame is `com.sun.star.sheet.SpreadsheetDocument`.
   - Switch `Actions ▾` to Calc actions:
     - **Explain Formula**: Read the selected cell's formula (and adjacent headers) and explain what it does in plain English.
     - **Generate Formula**: Convert natural language (e.g., *"Sum column C where column A is Paid"*) into `=SUMIF(...)`, preview it, and insert safely (retaining existing `WEBSERVICE`/`DDE`/`SHELL` injection blocks).
     - **Generate Table / Tracker**: Populate structured budget/schedule headers and sample formulas directly into cells.
2. **Context-Aware `Impress` Mode**:
   - Detect `com.sun.star.presentation.PresentationDocument`.
   - Generate multi-slide outlines (Slide Title, 3–5 concise bullets, and Speaker Notes) directly into Impress slides.
3. **Format-Preserving Writer Edits**:
   - Preserve character/paragraph styles when applying `↻ Rewrite Selection` and `✎ Proofread Selection`, showing a clean **word-level diff** before `Grant Permission & Apply`.

---

## 3. Microsoft Office (`.docx` / `.xlsx` / `.pptx`) Compatibility Pain Points

### What Users Complain About
- **Layout & Pagination Drift**: Opening a `.docx` resume or report in Writer shifts margins, splits tables awkwardly across pages, or pushes content onto an extra page due to missing proprietary fonts (`Calibri`, `Cambria`, `Times New Roman`).
- **Jumping Images**: Images anchored *To Page* or *To Frame* jump unpredictably when edited or exported back to Word.
- **Calc Conditional Formatting & Excel Functions**: Users struggle with complex nested formulas and conditional formatting rules breaking or slowing down large sheets.

### How `lo-ai-copilot` Can Solve It
1. **"MS Office Compatibility Check" Action**:
   - A deterministic UNO inspector (no LLM required for the scan, AI optional for explanations) that checks the open document before `.docx`/`.xlsx`/`.pptx` export:
     - Detects non-installed proprietary fonts and offers 1-click substitution to metric-equivalent open fonts (`Calibri → Carlito`, `Cambria → Caladea`, `Arial → Liberation Sans`).
     - Flags floating images and offers 1-click re-anchoring (`As Character` / `To Paragraph`) to prevent page-jumping.
     - Flags Writer table rows that split awkwardly across page boundaries and enables `Repeat heading row`.

---

## 4. Latency, Cold Starts & Streaming UX

### What Users Complain About
- **Frozen UI / Timeouts**: Blocking API calls make the sidebar appear stuck on `"Thinking..."` until timeout, especially on free-tier cloud hosting or CPU-only local models.
- **Cryptic Server Errors**: Free cloud tiers (like Render) return an HTML `502` page while waking from sleep, confusing non-technical users.

### How `lo-ai-copilot` Can Solve It
1. **True SSE Token Streaming in the Sidebar**:
   - The FastAPI backend already exposes `POST /api/v1/copilot/chat/stream`. Updating the UNO sidebar to consume SSE chunks incrementally will make responses appear **5–10× faster** and prevent read-timeout failures.
2. **Friendly Cold-Start Retry**:
   - Catch HTTP `502`/`503` HTML responses during login/chat, show *"Waking up cloud server (retrying in 4s)..."*, and retry automatically instead of printing raw `<!DOCTYPE html>`.
3. **Optional BYOK (Bring Your Own Key) + Local Ollama Toggle**:
   - Keep the zero-setup cloud demo as default, while letting power users configure a local `Ollama` URL or an external OpenAI-compatible/Groq/Gemini key in Settings for instant large-document speed.

---

## 5. Cross-Platform Voice & Long-Document Context

### What Users Complain About
- **OS Feature Gaps**: Features built only with Windows APIs (`System.Speech`) leave **Ubuntu/Linux** and **macOS** users without voice dictation.
- **Context Truncation on Long Documents**: Sending an entire 30-page document to a small `1b`/`3b` model exceeds context limits or degrades quality.

### How `lo-ai-copilot` Can Solve It
1. **Cross-Platform Offline Voice (`🎤`)**:
   - Add `vosk` or `whisper.cpp` (or Python `SpeechRecognition` / `arecord` + `ffmpeg` fallback) on Linux and macOS.
2. **Smart Active-Section Context**:
   - Automatically extract the **document outline (Headings) + cursor paragraph ± 2 neighboring paragraphs** instead of raw full-document dumps, and use the backend's **Cited RAG** pipeline for multi-file Q&A.
