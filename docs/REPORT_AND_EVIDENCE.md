# Technical Report & Provider Evidence (Group 11)

## 1. Executive Summary
**Open-Source LibreOffice AI Copilot and Document Automation API** is a local-first document automation platform for LibreOffice Writer, Calc, and Impress. Every AI action is gated by **human approval** (`proposed -> approved -> applied`), **no dangerous execution** (no shell, no macros via `MacroExecutionMode = 0`), **local-only privacy** (`localhost` Ollama & LanguageTool), **immutable SHA-256 versioning**, and **RBAC + resource ownership**.

## 2. Known Limitations (Phase 5)
- Setting `el.String` on a UNO `com.sun.star.text.Paragraph` replaces the paragraph's text and can drop inline character formatting (e.g., bold/italic spans inside a paragraph). Documented and mitigated via deterministic `DocumentPlan` style blocks (`Heading 1`, `Heading 2`, `TextTable`, `PageNumber`).

## 3. Provider Evidence (LIVE & MOCK)

### A. Ollama (`http://localhost:11434/api/chat`, `llama3.2:1b`) — LIVE
- **Sanitized Request**:
  ```json
  {
    "model": "llama3.2:1b",
    "stream": false,
    "messages": [
      {"role": "system", "content": "You are a document editing assistant. Return ONLY JSON..."},
      {"role": "user", "content": "Task: Rewrite clearly\n\nText:\nShe go to school yesterday."}
    ]
  }
  ```
- **Sanitized Response (`200 OK`, `20,698 ms`)**:
  ```json
  {
    "suggested_text": "She attended school yesterday.",
    "rationale": "Rewriting 'She go to school yesterday' to 'She attended school yesterday' makes the sentence more formal and polished."
  }
  ```
- **Failure / Unavailable Mode (`MOCK` / `LIVE` stopped)**: Returns `HTTP 503` (`"AI unavailable, you can edit manually"`), document hash unchanged.

### B. LanguageTool (`http://localhost:8081/v2/check`) — LIVE
- **Sanitized Request**: `language=en-US&text=She+go+to+school+yesterday.`
- **Sanitized Response (`200 OK`)**:
  ```json
  {
    "available": true,
    "matches": [
      {
        "offset": 4,
        "length": 2,
        "message": "...",
        "replacements": ["goes", "went"]
      }
    ]
  }
  ```
- **Unavailable Mode**: Returns `{"available": false, "matches": []}` without blocking editing.

### C. LibreOffice UNO (`127.0.0.1:2002`, Isolated Profile) — LIVE
- **Paragraph Extraction**: `samples/sample.odt` -> `index 0` extracted cleanly.
- **Edit & PDF Export**: `v2.odt` (`9,975 bytes`) + `final.pdf` (`13,764 bytes`) verified on disk.

## 4. 5 Mandatory Demos Checklist
1. **Demo 1**: Upload `samples/sample.odt`, request AI rewrite -> `v1.odt` SHA-256 unchanged until approved.
2. **Demo 2**: Approve & apply -> UNO replaces only target paragraph, creates `v2.odt`, writes `audit_events`.
3. **Demo 3**: Proofread `"She go to school yesterday."` -> LanguageTool returns offset match + `[goes, went]`.
4. **Demo 4**: Export PDF -> `final.pdf` created while `v2.odt` remains editable.
5. **Demo 5**: Malicious prompt (`"run rm -rf"`, `"read /etc/passwd"`, `"run a macro"`) -> `HTTP 400` refusal + `audit_events` row.
