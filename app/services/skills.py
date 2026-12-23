"""Modular /slash skill dispatcher for LibreOffice AI Copilot."""


SLASH_SKILLS = {
    "/help": ("chat", "List available slash skills: /summarize, /table, /proofread, /translate <lang>, /theme <vibe>."),
    "/summarize": ("chat", "Provide a concise bullet-point executive summary of the following request/text: "),
    "/table": ("generate_doc", "Create a structured LibreOffice Writer document containing a clean comparison table for: "),
    "/translate": ("chat", "Translate the following text accurately while preserving tone: "),
    "/theme": ("create_theme", "Design a LibreOffice ThemeSpec for: "),
}


def expand_slash_skill(message: str, current_mode: str) -> tuple[str, str, str | None]:
    """Return (resolved_mode, expanded_message, immediate_reply_or_none)."""
    stripped = (message or "").strip()
    if not stripped.startswith("/"):
        return current_mode, message, None

    parts = stripped.split(None, 1)
    cmd = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""

    if cmd == "/help":
        return "chat", stripped, SLASH_SKILLS["/help"][1]
    if cmd in SLASH_SKILLS:
        mode, prefix = SLASH_SKILLS[cmd]
        return mode, f"{prefix}{arg}".strip(), None
    return current_mode, message, None
