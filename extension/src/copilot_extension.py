"""LibreOffice AI Copilot UNO Extension v3.0.0 by 2BigDev.
- Mandatory account auth (JWT only on disk, no plaintext passwords) + subscription quota display
- Whole-LibreOffice app theme controller (SymbolStyle + ColorScheme via ConfigurationProvider)
- Multi-app worker (Writer, Calc, Impress) gated by human permission & formula/macro security
- Multi-model selector (llama3.2:1b/3b, qwen2.5:3b/7b, mistral, gemma2:2b)
"""
import base64
import json
import os
import pathlib
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

import uno
import unohelper

def _resolve_src_dir():
    candidates = []
    raw = globals().get("__file__", "")
    if raw:
        if raw.startswith("file://"):
            try:
                raw = uno.fileUrlToSystemPath(raw)
            except Exception:
                pass
        candidates.append(os.path.dirname(os.path.abspath(raw)))
    # Fallback: scan LibreOffice uno_packages cache for our installed src folder
    for env_var in ("APPDATA", "HOME"):
        base = os.environ.get(env_var, "")
        if base:
            for pat in ("LibreOffice/4/user/uno_packages/cache/uno_packages/*/lo-ai-copilot.oxt/src", ".config/libreoffice/4/user/uno_packages/cache/uno_packages/*/lo-ai-copilot.oxt/src"):
                for match in pathlib.Path(base).glob(pat):
                    candidates.append(str(match))
    for cand in candidates:
        if cand and os.path.isfile(os.path.join(cand, "byok_providers.py")):
            return cand
    return candidates[0] if candidates else ""


_SRC_DIR = _resolve_src_dir()
if _SRC_DIR and _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from byok_providers import call_byok_chat, detect_provider, verify_and_discover_models
from local_history import DEFAULT_HISTORY_DIR, PortableHistoryStore, detect_db_kind
from com.sun.star.awt import MessageBoxButtons as MSG_BUTTONS
from com.sun.star.awt import XActionListener, XItemListener, XPaintListener, XWindowListener
from com.sun.star.awt.MessageBoxType import INFOBOX, QUERYBOX, WARNINGBOX
from com.sun.star.beans import PropertyValue
from com.sun.star.frame import XDispatch, XDispatchProvider
from com.sun.star.lang import XInitialization, XServiceInfo
from com.sun.star.ui import LayoutSize, XSidebarPanel, XToolPanel, XUIElement, XUIElementFactory
from com.sun.star.ui.UIElementType import TOOLPANEL

IMPLEMENTATION_NAME = "org.group11.loaicopilot.CopilotHandler"
SERVICES = ("com.sun.star.frame.ProtocolHandler",)
SIDEBAR_FACTORY_NAME = "org.group11.loaicopilot.SidebarFactory"
THEME_SIDEBAR_FACTORY_NAME = "org.group11.loaicopilot.ThemeSidebarFactory"
SIDEBAR_FACTORY_SERVICES = ("com.sun.star.ui.UIElementFactory",)
CONFIG_FILE = pathlib.Path.home() / ".lo_ai_copilot_config.json"
EXTENSION_VERSION = "3.12.1"

RELEASE_NOTES_TEXT = (
    "LibreOffice AI Copilot v3.12.0 (by 2BigDev)\n"
    "==========================================\n\n"
    "WHAT'S NEW IN v3.12.0:\n"
    "• Portable History Folder & Backup: Choose any folder on your PC to save/export/restore all chats & projects.\n"
    "• Personal DB Linking (BYODB): Connect your own SQLite, PostgreSQL, MySQL, Turso/LibSQL, or MongoDB URL.\n"
    "• Zero-Knowledge Privacy: Account auth stays secure while your chats & keys are never shared with 2BigDev.\n"
    "• Universal BYOK Auto-Detect: Paste any OpenAI, Claude, Gemini, Groq, OpenRouter, Grok, DeepSeek, Mistral, HF, or Ollama key.\n"
    "• Organized Settings & Help (?) Button: Clear explanations + direct link to live guides & updates.\n\n"
    "HOW TO USE THIS EXTENSION:\n"
    "1. Open the Sidebar (Ctrl+F5) and click 'AI Copilot' or 'Copilot Theme'.\n"
    "2. Click '⚙' to set your AI Key/Model, History Folder, or Personal DB.\n"
    "3. Click '?' anytime for full guides and latest updates."
)

DEFAULT_THEMES = [
    {
        "name": "Copilot Midnight (Default Dark)",
        "description": "High-contrast deep-slate dark UI with vibrant blue bubbles and teal apply button",
        "bg_primary": "#0F131A",
        "bg_surface": "#1E2430",
        "border_color": "#2D3545",
        "text_primary": "#ECEEF2",
        "text_muted": "#8B95A7",
        "primary_color": "#1D63D8",
        "accent_color": "#1E4D5C",
        "symbol_style": "colibre_dark",
        "color_scheme": "LibreOffice Dark",
        "ui_mode": "standard",
        "source": "Default",
    },
    {
        "name": "Copilot Daylight (Default Light)",
        "description": "High-contrast daylight workspace matching the Copilot UI in light mode",
        "bg_primary": "#F5F7FA",
        "bg_surface": "#FFFFFF",
        "border_color": "#D8E0EB",
        "text_primary": "#111827",
        "text_muted": "#6B7280",
        "primary_color": "#1D63D8",
        "accent_color": "#0F766E",
        "symbol_style": "colibre",
        "color_scheme": "LibreOffice",
        "ui_mode": "standard",
        "source": "Default",
    },
    {
        "name": "Ubuntu Yaru Dark",
        "description": "Ubuntu OS Yaru dark theme with Ubuntu orange & aubergine accents",
        "bg_primary": "#2C2C2C",
        "bg_surface": "#383838",
        "border_color": "#4A4A4A",
        "text_primary": "#F7F7F7",
        "text_muted": "#AEA79F",
        "primary_color": "#E95420",
        "accent_color": "#77216F",
        "symbol_style": "colibre_dark",
        "color_scheme": "LibreOffice Dark",
        "ui_mode": "standard",
        "source": "Default",
    },
    {
        "name": "Ubuntu Yaru Light",
        "description": "Ubuntu OS Yaru light theme with warm surfaces and orange accents",
        "bg_primary": "#F7F7F7",
        "bg_surface": "#FFFFFF",
        "border_color": "#DFDCD8",
        "text_primary": "#2C2C2C",
        "text_muted": "#6E6B68",
        "primary_color": "#E95420",
        "accent_color": "#77216F",
        "symbol_style": "breeze",
        "color_scheme": "LibreOffice",
        "ui_mode": "standard",
        "source": "Default",
    },
    {
        "name": "macOS Sonoma Dark",
        "description": "macOS dark workspace with Apple blue accents and Sukapura dark icons",
        "bg_primary": "#1E1E1E",
        "bg_surface": "#2C2C2E",
        "border_color": "#3A3A3C",
        "text_primary": "#FFFFFF",
        "text_muted": "#98989D",
        "primary_color": "#0A84FF",
        "accent_color": "#30D158",
        "symbol_style": "sukapura_dark",
        "color_scheme": "LibreOffice Dark",
        "ui_mode": "standard",
        "source": "Default",
    },
    {
        "name": "macOS Sonoma Light",
        "description": "macOS light workspace with Apple blue accents and Sukapura icons",
        "bg_primary": "#F5F5F7",
        "bg_surface": "#FFFFFF",
        "border_color": "#D1D1D6",
        "text_primary": "#1D1D1F",
        "text_muted": "#6E6E73",
        "primary_color": "#007AFF",
        "accent_color": "#28CD41",
        "symbol_style": "sukapura",
        "color_scheme": "LibreOffice",
        "ui_mode": "standard",
        "source": "Default",
    },
    {
        "name": "Microsoft Office 365 Dark",
        "description": "Office 365 Dark theme + switches LibreOffice to Tabbed (Ribbon) UI",
        "bg_primary": "#1F1F1F",
        "bg_surface": "#2B2B2B",
        "border_color": "#3F3F3F",
        "text_primary": "#FFFFFF",
        "text_muted": "#A6A6A6",
        "primary_color": "#185ABD",
        "accent_color": "#107C10",
        "symbol_style": "colibre_dark",
        "color_scheme": "LibreOffice Dark",
        "ui_mode": "tabbed",
        "source": "Default",
    },
    {
        "name": "Microsoft Office 365 Light",
        "description": "Office 365 Light theme + switches LibreOffice to Tabbed (Ribbon) UI",
        "bg_primary": "#F3F2F1",
        "bg_surface": "#FFFFFF",
        "border_color": "#E1DFDD",
        "text_primary": "#252423",
        "text_muted": "#605E5C",
        "primary_color": "#185ABD",
        "accent_color": "#107C10",
        "symbol_style": "colibre",
        "color_scheme": "LibreOffice",
        "ui_mode": "tabbed",
        "source": "Default",
    },
]

_THEME_LISTENERS = []

SUPPORTED_MODELS = (
    "llama3.2:1b",
    "llama3.2:3b",
    "qwen2.5:3b",
    "qwen2.5:7b",
    "mistral",
    "gemma2:2b",
)

DANGEROUS_FORMULA_RE = re.compile(r"^\s*=\s*(WEBSERVICE|DDE|SHELL|CALL|REGISTER\.ID)\b", re.IGNORECASE)
DANGEROUS_PROMPT_RE = re.compile(r"(\brm\s+-rf\b|/etc/passwd|vnd\.sun\.star\.script:|\brun\s+(a\s+)?macro\b)", re.IGNORECASE)

DEFAULT_CONFIG = {
    "api_url": "https://lo-ai-copilot-api.onrender.com",
    "email": "",
    "jwt_token": "",
    "plan_tier": "free",
    "ai_mode": "cloud_demo",
    "byok_api_key": "",
    "byok_base_url": "",
    "byok_provider": "",
    "byok_models": [],
    "ollama_url": "http://localhost:11434",
    "ollama_model": "llama3.2:1b",
    "languagetool_url": "http://localhost:8081",
    "storage_mode": "local_folder",
    "history_dir": str(DEFAULT_HISTORY_DIR),
    "personal_db_url": "",
    "zero_knowledge_privacy": True,
    "help_url": "https://lo-ai-copilot.vercel.app",
    "active_theme": None,
    "custom_themes": [],
    "last_seen_version": "",
    "theme_onboarding_done": False,
    "theme_manager_enabled": True,
}


def _load_cfg():
    if CONFIG_FILE.exists():
        try:
            data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            merged = dict(DEFAULT_CONFIG)
            merged.update(data)
            merged.pop("password", None)  # never persist plaintext password
            return merged
        except Exception:
            pass
    return dict(DEFAULT_CONFIG)


def _save_cfg(cfg):
    clean = dict(cfg)
    clean.pop("password", None)
    CONFIG_FILE.write_text(json.dumps(clean, indent=2), encoding="utf-8")


def _msgbox(ctx, frame, title, message, box_type=INFOBOX, buttons=MSG_BUTTONS.BUTTONS_OK):
    toolkit = ctx.ServiceManager.createInstanceWithContext("com.sun.star.awt.Toolkit", ctx)
    win = frame.getContainerWindow() if frame else None
    box = toolkit.createMessageBox(win, box_type, buttons, title, message)
    return box.execute()


def _get_history_store(cfg=None):
    c = cfg or _load_cfg()
    return PortableHistoryStore(
        history_dir=c.get("history_dir") or str(DEFAULT_HISTORY_DIR),
        storage_mode=c.get("storage_mode") or "local_folder",
        db_url=c.get("personal_db_url") or "",
    )


def _active_model_list(cfg=None):
    c = cfg or _load_cfg()
    if c.get("ai_mode") == "byok" and c.get("byok_models"):
        return tuple(c["byok_models"])
    return SUPPORTED_MODELS


def _http_json(url, payload=None, method="POST", token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    for attempt in range(2):
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=150) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as he:
            if he.code in (502, 503, 504) and attempt == 0:
                time.sleep(4)
                continue
            raw_body = he.read().decode("utf-8", errors="ignore")
            if "<html" in raw_body.lower():
                raise RuntimeError(f"Server ({he.code}) is waking up or temporarily unavailable. Please retry in a few seconds.")
            raise RuntimeError(f"Server ({he.code}): {raw_body[:160]}")


def _http_form(url, params):
    data = urllib.parse.urlencode(params).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


class _ClickListener(unohelper.Base, XActionListener):
    def __init__(self, fn):
        self.fn = fn

    def actionPerformed(self, ev):
        self.fn()

    def disposing(self, ev):
        pass


class _ItemListener(unohelper.Base, XItemListener):
    def __init__(self, fn):
        self.fn = fn

    def itemStateChanged(self, ev):
        self.fn()

    def disposing(self, ev):
        pass


class _PaintListener(unohelper.Base, XPaintListener):
    def __init__(self, fn):
        self.fn = fn

    def windowPaint(self, ev):
        self.fn(ev)

    def disposing(self, ev):
        pass


class _ResizeListener(unohelper.Base, XWindowListener):
    def __init__(self, fn):
        self.fn = fn

    def windowResized(self, ev):
        self.fn(ev.Width, ev.Height)

    def windowMoved(self, ev):
        pass

    def windowShown(self, ev):
        pass

    def windowHidden(self, ev):
        pass

    def disposing(self, ev):
        pass


def _add_ctrl(dlg_model, ctrl_type, name, x, y, w, h, props):
    m = dlg_model.createInstance(f"com.sun.star.awt.UnoControl{ctrl_type}Model")
    m.Name = name
    m.PositionX = x
    m.PositionY = y
    m.Width = w
    m.Height = h
    for k, v in props.items():
        setattr(m, k, v)
    dlg_model.insertByName(name, m)
    return m


def _hex_to_int(hex_str, fallback=0x0B0C0E):
    try:
        s = str(hex_str or "").strip().lstrip("#")
        if len(s) == 6:
            return int(s, 16)
    except Exception:
        pass
    return fallback


def _is_dark_int(color_int):
    r, g, b = (color_int >> 16) & 0xFF, (color_int >> 8) & 0xFF, color_int & 0xFF
    return (0.299 * r + 0.587 * g + 0.114 * b) < 140


