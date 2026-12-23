"""LibreOffice AI Copilot UNO Extension v3.0.0 by 2BigDev.
- Mandatory account auth (JWT only on disk, no plaintext passwords) + subscription quota display
- Whole-LibreOffice app theme controller (SymbolStyle + ColorScheme via ConfigurationProvider)
- Multi-app worker (Writer, Calc, Impress) gated by human permission & formula/macro security
- Multi-model selector (llama3.2:1b/3b, qwen2.5:3b/7b, mistral, gemma2:2b)
"""
import json
import pathlib
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import uno
import unohelper
from com.sun.star.awt import MessageBoxButtons as MSG_BUTTONS
from com.sun.star.awt import XActionListener, XItemListener, XWindowListener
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
EXTENSION_VERSION = "3.7.0"

RELEASE_NOTES_TEXT = (
    "LibreOffice AI Copilot v3.7.0 (by 2BigDev)\n"
    "=========================================\n\n"
    "WHAT'S NEW IN v3.7.0:\n"
    "• First-Install & Post-Update Release Notes: Shows automatically once on first install or after every update.\n"
    "• Copilot Theme Tab: 1-click unified theming for BOTH Copilot and LibreOffice 26.8+ (Appearance, Icons & ColorSchemes), plus built-in & AI-generated themes.\n"
    "• Same-Window Proposals: 'Grant Permission & Apply' inserts titles, headings, lists & tables directly into your active Writer document.\n"
    "• Non-Freezing Loaders: Animated progress bar & live thinking spinner.\n"
    "• Edit & Retry: Edit or re-run your last prompt right under your message bubble.\n\n"
    "HOW TO USE THIS EXTENSION:\n"
    "1. Open the Sidebar (Ctrl+F5) and click the 'AI Copilot' or 'Copilot Theme' icon.\n"
    "2. Sign in or create an account when prompted (stored securely as JWT).\n"
    "3. Type a prompt (or click '+ Proposal' / 'Dark LO' / 'Proofread') and press '↑ Send'.\n"
    "4. Review the AI proposal and click '✓ Grant Permission & Apply' to apply it safely."
)