def _contrast_fg(bg_int):
    return 0xFFFFFF if _is_dark_int(bg_int) else 0x0B0C0E


def _detect_system_dark_mode(ctx=None):
    """Detect OS Light/Dark mode on Windows, Ubuntu/Linux, and LibreOffice."""
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
                val, _ = winreg.QueryValueEx(k, "AppsUseLightTheme")
                return int(val) == 0
        except Exception:
            pass
    elif sys.platform.startswith("linux"):
        for cmd in (
            ["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"],
            ["gsettings", "get", "org.gnome.desktop.interface", "gtk-theme"],
        ):
            try:
                out = subprocess.check_output(cmd, stderr=subprocess.DEVNULL, timeout=1).decode("utf-8", errors="ignore").lower()
                if "dark" in out:
                    return True
                if "light" in out:
                    return False
            except Exception:
                pass
    if ctx is not None:
        try:
            smgr = ctx.ServiceManager
            cfg_prov = smgr.createInstanceWithContext("com.sun.star.configuration.ConfigurationProvider", ctx)
            pv = PropertyValue()
            pv.Name = "nodepath"
            pv.Value = "/org.openoffice.Office.Common/Appearance"
            acc = cfg_prov.createInstanceWithArguments("com.sun.star.configuration.ConfigurationReadAccess", (pv,))
            app_val = int(acc.getByName("ApplicationAppearance"))
            if app_val == 2:
                return True
            if app_val == 1:
                return False
        except Exception:
            pass
    return True


def _get_default_theme(ctx=None):
    """Return Copilot Midnight (Dark) or Copilot Daylight (Light) matching the OS mode."""
    return dict(DEFAULT_THEMES[0] if _detect_system_dark_mode(ctx) else DEFAULT_THEMES[1])


def _apply_libreoffice_app_theme(ctx, spec):
    """Apply whole-LibreOffice icon theme, Appearance (Light/Dark), and ColorScheme."""
    smgr = ctx.ServiceManager
    cfg_prov = smgr.createInstanceWithContext("com.sun.star.configuration.ConfigurationProvider", ctx)
    symbol = spec.get("symbol_style")
    scheme = spec.get("color_scheme")
    bg_pri = _hex_to_int(spec.get("bg_primary"), 0x0B0C0E)
    bg_surf = _hex_to_int(spec.get("bg_surface"), 0x18191D)
    txt_pri = _hex_to_int(spec.get("text_primary"), 0xECEEF2)
    is_dark = ("dark" in str(scheme or "").lower()) or _is_dark_int(bg_pri)

    if symbol:
        sym_str = str(symbol)
        # Keep icons crisp & visible when OS toolbar chrome is still light
        if sym_str.endswith("_dark") and not _detect_system_dark_mode(ctx):
            sym_str = sym_str[:-5]
        pv = PropertyValue()
        pv.Name = "nodepath"
        pv.Value = "/org.openoffice.Office.Common/Misc"
        acc = cfg_prov.createInstanceWithArguments("com.sun.star.configuration.ConfigurationUpdateAccess", (pv,))
        try:
            acc.setPropertyValue("SymbolStyle", sym_str)
        except Exception:
            acc.setPropertyValue("SymbolStyle", "colibre_dark" if (is_dark and _detect_system_dark_mode(ctx)) else "colibre")
        acc.commitChanges()

    try:
        pv_app = PropertyValue()
        pv_app.Name = "nodepath"
        pv_app.Value = "/org.openoffice.Office.Common/Appearance"
        acc_app = cfg_prov.createInstanceWithArguments("com.sun.star.configuration.ConfigurationUpdateAccess", (pv_app,))
        acc_app.setPropertyValue("LibreOfficeTheme", 1)
        acc_app.setPropertyValue("ApplicationAppearance", 2 if is_dark else 1)
        acc_app.setPropertyValue("UseOnlyWhiteDocBackground", not is_dark and bg_surf == 0xFFFFFF)
        acc_app.commitChanges()
    except Exception:
        pass

    target_scheme = str(scheme or ("LibreOffice Dark" if is_dark else "LibreOffice"))
    try:
        pv2 = PropertyValue()
        pv2.Name = "nodepath"
        pv2.Value = "/org.openoffice.Office.UI/ColorScheme"
        acc2 = cfg_prov.createInstanceWithArguments("com.sun.star.configuration.ConfigurationUpdateAccess", (pv2,))
        acc2.setPropertyValue("CurrentColorScheme", target_scheme)
        schemes = acc2.getByName("ColorSchemes")
        if schemes.hasByName(target_scheme):
            sc = schemes.getByName(target_scheme)
            for node_name, col_val in (
                ("AppBackground", bg_pri),
                ("DocColor", bg_surf),
                ("FontColor", txt_pri),
                ("WindowColor", bg_pri),
                ("WindowTextColor", txt_pri),
                ("BaseColor", bg_surf),
                ("ButtonColor", bg_surf),
                ("ButtonTextColor", txt_pri),
                ("MenuBarColor", bg_pri),
                ("MenuBarTextColor", txt_pri),
                ("MenuColor", bg_surf),
                ("MenuTextColor", txt_pri),
            ):
                if sc.hasByName(node_name):
                    sc.getByName(node_name).setPropertyValue("Color", int(col_val))
        acc2.commitChanges()
    except Exception:
        pass

    # Switch LibreOffice tab/toolbar arrangement (e.g. Microsoft Office Tabbed Ribbon vs Standard)
    ui_mode = str(spec.get("ui_mode") or "standard").lower()
    mode_val = "notebookbar.ui" if ui_mode == "tabbed" else "Default"
    try:
        pv_tm = PropertyValue()
        pv_tm.Name = "nodepath"
        pv_tm.Value = "/org.openoffice.Office.UI.ToolbarMode/Applications"
        acc_tm = cfg_prov.createInstanceWithArguments("com.sun.star.configuration.ConfigurationUpdateAccess", (pv_tm,))
        for app_node in ("com.sun.star.text.TextDocument", "com.sun.star.sheet.SpreadsheetDocument", "com.sun.star.presentation.PresentationDocument"):
            if acc_tm.hasByName(app_node):
                acc_tm.getByName(app_node).setPropertyValue("Active", mode_val)
        acc_tm.commitChanges()
    except Exception:
        pass
    try:
        desktop = smgr.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
        frame = desktop.getCurrentFrame()
        if frame:
            disp = smgr.createInstanceWithContext("com.sun.star.frame.DispatchHelper", ctx)
            arg = PropertyValue()
            arg.Name = "Mode"
            arg.Value = mode_val
            disp.executeDispatch(frame, ".uno:ToolbarMode", "", 0, (arg,))
    except Exception:
        pass


def _reset_libreoffice_default(ctx):
    """Revert LibreOffice Appearance, SymbolStyle, and ColorScheme to System/Default."""
    smgr = ctx.ServiceManager
    cfg_prov = smgr.createInstanceWithContext("com.sun.star.configuration.ConfigurationProvider", ctx)
    for nodepath, props in (
        ("/org.openoffice.Office.Common/Misc", {"SymbolStyle": "colibre"}),
        ("/org.openoffice.Office.Common/Appearance", {"LibreOfficeTheme": 0, "ApplicationAppearance": 0, "UseOnlyWhiteDocBackground": True}),
        ("/org.openoffice.Office.UI/ColorScheme", {"CurrentColorScheme": "LibreOffice"}),
    ):
        try:
            pv = PropertyValue()
            pv.Name = "nodepath"
            pv.Value = nodepath
            acc = cfg_prov.createInstanceWithArguments("com.sun.star.configuration.ConfigurationUpdateAccess", (pv,))
            for k, v in props.items():
                acc.setPropertyValue(k, v)
            acc.commitChanges()
        except Exception:
            pass
    try:
        pv_tm = PropertyValue()
        pv_tm.Name = "nodepath"
        pv_tm.Value = "/org.openoffice.Office.UI.ToolbarMode/Applications"
        acc_tm = cfg_prov.createInstanceWithArguments("com.sun.star.configuration.ConfigurationUpdateAccess", (pv_tm,))
        for app_node in ("com.sun.star.text.TextDocument", "com.sun.star.sheet.SpreadsheetDocument", "com.sun.star.presentation.PresentationDocument"):
            if acc_tm.hasByName(app_node):
                acc_tm.getByName(app_node).setPropertyValue("Active", "Default")
        acc_tm.commitChanges()
    except Exception:
        pass
    cfg = _load_cfg()
    cfg["active_theme"] = None
    _save_cfg(cfg)
    for cb in list(_THEME_LISTENERS):
        try:
            cb(_get_default_theme(ctx))
        except Exception:
            pass


def _apply_unified_theme(ctx, spec):
    """Apply theme to LibreOffice as a whole AND every active Copilot UI panel in 1 click."""
    theme = dict(DEFAULT_THEMES[0])
    theme.update({k: v for k, v in (spec or {}).items() if v is not None})
    if not theme.get("symbol_style"):
        theme["symbol_style"] = "colibre_dark" if "dark" in str(theme.get("color_scheme", "")).lower() else "colibre"
    if not theme.get("color_scheme"):
        bg_val = _hex_to_int(theme.get("bg_primary"), 0x0B0C0E)
        r, g, b = (bg_val >> 16) & 0xFF, (bg_val >> 8) & 0xFF, bg_val & 0xFF
        is_dark = (0.299 * r + 0.587 * g + 0.114 * b) < 128
        theme["color_scheme"] = "LibreOffice Dark" if is_dark else "LibreOffice"

    _apply_libreoffice_app_theme(ctx, theme)
    cfg = _load_cfg()
    cfg["active_theme"] = theme
    _save_cfg(cfg)

    alive = []
    for cb in _THEME_LISTENERS:
        try:
            cb(theme)
            alive.append(cb)
        except Exception:
            pass
    _THEME_LISTENERS[:] = alive
    return theme


def _show_release_notes_dialog(ctx, frame, is_first_install=False):
    """Display release notes and quick-start guide dialog."""
    smgr = ctx.ServiceManager
    dlg_model = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialogModel", ctx)
    dlg_model.Width = 280
    dlg_model.Height = 205
    dlg_model.Title = (
        f"Welcome to AI Copilot v{EXTENSION_VERSION} (2BigDev)"
        if is_first_install
        else f"What's New — AI Copilot v{EXTENSION_VERSION}"
    )

    _add_ctrl(
        dlg_model,
        "Edit",
        "edNotes",
        8,
        8,
        264,
        166,
        {"MultiLine": True, "ReadOnly": True, "VScroll": True, "Border": 2, "Text": RELEASE_NOTES_TEXT},
    )
    _add_ctrl(dlg_model, "Button", "btnOk", 192, 180, 80, 18, {"Label": "Got it!", "DefaultButton": True})

    dlg = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialog", ctx)
    dlg.setModel(dlg_model)
    toolkit = smgr.createInstanceWithContext("com.sun.star.awt.Toolkit", ctx)
    dlg.createPeer(toolkit, frame.getContainerWindow() if frame else None)
    dlg.getControl("btnOk").addActionListener(_ClickListener(lambda: dlg.endExecute()))
    dlg.execute()
    dlg.dispose()


def _show_theme_onboarding_dialog(ctx, frame):
    """First-install prompt asking to use Copilot as Theme Manager & apply default theme."""
    is_dark = _detect_system_dark_mode(ctx)
    mode_lbl = "Dark Mode" if is_dark else "Light Mode"
    def_theme = _get_default_theme(ctx)
    smgr = ctx.ServiceManager
    dlg_model = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialogModel", ctx)
    dlg_model.Width = 264
    dlg_model.Height = 142
    dlg_model.Title = "AI Copilot — Theme Manager Setup"

    _add_ctrl(
        dlg_model,
        "FixedText",
        "lblAsk",
        10,
        10,
        244,
        54,
        {
            "MultiLine": True,
            "Label": (
                f"Detected System Theme: {mode_lbl}\n\n"
                "Would you like to use AI Copilot as your LibreOffice Theme Manager "
                f"and apply the default '{def_theme['name']}' theme now?"
            ),
        },
    )
    _add_ctrl(dlg_model, "Button", "btnYes", 10, 74, 244, 20, {"Label": f"✓ Yes, Enable & Apply {def_theme['name']}", "DefaultButton": True})
    _add_ctrl(dlg_model, "Button", "btnCopilotOnly", 10, 100, 148, 18, {"Label": "Copilot UI Only (Keep LO Theme)"})
    _add_ctrl(dlg_model, "Button", "btnSkip", 166, 100, 88, 18, {"Label": "Skip"})

    dlg = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialog", ctx)
    dlg.setModel(dlg_model)
    toolkit = smgr.createInstanceWithContext("com.sun.star.awt.Toolkit", ctx)
    dlg.createPeer(toolkit, frame.getContainerWindow() if frame else None)

    def _finish(enable_mgr, apply_now):
        c = _load_cfg()
        c["theme_onboarding_done"] = True
        c["theme_manager_enabled"] = enable_mgr
        _save_cfg(c)
        dlg.endExecute()
        if apply_now:
            _apply_unified_theme(ctx, def_theme)

    dlg.getControl("btnYes").addActionListener(_ClickListener(lambda: _finish(True, True)))
    dlg.getControl("btnCopilotOnly").addActionListener(_ClickListener(lambda: _finish(False, False)))
    dlg.getControl("btnSkip").addActionListener(_ClickListener(lambda: _finish(False, False)))
    dlg.execute()
    dlg.dispose()


def _maybe_show_release_notes(ctx, frame):
    """Show release notes ONLY on first-ever install or after an extension update."""
    cfg = _load_cfg()
    prev = str(cfg.get("last_seen_version") or "").strip()
    need_notes = prev != EXTENSION_VERSION
    need_theme_ask = not bool(cfg.get("theme_onboarding_done"))
    if not need_notes and not need_theme_ask:
        return
    if need_notes:
        cfg["last_seen_version"] = EXTENSION_VERSION
        _save_cfg(cfg)
        _show_release_notes_dialog(ctx, frame, is_first_install=(not prev))
    if need_theme_ask:
        _show_theme_onboarding_dialog(ctx, frame)


def _open_auth_dialog(ctx, frame):
    """Mandatory Sign In / Create Account dialog backed by PostgreSQL API."""
    cfg = _load_cfg()
    smgr = ctx.ServiceManager
    dlg_model = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialogModel", ctx)
    dlg_model.Width = 220
    dlg_model.Height = 125
    dlg_model.Title = "AI Copilot — Account Sign In / Register"

    _add_ctrl(dlg_model, "FixedText", "lblInfo", 8, 8, 204, 14, {"Label": "Sign in or create an account to use AI Copilot."})
    _add_ctrl(dlg_model, "FixedText", "lblEmail", 8, 28, 54, 12, {"Label": "Email:"})
    _add_ctrl(dlg_model, "Edit", "edEmail", 64, 26, 148, 14, {"Text": cfg["email"] or "editor@copilot.local"})
    _add_ctrl(dlg_model, "FixedText", "lblPass", 8, 50, 54, 12, {"Label": "Password:"})
    _add_ctrl(dlg_model, "Edit", "edPass", 64, 48, 148, 14, {"EchoChar": ord("*"), "Text": ""})
    _add_ctrl(dlg_model, "FixedText", "lblErr", 8, 68, 204, 18, {"Label": "", "TextColor": 0xDC2626})
    _add_ctrl(dlg_model, "Button", "btnReg", 8, 94, 96, 18, {"Label": "Create Account"})
    _add_ctrl(dlg_model, "Button", "btnLogin", 116, 94, 96, 18, {"Label": "Sign In", "DefaultButton": True})

    dlg = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialog", ctx)
    dlg.setModel(dlg_model)
    toolkit = smgr.createInstanceWithContext("com.sun.star.awt.Toolkit", ctx)
    dlg.createPeer(toolkit, frame.getContainerWindow() if frame else None)

    lbl_err = dlg.getControl("lblErr")

    def _submit(endpoint):
        api = cfg["api_url"].rstrip("/")
        email = dlg.getControl("edEmail").getText().strip()
        pw = dlg.getControl("edPass").getText()
        if not email or not pw:
            lbl_err.setText("Email and password are required.")
            return
        try:
            res = _http_json(f"{api}/api/v1/auth/{endpoint}", {"email": email, "password": pw}, method="POST")
            cfg["api_url"] = api
            cfg["email"] = email
            cfg["jwt_token"] = res["access_token"]
            cfg["plan_tier"] = res.get("plan_tier", "free")
            _save_cfg(cfg)
            dlg.endExecute()
        except urllib.error.HTTPError as he:
            body = he.read().decode("utf-8", errors="ignore")
            lbl_err.setText(f"Auth failed ({he.code}): {body[:65]}")
        except Exception as exc:
            lbl_err.setText(f"Error: {str(exc)[:65]}")

    dlg.getControl("btnLogin").addActionListener(_ClickListener(lambda: _submit("login")))
    dlg.getControl("btnReg").addActionListener(_ClickListener(lambda: _submit("register")))
    dlg.execute()
    dlg.dispose()
    return _load_cfg().get("jwt_token", "")


def _ensure_token(ctx, frame):
    cfg = _load_cfg()
    if cfg.get("jwt_token"):
        try:
            _http_json(f"{cfg['api_url'].rstrip('/')}/api/v1/auth/me", method="GET", token=cfg["jwt_token"])
            return cfg["jwt_token"]
        except Exception:
            cfg["jwt_token"] = ""
            _save_cfg(cfg)
    return _open_auth_dialog(ctx, frame)


class CopilotHandler(unohelper.Base, XServiceInfo, XInitialization, XDispatchProvider, XDispatch):
    def __init__(self, ctx):
        self.ctx = ctx
        self.frame = None

    def getImplementationName(self):
        return IMPLEMENTATION_NAME

    def supportsService(self, name):
        return name in SERVICES

    def getSupportedServiceNames(self):
        return SERVICES

    def initialize(self, args):
        if args:
            self.frame = args[0]

    def queryDispatch(self, url, target_frame_name, search_flags):
        if url.Protocol == "org.group11.loaicopilot:":
            return self
        return None

    def queryDispatches(self, requests):
        return tuple(self.queryDispatch(r.FeatureURL, r.FrameName, r.SearchFlags) for r in requests)

    def addStatusListener(self, control, url):
        pass

    def removeStatusListener(self, control, url):
        pass

    def dispatch(self, url, args):
        if not self.frame:
            return
        if url.Path == "chat":
            try:
                sb = self.frame.getController().getSidebar()
                sb.setVisible(True)
                sb.showDecks(True)
                decks = sb.getDecks()
                if decks.hasByName("CopilotDeck"):
                    decks.getByName("CopilotDeck").activate(True)
                    return
            except Exception as exc:
                _msgbox(self.ctx, self.frame, "AI Copilot Sidebar", f"Open View -> Sidebar (Ctrl+F5) and click AI Copilot.\n({exc})", WARNINGBOX)
                return
        if url.Path == "themes":
            try:
                sb = self.frame.getController().getSidebar()
                sb.setVisible(True)
                sb.showDecks(True)
                decks = sb.getDecks()
                if decks.hasByName("CopilotThemeDeck"):
                    decks.getByName("CopilotThemeDeck").activate(True)
                    return
            except Exception as exc:
                _msgbox(self.ctx, self.frame, "Copilot Theme", f"Open View -> Sidebar (Ctrl+F5) and click Copilot Theme.\n({exc})", WARNINGBOX)
                return
        if url.Path == "settings":
            self._open_settings_dialog()
            return
        if url.Path == "whatsnew":
            _show_release_notes_dialog(self.ctx, self.frame, is_first_install=False)
            return

        if not _ensure_token(self.ctx, self.frame):
            _msgbox(self.ctx, self.frame, "AI Copilot", "Sign in required to use AI Copilot.", WARNINGBOX)
            return

        controller = self.frame.getController()
        doc = controller.getModel() if controller else None
        if not doc or not doc.supportsService("com.sun.star.text.TextDocument"):
            _msgbox(self.ctx, self.frame, "AI Copilot", "Open a Writer document or use the Sidebar.", WARNINGBOX)
            return

        sel = controller.getSelection()
        if not sel or sel.getCount() == 0:
            _msgbox(self.ctx, self.frame, "AI Copilot", "Select text in the document first.", WARNINGBOX)
            return
        text_range = sel.getByIndex(0)
        selected_text = text_range.getString().strip()
        if not selected_text:
            _msgbox(self.ctx, self.frame, "AI Copilot", "Selection is empty.", WARNINGBOX)
            return

        if url.Path == "proofread":
            self._handle_proofread(selected_text)
        elif url.Path == "rewrite":
            self._handle_rewrite(text_range, selected_text)

    def _open_settings_dialog(self):
        cfg = _load_cfg()
        smgr = self.ctx.ServiceManager
        dlg_model = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialogModel", self.ctx)
        dlg_model.Width = 310
        dlg_model.Height = 320
        dlg_model.Title = "AI Copilot Settings, Privacy & BYOK (2BigDev)"

        # Section 1: Account & Help
        _add_ctrl(dlg_model, "FixedText", "sec1", 8, 6, 294, 11, {"Label": "1. ACCOUNT (Required for access — your chats & keys are never shared)"})
        _add_ctrl(dlg_model, "FixedText", "lblAcct", 8, 19, 178, 12, {"Label": f"Signed in: {cfg['email'] or 'Not signed in'} ({cfg.get('plan_tier', 'free')})"})
        _add_ctrl(dlg_model, "Button", "btnAuth", 188, 16, 68, 15, {"Label": "Switch / Sign In"})
        _add_ctrl(dlg_model, "Button", "btnHelpDlg", 260, 16, 42, 15, {"Label": "? Guide"})

        # Section 2: AI Agent & API Keys (BYOK)
        _add_ctrl(dlg_model, "FixedText", "sec2", 8, 36, 294, 11, {"Label": "2. AI AGENT & API KEYS (Auto-detects OpenAI, Claude, Gemini, Groq, Ollama, etc.)"})
        ai_modes = ("cloud_demo", "byok")
        ai_idx = ai_modes.index(cfg.get("ai_mode")) if cfg.get("ai_mode") in ai_modes else 0
        _add_ctrl(dlg_model, "FixedText", "lblAiMode", 8, 50, 66, 12, {"Label": "AI Source:"})
        _add_ctrl(dlg_model, "ListBox", "cmbAiMode", 76, 48, 226, 14, {"Dropdown": True, "StringItemList": ("Built-in Free Cloud Demo", "Own API Key / Local Agent (BYOK)"), "SelectedItems": (ai_idx,)})

        _add_ctrl(dlg_model, "FixedText", "lblKey", 8, 68, 66, 12, {"Label": "Any API Key:"})
        _add_ctrl(dlg_model, "Edit", "edKey", 76, 66, 146, 14, {"Text": cfg.get("byok_api_key", ""), "EchoChar": ord("*")})
        _add_ctrl(dlg_model, "Button", "btnDetectKey", 226, 66, 76, 14, {"Label": "Detect & Verify"})

        _add_ctrl(dlg_model, "FixedText", "lblBase", 8, 86, 66, 12, {"Label": "Base URL (opt):"})
        _add_ctrl(dlg_model, "Edit", "edBase", 76, 84, 226, 14, {"Text": cfg.get("byok_base_url", "")})

        models_tup = _active_model_list(cfg)
        sel_idx = models_tup.index(cfg["ollama_model"]) if cfg["ollama_model"] in models_tup else 0
        _add_ctrl(dlg_model, "FixedText", "lbl_mod", 8, 104, 66, 12, {"Label": "Active Model:"})
        _add_ctrl(dlg_model, "ListBox", "ed_mod", 76, 102, 226, 14, {"Dropdown": True, "StringItemList": models_tup, "SelectedItems": (sel_idx,)})
        _add_ctrl(dlg_model, "FixedText", "lblByokStatus", 8, 120, 294, 12, {"Label": f"Detected Agent: {cfg.get('byok_provider') or 'Built-in Cloud Demo'}"})

        # Section 3: History Backup Folder & Personal DB (BYODB)
        _add_ctrl(dlg_model, "FixedText", "sec3", 8, 138, 294, 11, {"Label": "3. HISTORY BACKUP & PERSONAL DB (100% private — easy PC migration)"})
        st_modes = ("local_folder", "personal_db")
        st_idx = st_modes.index(cfg.get("storage_mode")) if cfg.get("storage_mode") in st_modes else 0
        _add_ctrl(dlg_model, "FixedText", "lblStMode", 8, 152, 66, 12, {"Label": "Save History In:"})
        _add_ctrl(dlg_model, "ListBox", "cmbStMode", 76, 150, 226, 14, {"Dropdown": True, "StringItemList": ("Local Portable Folder (Copy folder to move PCs)", "Personal DB Link (SQLite/Postgres/MySQL/Turso/Mongo)"), "SelectedItems": (st_idx,)})

        _add_ctrl(dlg_model, "FixedText", "lblHDir", 8, 170, 66, 12, {"Label": "History Folder:"})
        _add_ctrl(dlg_model, "Edit", "edHDir", 76, 168, 166, 14, {"Text": cfg.get("history_dir", str(DEFAULT_HISTORY_DIR))})
        _add_ctrl(dlg_model, "Button", "btnBrowseDir", 246, 168, 56, 14, {"Label": "Browse..."})

        _add_ctrl(dlg_model, "FixedText", "lblDbUrl", 8, 188, 66, 12, {"Label": "Personal DB URL:"})
        _add_ctrl(dlg_model, "Edit", "edDbUrl", 76, 186, 166, 14, {"Text": cfg.get("personal_db_url", "")})
        _add_ctrl(dlg_model, "Button", "btnTestDb", 246, 186, 56, 14, {"Label": "Test & Init"})

        _add_ctrl(dlg_model, "Button", "btnExportHist", 76, 204, 108, 15, {"Label": "Export Backup JSON"})
        _add_ctrl(dlg_model, "Button", "btnImportHist", 190, 204, 112, 15, {"Label": "Import from Folder..."})
        _add_ctrl(dlg_model, "FixedText", "lblDbStatus", 8, 223, 294, 12, {"Label": "Zero-knowledge mode: your prompts & history are never sent to 2BigDev."})

        # Section 4: Endpoints & Help Website
        _add_ctrl(dlg_model, "FixedText", "sec4", 8, 240, 294, 11, {"Label": "4. SERVICE ENDPOINTS & DOCUMENTATION"})
        _add_ctrl(dlg_model, "FixedText", "lbl_api", 8, 254, 66, 12, {"Label": "Auth API URL:"})
        _add_ctrl(dlg_model, "Edit", "ed_api", 76, 252, 226, 14, {"Text": cfg["api_url"]})
        _add_ctrl(dlg_model, "FixedText", "lbl_lt", 8, 272, 66, 12, {"Label": "LanguageTool:"})
        _add_ctrl(dlg_model, "Edit", "ed_lt", 76, 270, 110, 14, {"Text": cfg["languagetool_url"]})
        _add_ctrl(dlg_model, "FixedText", "lblHelpUrl", 190, 272, 28, 12, {"Label": "Docs:"})
        _add_ctrl(dlg_model, "Edit", "edHelpUrl", 218, 270, 84, 14, {"Text": cfg.get("help_url", "https://lo-ai-copilot.vercel.app")})

        _add_ctrl(dlg_model, "Button", "btnSave", 222, 294, 80, 18, {"Label": "Save Settings", "DefaultButton": True})

        dlg = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialog", self.ctx)
        dlg.setModel(dlg_model)
        toolkit = smgr.createInstanceWithContext("com.sun.star.awt.Toolkit", self.ctx)
        dlg.createPeer(toolkit, self.frame.getContainerWindow() if self.frame else None)

        detected_state = {"provider": cfg.get("byok_provider", ""), "models": list(cfg.get("byok_models") or [])}

        def on_detect_key():
            key_val = dlg.getControl("edKey").getText().strip()
            base_val = dlg.getControl("edBase").getText().strip()
            dlg.getControl("lblByokStatus").setText("Probing provider & fetching models...")
            ok, info, models, msg = verify_and_discover_models(key_val, base_val)
            detected_state["provider"] = info["label"]
            detected_state["models"] = models
            dlg.getControl("lblByokStatus").setText(msg[:75])
            if models:
                dlg.getControl("ed_mod").getModel().StringItemList = tuple(models)
                dlg.getControl("ed_mod").selectItemPos(0, True)
            if ok:
                dlg.getControl("cmbAiMode").selectItemPos(1, True)

        def on_browse_dir():
            try:
                fp = smgr.createInstanceWithContext("com.sun.star.ui.dialogs.FolderPicker", self.ctx)
                fp.setDisplayDirectory(pathlib.Path(dlg.getControl("edHDir").getText().strip() or str(DEFAULT_HISTORY_DIR)).as_uri())
                if fp.execute() == 1:
                    sel_dir = uno.fileUrlToSystemPath(fp.getDirectory())
                    dlg.getControl("edHDir").setText(sel_dir)
                    dlg.getControl("lblDbStatus").setText(f"Folder set: {sel_dir}")
            except Exception as exc:
                dlg.getControl("lblDbStatus").setText(f"Folder picker: {exc}")

        def on_test_db():
            st_mode = st_modes[max(0, dlg.getControl("cmbStMode").getSelectedItemPos())]
            h_dir = dlg.getControl("edHDir").getText().strip() or str(DEFAULT_HISTORY_DIR)
            db_u = dlg.getControl("edDbUrl").getText().strip()
            st = PortableHistoryStore(history_dir=h_dir, storage_mode=st_mode, db_url=db_u)
            ok, msg = st.test_and_init()
            dlg.getControl("lblDbStatus").setText(msg[:80])

        def on_export_hist():
            st_mode = st_modes[max(0, dlg.getControl("cmbStMode").getSelectedItemPos())]
            h_dir = dlg.getControl("edHDir").getText().strip() or str(DEFAULT_HISTORY_DIR)
            db_u = dlg.getControl("edDbUrl").getText().strip()
            try:
                out_f = PortableHistoryStore(h_dir, st_mode, db_u).export_portable_backup()
                dlg.getControl("lblDbStatus").setText(f"Exported backup: {out_f}")
            except Exception as exc:
                dlg.getControl("lblDbStatus").setText(f"Export error: {exc}")

        def on_import_hist():
            try:
                fp = smgr.createInstanceWithContext("com.sun.star.ui.dialogs.FolderPicker", self.ctx)
                if fp.execute() == 1:
                    src_dir = uno.fileUrlToSystemPath(fp.getDirectory())
                    h_dir = dlg.getControl("edHDir").getText().strip() or str(DEFAULT_HISTORY_DIR)
                    ws_c, msg_c = PortableHistoryStore(h_dir).import_portable_backup(src_dir)
                    dlg.getControl("lblDbStatus").setText(f"Restored {ws_c} projects & {msg_c} messages!")
            except Exception as exc:
                dlg.getControl("lblDbStatus").setText(f"Restore error: {exc}")

        def on_save():
            cfg["api_url"] = dlg.getControl("ed_api").getText().strip() or DEFAULT_CONFIG["api_url"]
            cfg["languagetool_url"] = dlg.getControl("ed_lt").getText().strip()
            cfg["help_url"] = dlg.getControl("edHelpUrl").getText().strip() or DEFAULT_CONFIG["help_url"]
            cfg["ai_mode"] = ai_modes[max(0, dlg.getControl("cmbAiMode").getSelectedItemPos())]
            cfg["byok_api_key"] = dlg.getControl("edKey").getText().strip()
            cfg["byok_base_url"] = dlg.getControl("edBase").getText().strip()
            if cfg["byok_api_key"] or cfg["byok_base_url"]:
                info = detect_provider(cfg["byok_api_key"], cfg["byok_base_url"])
                cfg["byok_provider"] = detected_state["provider"] or info["label"]
                cfg["byok_models"] = detected_state["models"] or info["default_models"]
                if info["provider"] == "ollama" and cfg["byok_base_url"]:
                    cfg["ollama_url"] = cfg["byok_base_url"]
            else:
                cfg["byok_provider"] = ""
                cfg["byok_models"] = []
            cfg["ollama_model"] = dlg.getControl("ed_mod").getSelectedItem() or cfg["ollama_model"]
            cfg["storage_mode"] = st_modes[max(0, dlg.getControl("cmbStMode").getSelectedItemPos())]
            cfg["history_dir"] = dlg.getControl("edHDir").getText().strip() or str(DEFAULT_HISTORY_DIR)
            cfg["personal_db_url"] = dlg.getControl("edDbUrl").getText().strip()
            cfg["zero_knowledge_privacy"] = True
            _save_cfg(cfg)
            PortableHistoryStore(cfg["history_dir"], cfg["storage_mode"], cfg["personal_db_url"]).test_and_init()
            if cfg.get("jwt_token"):
                try:
                    _http_json(
                        f"{cfg['api_url'].rstrip('/')}/api/v1/copilot/settings",
                        {"ollama_model": cfg["ollama_model"], "languagetool_url": cfg["languagetool_url"]},
                        method="PUT",
                        token=cfg["jwt_token"],
                    )
                except Exception:
                    pass
            dlg.endExecute()

        def on_switch():
            dlg.endExecute()
            _open_auth_dialog(self.ctx, self.frame)

        dlg.getControl("btnSave").addActionListener(_ClickListener(on_save))
        dlg.getControl("btnAuth").addActionListener(_ClickListener(on_switch))
        dlg.getControl("btnHelpDlg").addActionListener(_ClickListener(lambda: webbrowser.open(dlg.getControl("edHelpUrl").getText().strip() or DEFAULT_CONFIG["help_url"])))
        dlg.getControl("btnDetectKey").addActionListener(_ClickListener(on_detect_key))
        dlg.getControl("btnBrowseDir").addActionListener(_ClickListener(on_browse_dir))
        dlg.getControl("btnTestDb").addActionListener(_ClickListener(on_test_db))
        dlg.getControl("btnExportHist").addActionListener(_ClickListener(on_export_hist))
        dlg.getControl("btnImportHist").addActionListener(_ClickListener(on_import_hist))
        dlg.execute()
        dlg.dispose()

    def _handle_proofread(self, selected_text):
        cfg = _load_cfg()
        try:
            res = _http_form(f"{cfg['languagetool_url'].rstrip('/')}/v2/check", {"text": selected_text, "language": "en-US"})
            matches = res.get("matches", [])
            if not matches:
                _msgbox(self.ctx, self.frame, "LanguageTool Proofread", "No grammar or spelling issues found.")
                return
            lines = [f"- {m['message']} (Try: {', '.join(r['value'] for r in m.get('replacements', [])[:3]) or 'none'})" for m in matches[:5]]
            _msgbox(self.ctx, self.frame, "LanguageTool Matches", "\n".join(lines))
        except Exception as exc:
            _msgbox(self.ctx, self.frame, "LanguageTool Unavailable", f"Local LanguageTool not reachable:\n{exc}", WARNINGBOX)

    def _handle_rewrite(self, text_range, selected_text):
        cfg = _load_cfg()
        try:
            payload = {
                "model": cfg["ollama_model"],
                "stream": False,
                "messages": [
                    {"role": "system", "content": "Rewrite the text clearly. Return ONLY the rewritten text."},
                    {"role": "user", "content": selected_text},
                ],
            }
            res = _http_json(f"{cfg['ollama_url'].rstrip('/')}/api/chat", payload)
            suggested = res["message"]["content"].strip()
        except Exception as exc:
            _msgbox(self.ctx, self.frame, "Ollama Unavailable", f"Local Ollama not reachable:\n{exc}", WARNINGBOX)
            return

        choice = _msgbox(
            self.ctx,
            self.frame,
            "Approve AI Suggestion?",
            f"Original:\n{selected_text}\n\nSuggested:\n{suggested}\n\nApply this change?",
            QUERYBOX,
            MSG_BUTTONS.BUTTONS_YES_NO,
        )
        if choice == 2:
            text_range.setString(suggested)