DEFAULT_THEMES = [
    {
        "name": "Obsidian Midnight",
        "description": "Antigravity-inspired deep obsidian dark workspace with electric blue accents",
        "bg_primary": "#0B0C0E",
        "bg_surface": "#18191D",
        "border_color": "#27282E",
        "text_primary": "#ECEEF2",
        "text_muted": "#8B8F99",
        "primary_color": "#3B82F6",
        "accent_color": "#22C55E",
        "symbol_style": "colibre_dark",
        "color_scheme": "LibreOffice Dark",
        "source": "Default",
    },
    {
        "name": "Nordic Slate",
        "description": "Cool slate dark theme with crisp cyan highlights",
        "bg_primary": "#111827",
        "bg_surface": "#1F2937",
        "border_color": "#374151",
        "text_primary": "#F3F4F6",
        "text_muted": "#9CA3AF",
        "primary_color": "#06B6D4",
        "accent_color": "#10B981",
        "symbol_style": "breeze_dark",
        "color_scheme": "LibreOffice Dark",
        "source": "Default",
    },
    {
        "name": "Academic Paper",
        "description": "Clean warm paper light theme ideal for long-form Writer documents",
        "bg_primary": "#FAF8F5",
        "bg_surface": "#FFFFFF",
        "border_color": "#E5E0D8",
        "text_primary": "#1F2937",
        "text_muted": "#6B7280",
        "primary_color": "#1E3A8A",
        "accent_color": "#0EA5E9",
        "symbol_style": "colibre",
        "color_scheme": "LibreOffice",
        "source": "Default",
    },
    {
        "name": "Emerald Forest",
        "description": "Deep forest dark theme with emerald green accents",
        "bg_primary": "#07130F",
        "bg_surface": "#0F241D",
        "border_color": "#1D3B30",
        "text_primary": "#ECFDF5",
        "text_muted": "#6EE7B7",
        "primary_color": "#10B981",
        "accent_color": "#34D399",
        "symbol_style": "breeze_dark",
        "color_scheme": "LibreOffice Dark",
        "source": "Default",
    },
    {
        "name": "Sunset Amber",
        "description": "Warm daylight studio theme with crisp amber & terracotta accents",
        "bg_primary": "#FFFBEB",
        "bg_surface": "#FFFFFF",
        "border_color": "#FDE68A",
        "text_primary": "#1C1917",
        "text_muted": "#78716C",
        "primary_color": "#D97706",
        "accent_color": "#EA580C",
        "symbol_style": "sukapura",
        "color_scheme": "LibreOffice",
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
    "api_url": "http://127.0.0.1:8000",
    "email": "",
    "jwt_token": "",
    "plan_tier": "free",
    "ollama_url": "http://localhost:11434",
    "ollama_model": "llama3.2:1b",
    "languagetool_url": "http://localhost:8081",
    "active_theme": None,
    "custom_themes": [],
    "last_seen_version": "",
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


def _http_json(url, payload=None, method="POST", token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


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
        pv = PropertyValue()
        pv.Name = "nodepath"
        pv.Value = "/org.openoffice.Office.Common/Misc"
        acc = cfg_prov.createInstanceWithArguments("com.sun.star.configuration.ConfigurationUpdateAccess", (pv,))
        try:
            acc.setPropertyValue("SymbolStyle", str(symbol))
        except Exception:
            acc.setPropertyValue("SymbolStyle", "colibre_dark" if is_dark else "colibre")
        acc.commitChanges()

    try:
        pv_app = PropertyValue()
        pv_app.Name = "nodepath"
        pv_app.Value = "/org.openoffice.Office.Common/Appearance"
        acc_app = cfg_prov.createInstanceWithArguments("com.sun.star.configuration.ConfigurationUpdateAccess", (pv_app,))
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
            for node_name, col_val in (("AppBackground", bg_pri), ("DocColor", bg_surf), ("FontColor", txt_pri)):
                if sc.hasByName(node_name):
                    sc.getByName(node_name).setPropertyValue("Color", int(col_val))
        acc2.commitChanges()
    except Exception:
        pass


def _reset_libreoffice_default(ctx):
    """Revert LibreOffice Appearance, SymbolStyle, and ColorScheme to System/Default."""
    smgr = ctx.ServiceManager
    cfg_prov = smgr.createInstanceWithContext("com.sun.star.configuration.ConfigurationProvider", ctx)
    for nodepath, props in (
        ("/org.openoffice.Office.Common/Misc", {"SymbolStyle": "colibre"}),
        ("/org.openoffice.Office.Common/Appearance", {"ApplicationAppearance": 0, "UseOnlyWhiteDocBackground": True}),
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
    cfg = _load_cfg()
    cfg["active_theme"] = None
    _save_cfg(cfg)
    for cb in list(_THEME_LISTENERS):
        try:
            cb(DEFAULT_THEMES[0])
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


def _maybe_show_release_notes(ctx, frame):
    """Show release notes ONLY on first-ever install or after an extension update."""
    cfg = _load_cfg()
    prev = str(cfg.get("last_seen_version") or "").strip()
    if prev == EXTENSION_VERSION:
        return
    cfg["last_seen_version"] = EXTENSION_VERSION
    _save_cfg(cfg)
    _show_release_notes_dialog(ctx, frame, is_first_install=(not prev))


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
        dlg_model.Width = 230
        dlg_model.Height = 165
        dlg_model.Title = "AI Copilot Settings & Account (2BigDev)"

        _add_ctrl(dlg_model, "FixedText", "lblAcct", 8, 8, 214, 12, {"Label": f"Account: {cfg['email'] or 'Not signed in'} ({cfg.get('plan_tier', 'free')})"})
        _add_ctrl(dlg_model, "FixedText", "lbl_api", 8, 26, 66, 12, {"Label": "API URL:"})
        _add_ctrl(dlg_model, "Edit", "ed_api", 76, 24, 144, 14, {"Text": cfg["api_url"]})
        _add_ctrl(dlg_model, "FixedText", "lbl_mod", 8, 48, 66, 12, {"Label": "AI Model:"})
        sel_idx = SUPPORTED_MODELS.index(cfg["ollama_model"]) if cfg["ollama_model"] in SUPPORTED_MODELS else 0
        _add_ctrl(dlg_model, "ListBox", "ed_mod", 76, 46, 144, 14, {"Dropdown": True, "StringItemList": SUPPORTED_MODELS, "SelectedItems": (sel_idx,)})
        _add_ctrl(dlg_model, "FixedText", "lbl_ol", 8, 70, 66, 12, {"Label": "Ollama URL:"})
        _add_ctrl(dlg_model, "Edit", "ed_ol", 76, 68, 144, 14, {"Text": cfg["ollama_url"]})
        _add_ctrl(dlg_model, "FixedText", "lbl_lt", 8, 92, 66, 12, {"Label": "LanguageTool:"})
        _add_ctrl(dlg_model, "Edit", "ed_lt", 76, 90, 144, 14, {"Text": cfg["languagetool_url"]})

        _add_ctrl(dlg_model, "Button", "btnAuth", 8, 134, 96, 16, {"Label": "Switch / Sign In"})
        _add_ctrl(dlg_model, "Button", "btnSave", 148, 134, 72, 16, {"Label": "Save", "DefaultButton": True})

        dlg = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialog", self.ctx)
        dlg.setModel(dlg_model)
        toolkit = smgr.createInstanceWithContext("com.sun.star.awt.Toolkit", self.ctx)
        dlg.createPeer(toolkit, self.frame.getContainerWindow() if self.frame else None)

        def on_save():
            cfg["api_url"] = dlg.getControl("ed_api").getText().strip()
            cfg["ollama_model"] = dlg.getControl("ed_mod").getSelectedItem() or cfg["ollama_model"]
            cfg["ollama_url"] = dlg.getControl("ed_ol").getText().strip()
            cfg["languagetool_url"] = dlg.getControl("ed_lt").getText().strip()
            _save_cfg(cfg)
            if cfg.get("jwt_token"):
                try:
                    _http_json(
                        f"{cfg['api_url'].rstrip('/')}/api/v1/copilot/settings",
                        {"ollama_model": cfg["ollama_model"], "ollama_url": cfg["ollama_url"], "languagetool_url": cfg["languagetool_url"]},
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
        acct_txt = cfg["email"] if cfg.get("jwt_token") else "Sign in required"
        lbl_status = make_ctrl("FixedText", "lblStatus", 8, 8, w - 16, 18, {"Label": f"✦ {cfg['ollama_model']} • {acct_txt}", "TextColor": 0xECEEF2})
        cmb_mode = make_ctrl("ListBox", "cmbMode", 8, 30, 120, 24, {"Dropdown": True, "StringItemList": ("auto", "edit_doc", "app_theme", "generate_doc", "create_theme", "chat"), "SelectedItems": (0,), "BackgroundColor": 0x18191D, "TextColor": 0xECEEF2})
        btn_hist = make_ctrl("Button", "btnHist", 134, 30, 68, 24, {"Label": "History", "BackgroundColor": 0x1E1F24, "TextColor": 0xECEEF2})
        btn_cfg = make_ctrl("Button", "btnCfg", 208, 30, 68, 24, {"Label": "Settings", "BackgroundColor": 0x1E1F24, "TextColor": 0xECEEF2})

        btn_doc = make_ctrl("Button", "btnChipDoc", 8, 60, 86, 24, {"Label": "+ Proposal", "BackgroundColor": 0x18191D, "TextColor": 0x93C5FD})
        btn_theme = make_ctrl("Button", "btnChipTheme", 100, 60, 84, 24, {"Label": "Dark LO", "BackgroundColor": 0x18191D, "TextColor": 0x93C5FD})
        btn_proof = make_ctrl("Button", "btnChipProof", 190, 60, 86, 24, {"Label": "Proofread", "BackgroundColor": 0x18191D, "TextColor": 0x93C5FD})

        self._bubbles = []
        self._bubble_idx = 0
        self._active_theme = dict(DEFAULT_THEMES[0])
        if isinstance(cfg.get("active_theme"), dict):
            self._active_theme.update(cfg["active_theme"])

        btn_edit = make_ctrl("Button", "btnEdit", 8, 92, 52, 20, {"Label": "✎ Edit", "Enabled": False, "BackgroundColor": 0x1E1F24, "TextColor": 0xECEEF2})
        btn_retry = make_ctrl("Button", "btnRetry", 64, 92, 56, 20, {"Label": "↻ Retry", "Enabled": False, "BackgroundColor": 0x1E1F24, "TextColor": 0xECEEF2})
        btn_edit.setVisible(False)
        btn_retry.setVisible(False)

        def _layout_bubbles():
            cur_ps = cont.getPosSize()
            cw = max(240, cur_ps.Width or w)
            ch = max(380, cur_ps.Height or h)
            top_y, bot_y = 92, ch - 134
            avail_h = max(120, bot_y - top_y)
            visible, used_h = [], 0
            seen_user = False
            for item in reversed(self._bubbles):
                _, is_u, _, bh = item
                extra = 20 if (is_u and not seen_user) else 0
                if used_h + bh + 8 + extra <= avail_h or not visible:
                    visible.append(item)
                    used_h += bh + 8 + extra
                    if is_u:
                        seen_user = True
                else:
                    item[0].setVisible(False)
            visible.reverse()
            last_user_idx = max((i for i, it in enumerate(visible) if it[1]), default=-1)
            y = top_y
            for i, (b_ctrl, is_user, _, bh) in enumerate(visible):
                bw = int((cw - 16) * 0.78) if is_user else int((cw - 16) * 0.90)
                bx = (cw - 8 - bw) if is_user else 8
                b_ctrl.setPosSize(bx, y, bw, bh, 15)
                b_ctrl.setVisible(True)
                if i == last_user_idx:
                    btn_edit.setPosSize(bx + bw - 112, y + bh + 3, 52, 20, 15)
                    btn_retry.setPosSize(bx + bw - 56, y + bh + 3, 56, 20, 15)
                    btn_edit.setVisible(True)
                    btn_retry.setVisible(True)
                    y += bh + 28
                else:
                    y += bh + 8
            if last_user_idx == -1:
                btn_edit.setVisible(False)
                btn_retry.setVisible(False)

        def _add_bubble(role, text):
            cur_ps = cont.getPosSize()
            cw = max(240, cur_ps.Width or w)
            is_user = role == "user"
            bw = int((cw - 16) * 0.78) if is_user else int((cw - 16) * 0.90)
            chars_per_line = max(22, int(bw / 7))
            lines_cnt = sum(max(1, (len(ln) + chars_per_line - 1) // chars_per_line) for ln in (text.splitlines() or [""]))
            bh = max(34, min(170, lines_cnt * 16 + 14))
            b_ctrl = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlEdit", ctx)
            b_model = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlEditModel", ctx)
            b_model.MultiLine = True
            b_model.ReadOnly = True
            b_model.Border = 2
            t = self._active_theme
            pri_c = _hex_to_int(t.get("primary_color"), 0x172554)
            b_model.BackgroundColor = pri_c if is_user else _hex_to_int(t.get("bg_surface"), 0x18191D)
            b_model.TextColor = _contrast_fg(pri_c) if is_user else _hex_to_int(t.get("text_primary"), 0xECEEF2)
            b_model.Text = text
            b_ctrl.setModel(b_model)
            self._bubble_idx += 1
            cont.addControl(f"bubble_{self._bubble_idx}", b_ctrl)
            self._bubbles.append((b_ctrl, is_user, text, bh))
            _layout_bubbles()
            return len(self._bubbles) - 1

        def _update_bubble(idx, new_text):
            if idx < 0 or idx >= len(self._bubbles):
                return
            b_ctrl, is_user, _, _ = self._bubbles[idx]
            cur_ps = cont.getPosSize()
            cw = max(240, cur_ps.Width or w)
            bw = int((cw - 16) * 0.78) if is_user else int((cw - 16) * 0.90)
            chars_per_line = max(22, int(bw / 7))
            lines_cnt = sum(max(1, (len(ln) + chars_per_line - 1) // chars_per_line) for ln in (new_text.splitlines() or [""]))
            bh = max(34, min(170, lines_cnt * 16 + 14))
            b_ctrl.getModel().Text = new_text
            self._bubbles[idx] = (b_ctrl, is_user, new_text, bh)
            _layout_bubbles()

        _add_bubble("assistant", "✦ LibreOffice AI Copilot by 2BigDev\nMax Security • Account Auth • Human Approval\nAsk to edit Writer/Calc/Impress or change LibreOffice's whole theme.")

        prg_load = make_ctrl("ProgressBar", "prgLoad", 8, h - 130, w - 16, 4, {"ProgressValueMin": 0, "ProgressValueMax": 100, "ProgressValue": 0})
        prg_load.setVisible(False)
        btn_approve = make_ctrl("Button", "btnApprove", 8, h - 124, 184, 28, {"Label": "✓ Grant Permission & Apply", "Enabled": False, "BackgroundColor": 0x166534, "TextColor": 0xFFFFFF})
        btn_reject = make_ctrl("Button", "btnReject", 198, h - 124, 78, 28, {"Label": "Dismiss", "Enabled": False, "BackgroundColor": 0x1E1F24, "TextColor": 0xECEEF2})
        txt_in = make_ctrl("Edit", "txtInput", 8, h - 88, w - 92, 68, {"MultiLine": True, "Border": 2, "BackgroundColor": 0x18191D, "TextColor": 0xECEEF2, "Text": ""})
        btn_send = make_ctrl("Button", "btnSend", w - 78, h - 88, 70, 68, {"Label": "↑ Send", "DefaultButton": True, "BackgroundColor": 0xFFFFFF, "TextColor": 0x0B0C0E})

        def on_resize(nw, nh):
            nw, nh = max(260, nw), max(380, nh)
            cont.setPosSize(0, 0, nw, nh, 15)
            prg_load.setPosSize(8, nh - 130, nw - 16, 4, 15)
            w_app = max(140, nw - 102)
            btn_approve.setPosSize(8, nh - 124, w_app, 28, 15)
            btn_reject.setPosSize(14 + w_app, nh - 124, 78, 28, 15)
            txt_in.setPosSize(8, nh - 88, nw - 92, 68, 15)
            btn_send.setPosSize(nw - 78, nh - 88, 70, 68, 15)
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
            btn_hist.getModel().BackgroundColor = border_c
            btn_hist.getModel().TextColor = txt_pri
            btn_cfg.getModel().BackgroundColor = border_c
            btn_cfg.getModel().TextColor = txt_pri
            for chip in (btn_doc, btn_theme, btn_proof):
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
            for b_ctrl, is_user, _, _ in self._bubbles:
                bm = b_ctrl.getModel()
                bm.BackgroundColor = pri_c if is_user else bg_surf
                bm.TextColor = _contrast_fg(pri_c) if is_user else txt_pri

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
            lbl_status.setText(f"✦ {c['ollama_model']} • {c['email']}")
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

                    res = _http_json(f"{c['api_url'].rstrip('/')}/api/v1/copilot/chat", {"message": msg, "mode": mode}, method="POST", token=tok)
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
                        btn_send.setLabel("↑ Send")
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
                    doc_res = _http_json(f"{base}/api/v1/copilot/documents/build", self._last_plan, method="POST", token=tok)
                    file_path = doc_res["versions"][0]["file_path"]
                    ctrl = frame.getController() if frame else None
                    active_doc = ctrl.getModel() if ctrl else None
                    if active_doc and active_doc.supportsService("com.sun.star.text.TextDocument"):
                        _insert_plan_into_active_writer(active_doc, self._last_plan)
                        _add_bubble("assistant", f"✓ Inserted '{doc_res['title']}' into this window!")
                    else:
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
            tok = _ensure_token(ctx, frame)
            if not tok:
                return
            c = _load_cfg()
            try:
                msgs = _http_json(f"{c['api_url'].rstrip('/')}/api/v1/copilot/history", method="GET", token=tok)
                for m in msgs[-6:]:
                    _add_bubble("user" if m["role"] == "user" else "assistant", m["content"])
            except Exception as exc:
                _add_bubble("assistant", f"⚠ HISTORY ERROR: {exc}")

        def on_cfg():
            h_obj = CopilotHandler(ctx)
            h_obj.frame = frame
            h_obj._open_settings_dialog()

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

        btn_send.addActionListener(_ClickListener(lambda: on_send()))
        btn_approve.addActionListener(_ClickListener(on_approve))
        btn_reject.addActionListener(_ClickListener(on_reject))
        btn_edit.addActionListener(_ClickListener(on_edit))
        btn_retry.addActionListener(_ClickListener(on_retry))
        btn_hist.addActionListener(_ClickListener(on_history))
        btn_cfg.addActionListener(_ClickListener(on_cfg))
        btn_doc.addActionListener(_ClickListener(lambda: txt_in.setText("Create a 1-page project proposal with a budget table")))
        btn_theme.addActionListener(_ClickListener(lambda: txt_in.setText("Switch LibreOffice to LibreOffice Dark theme with colibre_dark icons")))
        btn_proof.addActionListener(_ClickListener(on_proof))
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
            _apply_theme_panel_colors(DEFAULT_THEMES[0])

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