class CopilotSidebarPanel(unohelper.Base, XUIElement, XToolPanel, XSidebarPanel):
    """Embedded LibreOffice Sidebar panel with bubbles, whole-app themes, and mandatory DB auth."""

    def __init__(self, ctx, frame, parent_win, resource_url):
        self.ctx = ctx
        self.frame = frame
        self.ResourceURL = resource_url
        self.Frame = frame
        self.Type = TOOLPANEL
        self._last_plan = None
        self._last_theme = None
        self._last_edit_plan = None
        self._last_app_theme = None
        self._last_user_msg = ""
        self._last_user_mode = "auto"
        self._active_workspace_id = None
        self._hist_entries = []

        smgr = ctx.ServiceManager
        toolkit = smgr.createInstanceWithContext("com.sun.star.awt.Toolkit", ctx)

        cont = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlContainer", ctx)
        cont_model = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlContainerModel", ctx)
        cont_model.BackgroundColor = 0x0B0C0E
        cont.setModel(cont_model)
        cont.createPeer(toolkit, parent_win)
        ps = parent_win.getPosSize()
        w = max(280, ps.Width or 320)
        h = max(480, ps.Height or 560)
        cont.setPosSize(0, 0, w, h, 15)
        cont.setVisible(True)
        self.window = cont

        def make_ctrl(kind, name, x, y, cw, ch, props):
            c = smgr.createInstanceWithContext(f"com.sun.star.awt.UnoControl{kind}", ctx)
            m = smgr.createInstanceWithContext(f"com.sun.star.awt.UnoControl{kind}Model", ctx)
            for k, v in props.items():
                setattr(m, k, v)
            c.setModel(m)
            cont.addControl(name, c)
            c.setPosSize(x, y, cw, ch, 15)
            return c

        cfg = _load_cfg()
        lbl_status = make_ctrl("FixedText", "lblStatus", 10, 10, max(56, w - 216), 18, {"Label": "✦ AI Copilot", "TextColor": 0xECEEF2})
        btn_new = make_ctrl("Button", "btnNew", w - 202, 6, 44, 22, {"Label": "+ New", "BackgroundColor": 0x1E2430, "TextColor": 0xECEEF2})
        cmb_hist = make_ctrl("ListBox", "cmbHist", w - 154, 6, 82, 22, {"Dropdown": True, "StringItemList": ("History ▾", "+ New Project...", "↻ Recent Chats"), "SelectedItems": (0,), "BackgroundColor": 0x1E2430, "TextColor": 0xECEEF2})
        btn_help = make_ctrl("Button", "btnHelp", w - 68, 6, 26, 22, {"Label": "?", "BackgroundColor": 0x1E2430, "TextColor": 0xECEEF2})
        btn_cfg = make_ctrl("Button", "btnCfg", w - 38, 6, 30, 22, {"Label": "⚙", "BackgroundColor": 0x1E2430, "TextColor": 0xECEEF2})

        # Clean sub-header row: Actions dropdown + Model dropdown
        cmb_mode = make_ctrl("ListBox", "cmbMode", 8, 34, 96, 22, {"Dropdown": True, "StringItemList": ("auto", "edit_doc", "app_theme", "generate_doc", "create_theme", "chat"), "SelectedItems": (0,), "BackgroundColor": 0x1E2430, "TextColor": 0xECEEF2})
        cmb_mode.setVisible(False)
        half_top = max(110, (w - 22) // 2)
        cmb_actions = make_ctrl(
            "ListBox",
            "cmbActions",
            8,
            34,
            half_top,
            22,
            {
                "Dropdown": True,
                "StringItemList": (
                    "Actions ▾",
                    "✎ Proofread Selection",
                    "✦ + Proposal",
                    "↻ Rewrite Selection",
                    "Mode: auto",
                    "Mode: edit_doc",
                    "Mode: generate_doc",
                    "Mode: create_theme",
                    "Mode: chat",
                ),
                "SelectedItems": (0,),
                "BackgroundColor": 0x1E2430,
                "TextColor": 0xECEEF2,
            },
        )
        avail_models = _active_model_list(cfg)
        mod_idx = avail_models.index(cfg["ollama_model"]) if cfg["ollama_model"] in avail_models else 0
        cmb_model = make_ctrl(
            "ListBox",
            "cmbModel",
            14 + half_top,
            34,
            half_top,
            22,
            {"Dropdown": True, "StringItemList": avail_models, "SelectedItems": (mod_idx,), "BackgroundColor": 0x1E2430, "TextColor": 0xECEEF2},
        )
        btn_doc = make_ctrl("Button", "btnChipDoc", 110, 34, 80, 22, {"Label": "+ Proposal", "BackgroundColor": 0x1E2430, "TextColor": 0x8B95A7})
        btn_doc.setVisible(False)
        btn_proof = make_ctrl("Button", "btnChipProof", 196, 34, 80, 22, {"Label": "Proofread", "BackgroundColor": 0x1E2430, "TextColor": 0x8B95A7})
        btn_proof.setVisible(False)

        self._bubbles = []
        self._bubble_idx = 0
        self._rounded_cards = []
        self._active_theme = _get_default_theme(ctx)
        saved_theme = cfg.get("active_theme")
        if isinstance(saved_theme, dict) and saved_theme.get("name") not in ("Obsidian Midnight", "Nordic Slate", "Emerald Forest", "Sunset Amber", "Academic Paper"):
            self._active_theme.update(saved_theme)

        def _on_paint(ev):
            try:
                g = ev.Graphics
                for rx, ry, rw, rh, fill_c, line_c in list(self._rounded_cards):
                    g.setFillColor(fill_c)
                    g.setLineColor(line_c if line_c is not None else fill_c)
                    g.drawRoundedRect(rx, ry, rw, rh, 12, 12)
            except Exception:
                pass

        try:
            cont.getPeer().addPaintListener(_PaintListener(_on_paint))
        except Exception:
            pass

        btn_edit = make_ctrl("Button", "btnEdit", 8, 92, 52, 20, {"Label": "✎ Edit", "Enabled": False, "BackgroundColor": 0x1E1F24, "TextColor": 0xECEEF2})
        btn_retry = make_ctrl("Button", "btnRetry", 64, 92, 56, 20, {"Label": "↻ Retry", "Enabled": False, "BackgroundColor": 0x1E1F24, "TextColor": 0xECEEF2})
        btn_edit.setVisible(False)
        btn_retry.setVisible(False)

        def _layout_bubbles():
            cur_ps = cont.getPosSize()
            cw = max(240, cur_ps.Width or w)
            ch = max(380, cur_ps.Height or h)
            has_pending = bool(self._last_plan or self._last_theme or self._last_edit_plan or self._last_app_theme)
            top_y = 64
            bot_y = ch - (122 if has_pending else 86)
            avail_h = max(120, bot_y - top_y)
            visible, used_h = [], 0
            seen_user = False
            for item in reversed(self._bubbles):
                _, is_u, _, bh, _ = item
                extra = 20 if (is_u and not seen_user) else 0
                if used_h + bh + 10 + extra <= avail_h or not visible:
                    visible.append(item)
                    used_h += bh + 10 + extra
                    if is_u:
                        seen_user = True
                else:
                    item[0].setVisible(False)
                    if item[4]:
                        item[4].setVisible(False)
            visible.reverse()
            last_user_idx = max((i for i, it in enumerate(visible) if it[1]), default=-1)
            t = self._active_theme
            pri_c = _hex_to_int(t.get("primary_color"), 0x1D63D8)
            surf_c = _hex_to_int(t.get("bg_surface"), 0x1E2430)
            bdr_c = _hex_to_int(t.get("border_color"), 0x2D3545)
            cards = [(8, ch - 76, cw - 16, 60, surf_c, bdr_c)]
            y = top_y
            for i, (b_ctrl, is_user, _, bh, av_ctrl) in enumerate(visible):
                bw = int((cw - 24) * 0.78) if is_user else max(150, cw - 52)
                bx = (cw - 16 - bw) if is_user else 36
                b_ctrl.setPosSize(bx, y, bw, bh, 15)
                b_ctrl.setVisible(True)
                cards.append((bx - 6, y - 3, bw + 12, bh + 6, pri_c if is_user else surf_c, None))
                if av_ctrl:
                    av_ctrl.setPosSize(8, y + 4, 20, 18, 15)
                    av_ctrl.setVisible(True)
                if i == last_user_idx:
                    btn_edit.setPosSize(bx + bw - 112, y + bh + 6, 52, 20, 15)
                    btn_retry.setPosSize(bx + bw - 56, y + bh + 6, 56, 20, 15)
                    btn_edit.setVisible(True)
                    btn_retry.setVisible(True)
                    y += bh + 30
                else:
                    y += bh + 12
            if last_user_idx == -1:
                btn_edit.setVisible(False)
                btn_retry.setVisible(False)
            self._rounded_cards = cards
            try:
                cont.getPeer().invalidate(0)
            except Exception:
                pass

        def _add_bubble(role, text):
            cur_ps = cont.getPosSize()
            cw = max(240, cur_ps.Width or w)
            is_user = role == "user"
            bw = int((cw - 18) * 0.78) if is_user else max(160, cw - 44)
            chars_per_line = max(20, int(bw / 7))
            lines_cnt = sum(max(1, (len(ln) + chars_per_line - 1) // chars_per_line) for ln in (text.splitlines() or [""]))
            bh = max(34, min(170, lines_cnt * 16 + 14))
            b_ctrl = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlEdit", ctx)
            b_model = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlEditModel", ctx)
            b_model.MultiLine = True
            b_model.ReadOnly = True
            b_model.Border = 0
            t = self._active_theme
            pri_c = _hex_to_int(t.get("primary_color"), 0x1D63D8)
            b_model.BackgroundColor = pri_c if is_user else _hex_to_int(t.get("bg_surface"), 0x1E2430)
            b_model.TextColor = _contrast_fg(pri_c) if is_user else _hex_to_int(t.get("text_primary"), 0xECEEF2)
            b_model.Text = text
            b_ctrl.setModel(b_model)
            self._bubble_idx += 1
            cont.addControl(f"bubble_{self._bubble_idx}", b_ctrl)
            av_ctrl = None
            if not is_user:
                av_ctrl = make_ctrl("FixedText", f"av_{self._bubble_idx}", 8, 40, 20, 18, {"Label": "✦", "TextColor": pri_c})
            self._bubbles.append((b_ctrl, is_user, text, bh, av_ctrl))
            _layout_bubbles()
            return len(self._bubbles) - 1

        def _update_bubble(idx, new_text):
            if idx < 0 or idx >= len(self._bubbles):
                return
            b_ctrl, is_user, _, _, av_ctrl = self._bubbles[idx]
            cur_ps = cont.getPosSize()
            cw = max(240, cur_ps.Width or w)
            bw = int((cw - 18) * 0.78) if is_user else max(160, cw - 44)
            chars_per_line = max(20, int(bw / 7))
            lines_cnt = sum(max(1, (len(ln) + chars_per_line - 1) // chars_per_line) for ln in (new_text.splitlines() or [""]))
            bh = max(34, min(170, lines_cnt * 16 + 14))
            b_ctrl.getModel().Text = new_text
            self._bubbles[idx] = (b_ctrl, is_user, new_text, bh, av_ctrl)
            _layout_bubbles()

        _add_bubble("assistant", "Ask me to draft, review, or edit your document — or switch themes in Copilot Theme.")

        prg_load = make_ctrl("ProgressBar", "prgLoad", 10, h - 84, w - 20, 4, {"ProgressValueMin": 0, "ProgressValueMax": 100, "ProgressValue": 0})
        prg_load.setVisible(False)
        btn_approve = make_ctrl("Button", "btnApprove", 10, h - 114, 184, 26, {"Label": "🛡 Grant Permission & Apply", "Enabled": False, "BackgroundColor": 0x1E4D5C, "TextColor": 0xFFFFFF})
        btn_reject = make_ctrl("Button", "btnReject", 200, h - 114, 72, 26, {"Label": "Dismiss", "Enabled": False, "BackgroundColor": 0x1E2430, "TextColor": 0xECEEF2})
        btn_approve.setVisible(False)
        btn_reject.setVisible(False)
        txt_in = make_ctrl("Edit", "txtInput", 14, h - 70, max(100, w - 126), 48, {"MultiLine": True, "Border": 0, "BackgroundColor": 0x1E2430, "TextColor": 0xECEEF2, "Text": ""})
        btn_upload = make_ctrl("Button", "btnUpload", w - 108, h - 66, 28, 40, {"Label": "📎", "BackgroundColor": 0x1E2430, "TextColor": 0x8B95A7})
        btn_voice = make_ctrl("Button", "btnVoice", w - 78, h - 66, 28, 40, {"Label": "🎤", "BackgroundColor": 0x1E2430, "TextColor": 0x8B95A7})
        btn_send = make_ctrl("Button", "btnSend", w - 46, h - 66, 34, 40, {"Label": "➤", "DefaultButton": True, "BackgroundColor": 0x1D63D8, "TextColor": 0xFFFFFF})

        def on_resize(nw, nh):
            nw, nh = max(260, nw), max(380, nh)
            cont.setPosSize(0, 0, nw, nh, 15)
            lbl_status.setPosSize(10, 10, max(60, nw - 188), 18, 15)
            btn_new.setPosSize(nw - 174, 6, 46, 22, 15)
            cmb_hist.setPosSize(nw - 124, 6, 82, 22, 15)
            btn_cfg.setPosSize(nw - 38, 6, 30, 22, 15)
            ht = max(110, (nw - 22) // 2)
            cmb_actions.setPosSize(8, 34, ht, 22, 15)
            cmb_model.setPosSize(14 + ht, 34, ht, 22, 15)
            prg_load.setPosSize(10, nh - 84, nw - 20, 4, 15)
            w_app = max(140, nw - 100)
            btn_approve.setPosSize(10, nh - 114, w_app, 26, 15)
            btn_reject.setPosSize(16 + w_app, nh - 114, 74, 26, 15)
            txt_in.setPosSize(14, nh - 70, max(100, nw - 126), 48, 15)
            btn_upload.setPosSize(nw - 108, nh - 66, 28, 40, 15)
            btn_voice.setPosSize(nw - 78, nh - 66, 28, 40, 15)
            btn_send.setPosSize(nw - 46, nh - 66, 34, 40, 15)
            _layout_bubbles()

        parent_win.addWindowListener(_ResizeListener(on_resize))

        def _apply_panel_theme(t):
            self._active_theme = dict(t)
            bg_pri = _hex_to_int(t.get("bg_primary"), 0x0B0C0E)
            bg_surf = _hex_to_int(t.get("bg_surface"), 0x18191D)
            border_c = _hex_to_int(t.get("border_color"), 0x27282E)
            txt_pri = _hex_to_int(t.get("text_primary"), 0xECEEF2)
            pri_c = _hex_to_int(t.get("primary_color"), 0x3B82F6)
            acc_c = _hex_to_int(t.get("accent_color"), 0x22C55E)

            cont_model.BackgroundColor = bg_pri
            lbl_status.getModel().TextColor = txt_pri
            cmb_mode.getModel().BackgroundColor = bg_surf
            cmb_mode.getModel().TextColor = txt_pri
            cmb_actions.getModel().BackgroundColor = bg_surf
            cmb_actions.getModel().TextColor = txt_pri
            cmb_model.getModel().BackgroundColor = bg_surf
            cmb_model.getModel().TextColor = txt_pri
            btn_new.getModel().BackgroundColor = bg_surf
            btn_new.getModel().TextColor = txt_pri
            cmb_hist.getModel().BackgroundColor = bg_surf
            cmb_hist.getModel().TextColor = txt_pri
            btn_cfg.getModel().BackgroundColor = bg_surf
            btn_cfg.getModel().TextColor = txt_pri
            for b_ico in (btn_upload, btn_voice):
                b_ico.getModel().BackgroundColor = bg_surf
                b_ico.getModel().TextColor = _hex_to_int(t.get("text_muted"), 0x8B95A7)
            for chip in (btn_doc, btn_proof):
                chip.getModel().BackgroundColor = bg_surf
                chip.getModel().TextColor = pri_c
            btn_approve.getModel().BackgroundColor = acc_c
            btn_approve.getModel().TextColor = _contrast_fg(acc_c)
            for b_sec in (btn_reject, btn_edit, btn_retry):
                b_sec.getModel().BackgroundColor = border_c
                b_sec.getModel().TextColor = txt_pri
            txt_in.getModel().BackgroundColor = bg_surf
            txt_in.getModel().TextColor = txt_pri
            btn_send.getModel().BackgroundColor = pri_c
            btn_send.getModel().TextColor = _contrast_fg(pri_c)
            for b_ctrl, is_user, _, _, av_ctrl in self._bubbles:
                bm = b_ctrl.getModel()
                bm.BackgroundColor = pri_c if is_user else bg_surf
                bm.TextColor = _contrast_fg(pri_c) if is_user else txt_pri
                if av_ctrl:
                    av_ctrl.getModel().TextColor = pri_c
            _layout_bubbles()

        _THEME_LISTENERS.append(_apply_panel_theme)
        _apply_panel_theme(self._active_theme)

        def set_pending(plan=None, theme=None, edit_plan=None, app_theme=None):
            self._last_plan = plan
            self._last_theme = theme
            self._last_edit_plan = edit_plan
            self._last_app_theme = app_theme
            has_pending = bool(plan or theme or edit_plan or app_theme)
            btn_approve.setEnable(has_pending)
            btn_reject.setEnable(has_pending)
            btn_approve.setVisible(has_pending)
            btn_reject.setVisible(has_pending)
            _layout_bubbles()

        def _active_doc_summary():
            ctrl = frame.getController()
            doc = ctrl.getModel() if ctrl else None
            if not doc:
                return "none", ""
            if doc.supportsService("com.sun.star.text.TextDocument"):
                lines = []
                idx = 0
                enum = doc.Text.createEnumeration()
                while enum.hasMoreElements() and idx < 12:
                    el = enum.nextElement()
                    if el.supportsService("com.sun.star.text.Paragraph"):
                        lines.append(f"[{idx}] {el.String[:200]}")
                        idx += 1
                return "writer", "\n".join(lines)
            if doc.supportsService("com.sun.star.sheet.SpreadsheetDocument"):
                sheet = ctrl.getActiveSheet()
                return "calc", f"Active sheet: {sheet.Name}"
            if doc.supportsService("com.sun.star.presentation.PresentationDocument"):
                return "impress", f"Slides count: {doc.DrawPages.Count}"
            return "unknown", ""

        def _apply_edit_to_active_doc(edit_plan):
            ctrl = frame.getController()
            doc = ctrl.getModel() if ctrl else None
            if not doc:
                raise RuntimeError("No active document.")
            act = edit_plan.get("action")
            new_val = str(edit_plan.get("new_text", ""))
            if DANGEROUS_FORMULA_RE.search(new_val) or DANGEROUS_FORMULA_RE.search(str(edit_plan.get("formula", ""))):
                raise RuntimeError("Blocked dangerous spreadsheet formula.")

            if doc.supportsService("com.sun.star.text.TextDocument"):
                if act == "replace_paragraph":
                    target_idx = int(edit_plan.get("paragraph_index", 0))
                    idx, enum = 0, doc.Text.createEnumeration()
                    while enum.hasMoreElements():
                        el = enum.nextElement()
                        if el.supportsService("com.sun.star.text.Paragraph"):
                            if idx == target_idx:
                                el.String = new_val
                                return
                            idx += 1
                    raise IndexError("Paragraph not found")
                if act == "append_paragraph":
                    from com.sun.star.text.ControlCharacter import PARAGRAPH_BREAK
                    cursor = doc.Text.createTextCursor()
                    cursor.gotoEnd(False)
                    doc.Text.insertControlCharacter(cursor, PARAGRAPH_BREAK, False)
                    doc.Text.insertString(cursor, new_val, False)
                    return
                if act == "find_replace":
                    desc = doc.createReplaceDescriptor()
                    desc.SearchString = edit_plan.get("find_text", "")
                    desc.ReplaceString = edit_plan.get("replace_text", "")
                    doc.replaceAll(desc)
                    return
            elif doc.supportsService("com.sun.star.sheet.SpreadsheetDocument"):
                sheet = ctrl.getActiveSheet()
                cell_ref = edit_plan.get("cell", "A1")
                cell = sheet.getCellRangeByName(cell_ref)
                if edit_plan.get("formula"):
                    cell.Formula = str(edit_plan["formula"])
                else:
                    cell.String = new_val
                return
            elif doc.supportsService("com.sun.star.presentation.PresentationDocument"):
                if act == "add_slide":
                    doc.DrawPages.insertNewByIndex(doc.DrawPages.Count)
                    return

        def on_send(override_msg=None):
            msg = (override_msg if override_msg is not None else txt_in.getText()).strip()
            if not msg:
                return
            if DANGEROUS_PROMPT_RE.search(msg):
                _add_bubble("assistant", "🛡 Blocked by Max Security Policy: shell commands, private paths, and macros are forbidden.")
                return
            tok = _ensure_token(ctx, frame)
            if not tok:
                _add_bubble("assistant", "⚠ Account sign-in is required to use AI Copilot.")
                return
            if override_msg is None:
                txt_in.setText("")
            c = _load_cfg()
            lbl_status.setText("✦ AI Copilot")
            mode = cmb_mode.getSelectedItem() or "auto"
            self._last_user_msg = msg
            self._last_user_mode = mode
            btn_edit.setEnable(True)
            _add_bubble("user", msg)
            think_idx = _add_bubble("assistant", "✦ Thinking ⠋ (0s)...")

            btn_send.setEnable(False)
            btn_retry.setEnable(False)
            btn_send.setLabel("⏳")
            prg_load.setVisible(True)
            stop_ev = threading.Event()
            t0 = time.time()

            def _spin():
                frames = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")
                step = 0
                while not stop_ev.is_set():
                    val = 15 + ((step * 12) % 80)
                    try:
                        prg_load.getModel().ProgressValue = val
                        _update_bubble(think_idx, f"✦ Thinking {frames[step % len(frames)]} ({int(time.time() - t0)}s)...")
                    except Exception:
                        pass
                    step += 1
                    stop_ev.wait(0.2)

            def _worker():
                try:
                    low = msg.lower()
                    if mode == "app_theme" or (mode == "auto" and any(k in low for k in ("libreoffice theme", "dark theme", "light theme", "icon theme", "breeze", "colibre", "sifr"))):
                        ol_res = _http_json(
                            f"{c['ollama_url'].rstrip('/')}/api/chat",
                            {
                                "model": c["ollama_model"],
                                "stream": False,
                                "format": {
                                    "type": "object",
                                    "properties": {
                                        "symbol_style": {"type": "string", "enum": ["colibre", "colibre_dark", "breeze", "breeze_dark", "sifr", "sifr_dark", "elementary", "sukapura"]},
                                        "color_scheme": {"type": "string", "enum": ["LibreOffice", "LibreOffice Dark"]},
                                        "summary": {"type": "string"},
                                    },
                                    "required": ["symbol_style", "color_scheme", "summary"],
                                },
                                "messages": [
                                    {"role": "system", "content": "Return ONLY JSON for LibreOffice app-wide icon & color scheme."},
                                    {"role": "user", "content": msg},
                                ],
                            },
                            method="POST",
                        )
                        app_theme = json.loads(ol_res["message"]["content"])
                        stop_ev.set()
                        _update_bubble(think_idx, f"✦ Whole-LibreOffice Theme Proposal:\nIcons: {app_theme['symbol_style']} | Scheme: {app_theme['color_scheme']}\n{app_theme['summary']}\nClick '✓ Grant Permission & Apply'.")
                        set_pending(app_theme=app_theme)
                        return

                    if mode == "edit_doc":
                        kind, summary = _active_doc_summary()
                        ol_res = _http_json(
                            f"{c['ollama_url'].rstrip('/')}/api/chat",
                            {
                                "model": c["ollama_model"],
                                "stream": False,
                                "format": {
                                    "type": "object",
                                    "properties": {
                                        "summary": {"type": "string"},
                                        "action": {"type": "string", "enum": ["replace_paragraph", "append_paragraph", "find_replace", "set_cell", "add_slide"]},
                                        "paragraph_index": {"type": "integer"},
                                        "new_text": {"type": "string"},
                                        "find_text": {"type": "string"},
                                        "replace_text": {"type": "string"},
                                        "cell": {"type": "string"},
                                        "formula": {"type": "string"},
                                    },
                                    "required": ["summary", "action"],
                                },
                                "messages": [
                                    {"role": "system", "content": "Return ONLY JSON for a safe LibreOffice edit plan. Never output macros or shell commands."},
                                    {"role": "user", "content": f"App: {kind}\nContext:\n{summary}\n\nRequest: {msg}"},
                                ],
                            },
                            method="POST",
                        )
                        edit_plan = json.loads(ol_res["message"]["content"])
                        stop_ev.set()
                        _update_bubble(think_idx, f"✦ Proposed Edit ({edit_plan.get('action')}):\n{edit_plan.get('summary')}\nClick '✓ Grant Permission & Apply'.")
                        set_pending(edit_plan=edit_plan)
                        return

                    hist_store = _get_history_store(c)
                    hist_store.append_message("user", msg, workspace_id=self._active_workspace_id or "default", model=c["ollama_model"])

                    if c.get("ai_mode") == "byok" and (c.get("byok_api_key") or c.get("byok_base_url")):
                        if mode == "generate_doc" or (mode == "auto" and any(k in msg.lower() for k in ("create a document", "write a document", "generate a", "draft a", "proposal", "report", "letter", "agenda"))):
                            sys_p = (
                                "You are a LibreOffice document architect. Return ONLY valid JSON with keys "
                                "'title' (string) and 'blocks' (list of objects with 'type' in "
                                "['heading_1','heading_2','paragraph','bullet_list','table'], 'text', 'items', 'rows')."
                            )
                            raw_json = call_byok_chat(c.get("byok_api_key", ""), c.get("byok_base_url", ""), c["ollama_model"], sys_p, msg, json_mode=True)
                            plan = json.loads(raw_json)
                            reply_txt = f"Proposed document blueprint: '{plan.get('title', 'Document')}' ({len(plan.get('blocks', []))} blocks). Grant permission to build."
                            lines = [f"✦ {reply_txt}"]
                            for idx, b in enumerate(plan.get("blocks", [])[:6], 1):
                                lines.append(f"  {idx}. [{b.get('type')}] {(b.get('text') or '')[:36]}")
                            stop_ev.set()
                            _update_bubble(think_idx, "\n".join(lines))
                            hist_store.append_message("assistant", reply_txt, workspace_id=self._active_workspace_id or "default", model=c["ollama_model"])
                            set_pending(plan=plan)
                            return
                        reply_txt = call_byok_chat(
                            c.get("byok_api_key", ""),
                            c.get("byok_base_url", ""),
                            c["ollama_model"],
                            "You are LibreOffice AI Copilot, a helpful private document assistant. Be concise and practical.",
                            msg,
                        )
                        stop_ev.set()
                        _update_bubble(think_idx, f"✦ {reply_txt}")
                        hist_store.append_message("assistant", reply_txt, workspace_id=self._active_workspace_id or "default", model=c["ollama_model"])
                        set_pending()
                        return

                    chat_body = {
                        "message": msg,
                        "mode": mode,
                        "no_server_history": bool(c.get("zero_knowledge_privacy", True)),
                        "model_override": c["ollama_model"],
                    }
                    if self._active_workspace_id and not c.get("zero_knowledge_privacy", True):
                        chat_body["workspace_id"] = self._active_workspace_id
                    res = _http_json(f"{c['api_url'].rstrip('/')}/api/v1/copilot/chat", chat_body, method="POST", token=tok)
                    extra = res.get("payload_json") or {}
                    plan, theme, edit_plan = extra.get("plan"), extra.get("theme"), extra.get("edit_plan")
                    lines = [f"✦ {res['content']}"]
                    if plan:
                        for idx, b in enumerate(plan.get("blocks", [])[:6], 1):
                            lines.append(f"  {idx}. [{b.get('type')}] {(b.get('text') or '')[:36]}")
                    elif theme:
                        lines.append(f"Theme: {theme.get('primary_color')} / {theme.get('accent_color')}")
                    stop_ev.set()
                    _update_bubble(think_idx, "\n".join(lines))
                    hist_store.append_message("assistant", res["content"], workspace_id=self._active_workspace_id or "default", model=c["ollama_model"])
                    set_pending(plan=plan, theme=theme, edit_plan=edit_plan)
                except urllib.error.HTTPError as he:
                    stop_ev.set()
                    body = he.read().decode("utf-8", errors="ignore")
                    _update_bubble(think_idx, f"⚠ Server ({he.code}): {body[:140]}")
                except Exception as exc:
                    stop_ev.set()
                    _update_bubble(think_idx, f"⚠ ERROR: {exc}")
                finally:
                    stop_ev.set()
                    try:
                        prg_load.setVisible(False)
                        btn_send.setLabel("➤")
                        btn_send.setEnable(True)
                        btn_retry.setEnable(bool(self._last_user_msg))
                    except Exception:
                        pass

            threading.Thread(target=_spin, daemon=True).start()
            threading.Thread(target=_worker, daemon=True).start()

        def _insert_plan_into_active_writer(doc, plan):
            from com.sun.star.text.ControlCharacter import PARAGRAPH_BREAK
            text_obj = doc.Text
            cursor = text_obj.createTextCursor()
            cursor.gotoEnd(False)
            if text_obj.String.strip():
                text_obj.insertControlCharacter(cursor, PARAGRAPH_BREAK, False)

            def _write_para(content, style=None):
                cursor.gotoEnd(False)
                if style:
                    try:
                        cursor.ParaStyleName = style
                    except Exception:
                        pass
                text_obj.insertString(cursor, str(content), False)
                text_obj.insertControlCharacter(cursor, PARAGRAPH_BREAK, False)

            if plan.get("title"):
                _write_para(plan["title"], "Title")

            for blk in plan.get("blocks", []):
                btype = blk.get("type", "paragraph")
                if btype == "heading_1":
                    _write_para(blk.get("text", ""), "Heading 1")
                elif btype == "heading_2":
                    _write_para(blk.get("text", ""), "Heading 2")
                elif btype == "bullet_list":
                    for item in blk.get("items", []):
                        _write_para(f"• {item}", "Standard")
                elif btype == "table":
                    rows = blk.get("rows") or []
                    if rows:
                        n_rows = len(rows)
                        n_cols = max(1, max(len(r) for r in rows))
                        tbl = doc.createInstance("com.sun.star.text.TextTable")
                        tbl.initialize(n_rows, n_cols)
                        cursor.gotoEnd(False)
                        text_obj.insertTextContent(cursor, tbl, False)
                        for r_i, row in enumerate(rows):
                            for c_i in range(min(n_cols, len(row))):
                                col_letter = chr(ord("A") + c_i) if c_i < 26 else f"A{chr(ord('A') + c_i - 26)}"
                                tbl.getCellByName(f"{col_letter}{r_i + 1}").setString(str(row[c_i]))
                        cursor.gotoEnd(False)
                        text_obj.insertControlCharacter(cursor, PARAGRAPH_BREAK, False)
                else:
                    _write_para(blk.get("text", ""), "Standard")

        def on_approve():
            c = _load_cfg()
            try:
                tok = _ensure_token(ctx, frame)
                base = c["api_url"].rstrip("/")
                if self._last_app_theme:
                    _apply_unified_theme(ctx, self._last_app_theme)
                    _add_bubble("assistant", f"✓ Applied 1-click theme to Copilot & LibreOffice: {self._last_app_theme['symbol_style']} / {self._last_app_theme['color_scheme']}")
                    set_pending()
                elif self._last_edit_plan:
                    _apply_edit_to_active_doc(self._last_edit_plan)
                    _add_bubble("assistant", f"✓ Applied edit: {self._last_edit_plan.get('summary')}")
                    set_pending()
                elif self._last_plan:
                    ctrl = frame.getController() if frame else None
                    active_doc = ctrl.getModel() if ctrl else None
                    if active_doc and active_doc.supportsService("com.sun.star.text.TextDocument"):
                        _insert_plan_into_active_writer(active_doc, self._last_plan)
                        _add_bubble("assistant", f"✓ Inserted '{self._last_plan.get('title', 'Proposal')}' into this window!")
                    else:
                        doc_res = _http_json(f"{base}/api/v1/copilot/documents/build", self._last_plan, method="POST", token=tok)
                        file_path = doc_res["versions"][0]["file_path"]
                        desktop = smgr.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
                        desktop.loadComponentFromURL(uno.systemPathToFileUrl(file_path), "_blank", 0, ())
                        _add_bubble("assistant", f"✓ Built '{doc_res['title']}' (v1.odt)")
                    set_pending()
                elif self._last_theme:
                    t_res = _http_json(f"{base}/api/v1/copilot/themes/save", self._last_theme, method="POST", token=tok)
                    _apply_unified_theme(ctx, self._last_theme)
                    _add_bubble("assistant", f"✓ Applied Theme Studio '{t_res['name']}' to Copilot & LibreOffice in 1 click!")
                    set_pending()
            except Exception as exc:
                _add_bubble("assistant", f"⚠ APPROVE ERROR: {exc}")

        def on_reject():
            set_pending()
            _add_bubble("assistant", "✕ Proposal dismissed.")

        def on_history():
            c = _load_cfg()
            try:
                msgs = _get_history_store(c).get_history(workspace_id=self._active_workspace_id, limit=8)
                if not msgs and not c.get("zero_knowledge_privacy", True) and c.get("jwt_token"):
                    msgs = _http_json(f"{c['api_url'].rstrip('/')}/api/v1/copilot/history", method="GET", token=c["jwt_token"])
                if not msgs:
                    _add_bubble("assistant", "✦ No saved chat history in this workspace yet.")
                    return
                for m in msgs[-6:]:
                    _add_bubble("user" if m["role"] == "user" else "assistant", m["content"])
            except Exception as exc:
                _add_bubble("assistant", f"⚠ HISTORY ERROR: {exc}")

        def on_cfg():
            h_obj = CopilotHandler(ctx)
            h_obj.frame = frame
            h_obj._open_settings_dialog()
            c_new = _load_cfg()
            m_list = _active_model_list(c_new)
            cmb_model.getModel().StringItemList = m_list
            m_pos = m_list.index(c_new["ollama_model"]) if c_new.get("ollama_model") in m_list else 0
            cmb_model.selectItemPos(m_pos, True)
            _refresh_history_dropdown()

        def on_proof():
            c = _load_cfg()
            try:
                controller = frame.getController()
                sel = controller.getSelection() if controller else None
                text = sel.getByIndex(0).getString().strip() if sel and sel.getCount() > 0 else ""
                if not text:
                    _add_bubble("assistant", "⚠ Select text in the document first.")
                    return
                res = _http_form(f"{c['languagetool_url'].rstrip('/')}/v2/check", {"text": text, "language": "en-US"})
                matches = res.get("matches", [])
                if not matches:
                    _add_bubble("assistant", "✓ LanguageTool: No grammar issues found.")
                    return
                out = ["✦ LanguageTool Matches:"]
                for m in matches[:5]:
                    reps = ", ".join(r["value"] for r in m.get("replacements", [])[:3]) or "none"
                    out.append(f"  - {m['message']} (Try: {reps})")
                _add_bubble("assistant", "\n".join(out))
            except Exception as exc:
                _add_bubble("assistant", f"⚠ LanguageTool error: {exc}")

        def on_edit():
            if self._last_user_msg:
                txt_in.setText(self._last_user_msg)
                try:
                    txt_in.setFocus()
                except Exception:
                    pass

        def on_retry():
            if self._last_user_msg:
                on_send(override_msg=self._last_user_msg)

        def _clear_chat_for_new(welcome_msg="Started a new chat. Ask me anything!"):
            for b_ctrl, _, _, _, av_ctrl in self._bubbles:
                try:
                    b_ctrl.setVisible(False)
                    if av_ctrl:
                        av_ctrl.setVisible(False)
                except Exception:
                    pass
            self._bubbles.clear()
            set_pending()
            _add_bubble("assistant", welcome_msg)

        def _refresh_history_dropdown():
            c = _load_cfg()
            items = ["History ▾", "+ New Project...", "↻ Recent Chats"]
            entries = [("header", None), ("new_project", None), ("recent", None)]
            try:
                ws_list = _get_history_store(c).list_workspaces()
                for w_item in ws_list[:10]:
                    if w_item["id"] == "default":
                        continue
                    items.append(f"📁 {w_item['name']}")
                    entries.append(("workspace", w_item))
            except Exception:
                pass
            self._hist_entries = entries
            cmb_hist.getModel().StringItemList = tuple(items)
            cmb_hist.selectItemPos(0, True)

        def _open_new_project_dialog():
            tok = _ensure_token(ctx, frame)
            if not tok:
                return
            dlg_m = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialogModel", ctx)
            dlg_m.Width = 220
            dlg_m.Height = 115
            dlg_m.Title = "New Project Workspace"
            _add_ctrl(dlg_m, "FixedText", "lblN", 8, 8, 204, 12, {"Label": "Project Name:"})
            _add_ctrl(dlg_m, "Edit", "edN", 8, 22, 204, 14, {"Text": ""})
            _add_ctrl(dlg_m, "FixedText", "lblI", 8, 42, 204, 12, {"Label": "Project Instructions (optional):"})
            _add_ctrl(dlg_m, "Edit", "edI", 8, 56, 204, 24, {"MultiLine": True, "Text": ""})
            _add_ctrl(dlg_m, "Button", "btnCreate", 132, 88, 80, 18, {"Label": "Create Project", "DefaultButton": True})
            dlg = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialog", ctx)
            dlg.setModel(dlg_m)
            dlg.createPeer(toolkit, frame.getContainerWindow() if frame else None)

            def _create():
                name = dlg.getControl("edN").getText().strip()
                instr = dlg.getControl("edI").getText().strip()
                if not name:
                    return
                c = _load_cfg()
                try:
                    ws = _get_history_store(c).create_workspace(name, instr)
                    self._active_workspace_id = ws["id"]
                    dlg.endExecute()
                    _refresh_history_dropdown()
                    _clear_chat_for_new(f"📁 Switched to private project '{ws['name']}'. Ask me anything!")
                except Exception as exc:
                    _add_bubble("assistant", f"⚠ Project error: {exc}")
                    dlg.endExecute()

            dlg.getControl("btnCreate").addActionListener(_ClickListener(_create))
            dlg.execute()
            dlg.dispose()

        def _on_hist_select():
            pos = cmb_hist.getSelectedItemPos()
            if pos <= 0 or pos >= len(self._hist_entries):
                return
            kind, data = self._hist_entries[pos]
            cmb_hist.selectItemPos(0, True)
            if kind == "new_project":
                _open_new_project_dialog()
            elif kind == "recent":
                on_history()
            elif kind == "workspace" and data:
                self._active_workspace_id = data["id"]
                _clear_chat_for_new(f"📁 Active project: '{data['name']}'. Ask me anything!")

        def _on_upload():
            tok = _ensure_token(ctx, frame)
            if not tok:
                return
            try:
                fp = smgr.createInstanceWithContext("com.sun.star.ui.dialogs.FilePicker", ctx)
                fp.setTitle("Attach Image or Document to AI Copilot")
                fp.appendFilter("Images & Documents", "*.png;*.jpg;*.jpeg;*.webp;*.txt;*.md;*.csv;*.odt;*.docx")
                if fp.execute() != 1:
                    return
                files = fp.getFiles()
                if not files:
                    return
                local_path = pathlib.Path(uno.fileUrlToSystemPath(files[0]))
                ext = local_path.suffix.lower()
                c = _load_cfg()
                base = c["api_url"].rstrip("/")
                if ext in {".png", ".jpg", ".jpeg", ".webp"}:
                    _add_bubble("user", f"📎 Attached image: {local_path.name}")
                    think_idx = _add_bubble("assistant", "✦ Extracting from image ⠋...")
                    b64 = base64.b64encode(local_path.read_bytes()).decode("ascii")

                    def _vis_worker():
                        try:
                            res = _http_json(
                                f"{base}/api/v1/copilot/vision/extract",
                                {"image_base64": b64, "prompt": txt_in.getText().strip() or "Extract structured document plan from this image."},
                                method="POST",
                                token=tok,
                            )
                            plan = res.get("plan")
                            _update_bubble(think_idx, f"✦ Extracted '{plan.get('title', local_path.name)}' ({len(plan.get('blocks', []))} blocks).\nClick '🛡 Grant Permission & Apply'.")
                            set_pending(plan=plan)
                        except Exception as exc:
                            _update_bubble(think_idx, f"⚠ Vision upload error: {exc}")

                    threading.Thread(target=_vis_worker, daemon=True).start()
                else:
                    snippet = local_path.read_text(encoding="utf-8", errors="ignore")[:1200] if ext in {".txt", ".md", ".csv"} else ""
                    _add_bubble("user", f"📎 Attached file: {local_path.name}")
                    if snippet:
                        txt_in.setText(f"Regarding attached file '{local_path.name}':\n{snippet[:600]}\n\n")
                    _add_bubble("assistant", f"✦ Loaded '{local_path.name}'. Type your question and press ➤.")
            except Exception as exc:
                _add_bubble("assistant", f"⚠ Upload error: {exc}")

        def _on_voice():
            btn_voice.setEnable(False)
            btn_voice.setLabel("🔴")
            _add_bubble("assistant", "🎤 Listening locally (speak clearly for up to 5 seconds)...")

            def _voice_worker():
                try:
                    if sys.platform == "win32":
                        ps_cmd = (
                            "Add-Type -AssemblyName System.Speech; "
                            "$r = New-Object System.Speech.Recognition.SpeechRecognitionEngine; "
                            "$r.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar)); "
                            "$r.SetInputToDefaultAudioDevice(); "
                            "$res = $r.Recognize([TimeSpan]::FromSeconds(5)); "
                            "if ($res) { Write-Output $res.Text }"
                        )
                        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                        out = subprocess.check_output(
                            ["powershell", "-NoProfile", "-Command", ps_cmd],
                            stderr=subprocess.STDOUT,
                            timeout=20,
                            creationflags=flags,
                        ).decode("utf-8", errors="ignore").strip()
                    else:
                        out = ""
                    if out:
                        cur = txt_in.getText().strip()
                        txt_in.setText(f"{cur} {out}".strip() if cur else out)
                        _add_bubble("assistant", f"🎤 Heard: \"{out}\" — press ➤ to send.")
                    else:
                        _add_bubble("assistant", "🎤 No speech detected (check microphone permissions or type below).")
                except subprocess.TimeoutExpired:
                    _add_bubble("assistant", "🎤 Voice listening timed out — check Windows Microphone permissions or try again.")
                except subprocess.CalledProcessError as exc:
                    detail = (exc.output or b"").decode("utf-8", errors="ignore").strip().splitlines()
                    msg = detail[-1][:90] if detail else "Microphone or Windows Speech Recognition unavailable"
                    _add_bubble("assistant", f"🎤 Voice unavailable: {msg}")
                except Exception as exc:
                    _add_bubble("assistant", f"🎤 Voice unavailable on this device: {str(exc)[:80]}")
                finally:
                    try:
                        btn_voice.setLabel("🎤")
                        btn_voice.setEnable(True)
                    except Exception:
                        pass

            threading.Thread(target=_voice_worker, daemon=True).start()

        def _on_actions_select():
            pos = cmb_actions.getSelectedItemPos()
            if pos <= 0:
                return
            sel = cmb_actions.getSelectedItem()
            cmb_actions.selectItemPos(0, True)
            if sel == "✎ Proofread Selection":
                on_proof()
            elif sel == "✦ + Proposal":
                txt_in.setText("Create a 1-page project proposal with a budget table")
            elif sel == "↻ Rewrite Selection":
                h_rw = CopilotHandler(ctx)
                h_rw.frame = frame
                ctrl = frame.getController() if frame else None
                s = ctrl.getSelection() if ctrl else None
                if not s or s.getCount() == 0 or not s.getByIndex(0).getString().strip():
                    _add_bubble("assistant", "⚠ Select text in your document first to rewrite.")
                else:
                    h_rw._handle_rewrite(s.getByIndex(0), s.getByIndex(0).getString().strip())
            elif sel.startswith("Mode: "):
                m_val = sel.replace("Mode: ", "").strip()
                modes = ("auto", "edit_doc", "app_theme", "generate_doc", "create_theme", "chat")
                if m_val in modes:
                    cmb_mode.selectItemPos(modes.index(m_val), True)
                    _add_bubble("assistant", f"✦ Switched mode to '{m_val}'.")

        def _on_model_select():
            m_name = cmb_model.getSelectedItem()
            if not m_name:
                return
            c = _load_cfg()
            if c.get("ollama_model") == m_name:
                return
            c["ollama_model"] = m_name
            _save_cfg(c)
            if c.get("jwt_token"):
                try:
                    _http_json(f"{c['api_url'].rstrip('/')}/api/v1/copilot/settings", {"ollama_model": m_name}, method="PUT", token=c["jwt_token"])
                except Exception:
                    pass
            _add_bubble("assistant", f"✦ Model switched to '{m_name}'.")

        btn_send.addActionListener(_ClickListener(lambda: on_send()))
        btn_approve.addActionListener(_ClickListener(on_approve))
        btn_reject.addActionListener(_ClickListener(on_reject))
        btn_edit.addActionListener(_ClickListener(on_edit))
        btn_retry.addActionListener(_ClickListener(on_retry))
        btn_new.addActionListener(_ClickListener(lambda: (setattr(self, "_active_workspace_id", None), _clear_chat_for_new())))
        cmb_hist.addItemListener(_ItemListener(_on_hist_select))
        cmb_actions.addItemListener(_ItemListener(_on_actions_select))
        cmb_model.addItemListener(_ItemListener(_on_model_select))
        btn_upload.addActionListener(_ClickListener(_on_upload))
        btn_voice.addActionListener(_ClickListener(_on_voice))
        btn_help.addActionListener(_ClickListener(lambda: webbrowser.open(_load_cfg().get("help_url") or DEFAULT_CONFIG["help_url"])))
        btn_cfg.addActionListener(_ClickListener(on_cfg))
        btn_doc.addActionListener(_ClickListener(lambda: txt_in.setText("Create a 1-page project proposal with a budget table")))
        btn_proof.addActionListener(_ClickListener(on_proof))
        _refresh_history_dropdown()
        threading.Thread(target=lambda: (time.sleep(0.4), _maybe_show_release_notes(ctx, frame)), daemon=True).start()

    def getRealInterface(self):
        return self

    @property
    def Window(self):
        return self.window

    def createAccessible(self, parent):
        return parent

    def getHeightForWidth(self, width):
        return LayoutSize(480, 560, 520)

    def getMinimalWidth(self):
        return 260


class CopilotSidebarFactory(unohelper.Base, XServiceInfo, XUIElementFactory):
    def __init__(self, ctx):
        self.ctx = ctx

    def getImplementationName(self):
        return SIDEBAR_FACTORY_NAME

    def supportsService(self, name):
        return name in SIDEBAR_FACTORY_SERVICES

    def getSupportedServiceNames(self):
        return SIDEBAR_FACTORY_SERVICES

    def createUIElement(self, resource_url, args):
        frame, parent_win = None, None
        for prop in args:
            if prop.Name == "Frame":
                frame = prop.Value
            elif prop.Name == "ParentWindow":
                parent_win = prop.Value
        return CopilotSidebarPanel(self.ctx, frame, parent_win, resource_url)


class CopilotThemePanel(unohelper.Base, XUIElement, XToolPanel, XSidebarPanel):
    """Dedicated 'Copilot Theme' Sidebar tab for 1-click unified Copilot + LibreOffice theming."""

    def __init__(self, ctx, frame, parent_win, resource_url):
        self.ctx = ctx
        self.frame = frame
        self.ResourceURL = resource_url
        self.Frame = frame
        self.Type = TOOLPANEL
        self._themes = []

        smgr = ctx.ServiceManager
        toolkit = smgr.createInstanceWithContext("com.sun.star.awt.Toolkit", ctx)
        cont = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlContainer", ctx)
        cont_model = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlContainerModel", ctx)
        cont_model.BackgroundColor = 0x0B0C0E
        cont.setModel(cont_model)
        cont.createPeer(toolkit, parent_win)
        ps = parent_win.getPosSize()
        w = max(260, ps.Width or 320)
        h = max(460, ps.Height or 540)
        cont.setPosSize(0, 0, w, h, 15)
        cont.setVisible(True)
        self.window = cont

        def make_ctrl(kind, name, x, y, cw, ch, props):
            c = smgr.createInstanceWithContext(f"com.sun.star.awt.UnoControl{kind}", ctx)
            m = smgr.createInstanceWithContext(f"com.sun.star.awt.UnoControl{kind}Model", ctx)
            for k, v in props.items():
                setattr(m, k, v)
            c.setModel(m)
            cont.addControl(name, c)
            c.setPosSize(x, y, cw, ch, 15)
            return c

        lbl_title = make_ctrl("FixedText", "lblTitle", 8, 8, w - 16, 18, {"Label": "✦ Copilot Theme Studio (1-Click Sync)", "TextColor": 0xECEEF2})
        lbl_sub = make_ctrl("FixedText", "lblSub", 8, 28, w - 16, 16, {"Label": "Default & User-Generated Themes", "TextColor": 0x8B8F99})
        lst_themes = make_ctrl("ListBox", "lstThemes", 8, 48, w - 16, 150, {"Dropdown": False, "Border": 2, "BackgroundColor": 0x18191D, "TextColor": 0xECEEF2})
        txt_preview = make_ctrl("Edit", "txtPreview", 8, 206, w - 16, 86, {"MultiLine": True, "ReadOnly": True, "Border": 2, "BackgroundColor": 0x18191D, "TextColor": 0xECEEF2, "Text": "Select a theme to preview..."})
        btn_apply = make_ctrl("Button", "btnApply", 8, 298, w - 16, 30, {"Label": "✦ Apply to Copilot + LibreOffice (1 Click)", "BackgroundColor": 0x22C55E, "TextColor": 0xFFFFFF})
        half_w = max(110, (w - 22) // 2)
        btn_refresh = make_ctrl("Button", "btnRefresh", 8, 334, half_w, 24, {"Label": "↻ Refresh", "BackgroundColor": 0x27282E, "TextColor": 0xECEEF2})
        btn_reset = make_ctrl("Button", "btnReset", 14 + half_w, 334, half_w, 24, {"Label": "↺ Reset Default", "BackgroundColor": 0x27282E, "TextColor": 0xECEEF2})

        lbl_gen = make_ctrl("FixedText", "lblGen", 8, 368, w - 16, 16, {"Label": "Generate New Theme with AI:", "TextColor": 0xECEEF2})
        txt_prompt = make_ctrl("Edit", "txtPrompt", 8, 388, w - 16, 44, {"MultiLine": True, "Border": 2, "BackgroundColor": 0x18191D, "TextColor": 0xECEEF2, "Text": ""})
        btn_gen = make_ctrl("Button", "btnGen", 8, 438, w - 16, 28, {"Label": "✨ Generate, Save & Select Theme", "BackgroundColor": 0x3B82F6, "TextColor": 0xFFFFFF})
        prg_theme = make_ctrl("ProgressBar", "prgTheme", 8, 470, w - 16, 4, {"ProgressValueMin": 0, "ProgressValueMax": 100, "ProgressValue": 0})
        prg_theme.setVisible(False)
        lbl_status = make_ctrl("FixedText", "lblThemeStatus", 8, 478, w - 16, 32, {"Label": "Ready.", "MultiLine": True, "TextColor": 0x8B8F99})

        def _apply_theme_panel_colors(t):
            bg_pri = _hex_to_int(t.get("bg_primary"), 0x0B0C0E)
            bg_surf = _hex_to_int(t.get("bg_surface"), 0x18191D)
            border_c = _hex_to_int(t.get("border_color"), 0x27282E)
            txt_pri = _hex_to_int(t.get("text_primary"), 0xECEEF2)
            txt_mut = _hex_to_int(t.get("text_muted"), 0x8B8F99)
            pri_c = _hex_to_int(t.get("primary_color"), 0x3B82F6)
            acc_c = _hex_to_int(t.get("accent_color"), 0x22C55E)

            cont_model.BackgroundColor = bg_pri
            for lbl in (lbl_title, lbl_gen):
                lbl.getModel().TextColor = txt_pri
            for lbl in (lbl_sub, lbl_status):
                lbl.getModel().TextColor = txt_mut
            for ctrl in (lst_themes, txt_preview, txt_prompt):
                ctrl.getModel().BackgroundColor = bg_surf
                ctrl.getModel().TextColor = txt_pri
            btn_apply.getModel().BackgroundColor = acc_c
            btn_apply.getModel().TextColor = _contrast_fg(acc_c)
            btn_refresh.getModel().BackgroundColor = border_c
            btn_refresh.getModel().TextColor = txt_pri
            btn_reset.getModel().BackgroundColor = border_c
            btn_reset.getModel().TextColor = txt_pri
            btn_gen.getModel().BackgroundColor = pri_c
            btn_gen.getModel().TextColor = _contrast_fg(pri_c)

        _THEME_LISTENERS.append(_apply_theme_panel_colors)
        cfg0 = _load_cfg()
        if isinstance(cfg0.get("active_theme"), dict):
            _apply_theme_panel_colors(cfg0["active_theme"])
        else:
            _apply_theme_panel_colors(_get_default_theme(ctx))

        def _update_preview():
            idx = lst_themes.getSelectedItemPos()
            if idx < 0 or idx >= len(self._themes):
                return
            t = self._themes[idx]
            txt_preview.setText(
                f"{t.get('name')} [{t.get('source', 'Default')}]\n"
                f"{t.get('description', '')}\n"
                f"Icons: {t.get('symbol_style', 'colibre')} | LO: {t.get('color_scheme', 'LibreOffice')}\n"
                f"Palette: {t.get('bg_primary')} / {t.get('primary_color')} / {t.get('accent_color')}"
            )

        def _load_themes(select_name=None):
            c = _load_cfg()
            base = c["api_url"].rstrip("/")
            tok = c.get("jwt_token")
            collected = []
            seen = set()

            try:
                curated = _http_json(f"{base}/api/v1/copilot/themes/curated", method="GET")
                for item in curated:
                    item["source"] = "Default"
                    collected.append(item)
                    seen.add(item.get("name"))
            except Exception:
                for item in DEFAULT_THEMES:
                    collected.append(dict(item))
                    seen.add(item.get("name"))

            if tok:
                try:
                    user_themes = _http_json(f"{base}/api/v1/copilot/themes", method="GET", token=tok)
                    for ut in user_themes:
                        spec = dict(ut.get("spec_json") or {})
                        spec["name"] = ut.get("name", spec.get("name", "Custom"))
                        spec["description"] = ut.get("description", spec.get("description", ""))
                        spec["source"] = "User"
                        collected.append(spec)
                        seen.add(spec["name"])
                except Exception:
                    pass

            for ct in c.get("custom_themes") or []:
                if ct.get("name") not in seen:
                    item = dict(ct)
                    item["source"] = "Local"
                    collected.append(item)
                    seen.add(item.get("name"))

            self._themes = collected
            labels = tuple(f"[{t.get('source', 'Default')}] {t.get('name', 'Theme')}" for t in collected)
            lst_themes.getModel().StringItemList = labels
            if collected:
                sel_i = 0
                if select_name:
                    for i, t in enumerate(collected):
                        if t.get("name") == select_name:
                            sel_i = i
                            break
                lst_themes.selectItemPos(sel_i, True)
                _update_preview()

        class _SelectListener(unohelper.Base):
            pass

        def _on_apply_clicked():
            idx = lst_themes.getSelectedItemPos()
            if idx < 0 or idx >= len(self._themes):
                lbl_status.setText("⚠ Select a theme first.")
                return
            t = self._themes[idx]
            try:
                _apply_unified_theme(ctx, t)
                _update_preview()
                lbl_status.setText(f"✓ Applied '{t.get('name')}' to Copilot + LibreOffice!")
            except Exception as exc:
                lbl_status.setText(f"⚠ Apply failed: {exc}")

        def _on_generate_clicked():
            prompt = txt_prompt.getText().strip()
            if not prompt:
                lbl_status.setText("⚠ Enter a theme idea (e.g. 'Midnight neon purple').")
                return
            c = _load_cfg()
            tok = c.get("jwt_token")
            base = c["api_url"].rstrip("/")

            btn_gen.setEnable(False)
            btn_gen.setLabel("⏳ Generating...")
            prg_theme.setVisible(True)
            stop_ev = threading.Event()
            t0 = time.time()

            def _spin():
                frames = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")
                step = 0
                while not stop_ev.is_set():
                    try:
                        prg_theme.getModel().ProgressValue = 15 + ((step * 12) % 80)
                        lbl_status.setText(f"⏳ Generating theme {frames[step % len(frames)]} ({int(time.time() - t0)}s)...")
                    except Exception:
                        pass
                    step += 1
                    stop_ev.wait(0.2)

            def _worker():
                try:
                    theme_spec = None
                    if tok:
                        res = _http_json(f"{base}/api/v1/copilot/chat", {"message": prompt, "mode": "create_theme"}, method="POST", token=tok)
                        theme_spec = (res.get("payload_json") or {}).get("theme")
                        if theme_spec:
                            _http_json(f"{base}/api/v1/copilot/themes/save", theme_spec, method="POST", token=tok)
                    if not theme_spec:
                        ol_res = _http_json(
                            f"{c['ollama_url'].rstrip('/')}/api/chat",
                            {
                                "model": c["ollama_model"],
                                "stream": False,
                                "format": {
                                    "type": "object",
                                    "properties": {
                                        "name": {"type": "string"},
                                        "description": {"type": "string"},
                                        "bg_primary": {"type": "string"},
                                        "bg_surface": {"type": "string"},
                                        "border_color": {"type": "string"},
                                        "text_primary": {"type": "string"},
                                        "text_muted": {"type": "string"},
                                        "primary_color": {"type": "string"},
                                        "accent_color": {"type": "string"},
                                        "symbol_style": {"type": "string", "enum": ["colibre", "colibre_dark", "breeze", "breeze_dark", "sifr_dark", "sukapura"]},
                                        "color_scheme": {"type": "string", "enum": ["LibreOffice", "LibreOffice Dark"]},
                                    },
                                    "required": ["name", "bg_primary", "bg_surface", "text_primary", "primary_color", "accent_color", "symbol_style", "color_scheme"],
                                },
                                "messages": [
                                    {"role": "system", "content": "Generate a cohesive #RRGGBB UI theme JSON for LibreOffice & AI Copilot."},
                                    {"role": "user", "content": prompt},
                                ],
                            },
                            method="POST",
                        )
                        theme_spec = json.loads(ol_res["message"]["content"])
                        customs = list(c.get("custom_themes") or [])
                        customs.append(theme_spec)
                        c["custom_themes"] = customs
                        _save_cfg(c)

                    stop_ev.set()
                    txt_prompt.setText("")
                    _load_themes(select_name=theme_spec.get("name"))
                    _apply_unified_theme(ctx, theme_spec)
                    lbl_status.setText(f"✓ Generated & applied '{theme_spec.get('name')}'!")
                except Exception as exc:
                    stop_ev.set()
                    lbl_status.setText(f"⚠ Generate error: {str(exc)[:80]}")
                finally:
                    stop_ev.set()
                    try:
                        prg_theme.setVisible(False)
                        btn_gen.setLabel("✨ Generate, Save & Select Theme")
                        btn_gen.setEnable(True)
                    except Exception:
                        pass

            threading.Thread(target=_spin, daemon=True).start()
            threading.Thread(target=_worker, daemon=True).start()

        def _on_reset_clicked():
            _reset_libreoffice_default(ctx)
            lbl_status.setText("✓ Reverted LibreOffice to System/Default theme.")

        def on_resize(nw, nh):
            nw, nh = max(250, nw), max(460, nh)
            cont.setPosSize(0, 0, nw, nh, 15)
            hw = max(110, (nw - 22) // 2)
            for ctrl, y, ch in (
                (lbl_title, 8, 18), (lbl_sub, 28, 16), (lst_themes, 48, 150),
                (txt_preview, 206, 86), (btn_apply, 298, 30),
                (lbl_gen, 368, 16), (txt_prompt, 388, 44), (btn_gen, 438, 28), (prg_theme, 470, 4), (lbl_status, 478, 36),
            ):
                ctrl.setPosSize(8, y, nw - 16, ch, 15)
            btn_refresh.setPosSize(8, 334, hw, 24, 15)
            btn_reset.setPosSize(14 + hw, 334, hw, 24, 15)

        parent_win.addWindowListener(_ResizeListener(on_resize))
        lst_themes.addItemListener(_ItemListener(_update_preview))
        btn_apply.addActionListener(_ClickListener(_on_apply_clicked))
        btn_refresh.addActionListener(_ClickListener(lambda: _load_themes()))
        btn_reset.addActionListener(_ClickListener(_on_reset_clicked))
        btn_gen.addActionListener(_ClickListener(_on_generate_clicked))
        _load_themes()

    def getRealInterface(self):
        return self

    @property
    def Window(self):
        return self.window

    def createAccessible(self, parent):
        return parent

    def getHeightForWidth(self, width):
        return LayoutSize(480, 560, 520)

    def getMinimalWidth(self):
        return 250


class CopilotThemeSidebarFactory(unohelper.Base, XServiceInfo, XUIElementFactory):
    def __init__(self, ctx):
        self.ctx = ctx

    def getImplementationName(self):
        return THEME_SIDEBAR_FACTORY_NAME

    def supportsService(self, name):
        return name in SIDEBAR_FACTORY_SERVICES

    def getSupportedServiceNames(self):
        return SIDEBAR_FACTORY_SERVICES

    def createUIElement(self, resource_url, args):
        frame, parent_win = None, None
        for prop in args:
            if prop.Name == "Frame":
                frame = prop.Value
            elif prop.Name == "ParentWindow":
                parent_win = prop.Value
        return CopilotThemePanel(self.ctx, frame, parent_win, resource_url)


g_ImplementationHelper = unohelper.ImplementationHelper()
g_ImplementationHelper.addImplementation(CopilotHandler, IMPLEMENTATION_NAME, SERVICES)
g_ImplementationHelper.addImplementation(CopilotSidebarFactory, SIDEBAR_FACTORY_NAME, SIDEBAR_FACTORY_SERVICES)
g_ImplementationHelper.addImplementation(CopilotThemeSidebarFactory, THEME_SIDEBAR_FACTORY_NAME, SIDEBAR_FACTORY_SERVICES)
