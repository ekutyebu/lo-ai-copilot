"""LibreOffice AI Copilot UNO Extension v3.0.0 by 2BigDev.
- Mandatory account auth (JWT only on disk, no plaintext passwords) + subscription quota display
- Whole-LibreOffice app theme controller (SymbolStyle + ColorScheme via ConfigurationProvider)
- Multi-app worker (Writer, Calc, Impress) gated by human permission & formula/macro security
- Multi-model selector (llama3.2:1b/3b, qwen2.5:3b/7b, mistral, gemma2:2b)
"""
import json
import pathlib
import re
import urllib.error
import urllib.parse
import urllib.request

import uno
import unohelper
from com.sun.star.awt import MessageBoxButtons as MSG_BUTTONS
from com.sun.star.awt import XActionListener, XWindowListener
from com.sun.star.awt.MessageBoxType import INFOBOX, QUERYBOX, WARNINGBOX
from com.sun.star.beans import PropertyValue
from com.sun.star.frame import XDispatch, XDispatchProvider
from com.sun.star.lang import XInitialization, XServiceInfo
from com.sun.star.ui import LayoutSize, XSidebarPanel, XToolPanel, XUIElement, XUIElementFactory
from com.sun.star.ui.UIElementType import TOOLPANEL

IMPLEMENTATION_NAME = "org.group11.loaicopilot.CopilotHandler"
SERVICES = ("com.sun.star.frame.ProtocolHandler",)
SIDEBAR_FACTORY_NAME = "org.group11.loaicopilot.SidebarFactory"
SIDEBAR_FACTORY_SERVICES = ("com.sun.star.ui.UIElementFactory",)
CONFIG_FILE = pathlib.Path.home() / ".lo_ai_copilot_config.json"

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


def _apply_libreoffice_app_theme(ctx, spec):
    """Apply whole-LibreOffice icon theme & color scheme via ConfigurationProvider."""
    smgr = ctx.ServiceManager
    cfg_prov = smgr.createInstanceWithContext("com.sun.star.configuration.ConfigurationProvider", ctx)
    symbol = spec.get("symbol_style")
    scheme = spec.get("color_scheme")

    if symbol:
        pv = PropertyValue()
        pv.Name = "nodepath"
        pv.Value = "/org.openoffice.Office.Common/Misc"
        acc = cfg_prov.createInstanceWithArguments("com.sun.star.configuration.ConfigurationUpdateAccess", (pv,))
        acc.setPropertyValue("SymbolStyle", str(symbol))
        acc.commitChanges()

    if scheme:
        pv2 = PropertyValue()
        pv2.Name = "nodepath"
        pv2.Value = "/org.openoffice.Office.UI/ColorScheme"
        acc2 = cfg_prov.createInstanceWithArguments("com.sun.star.configuration.ConfigurationUpdateAccess", (pv2,))
        acc2.setPropertyValue("CurrentColorScheme", str(scheme))
        acc2.commitChanges()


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
        if url.Path == "settings":
            self._open_settings_dialog()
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

        def _layout_bubbles():
            cur_ps = cont.getPosSize()
            cw = max(240, cur_ps.Width or w)
            ch = max(380, cur_ps.Height or h)
            top_y, bot_y = 92, ch - 130
            avail_h = max(120, bot_y - top_y)
            visible, used_h = [], 0
            for item in reversed(self._bubbles):
                _, _, _, bh = item
                if used_h + bh + 8 <= avail_h or not visible:
                    visible.append(item)
                    used_h += bh + 8
                else:
                    item[0].setVisible(False)
            visible.reverse()
            y = top_y
            for b_ctrl, is_user, _, bh in visible:
                bw = int((cw - 16) * 0.78) if is_user else int((cw - 16) * 0.90)
                bx = (cw - 8 - bw) if is_user else 8
                b_ctrl.setPosSize(bx, y, bw, bh, 15)
                b_ctrl.setVisible(True)
                y += bh + 8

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
            b_model.Border = 1
            b_model.BackgroundColor = 0x172554 if is_user else 0x18191D
            b_model.TextColor = 0xEFF6FF if is_user else 0xECEEF2
            b_model.Text = text
            b_ctrl.setModel(b_model)
            self._bubble_idx += 1
            cont.addControl(f"bubble_{self._bubble_idx}", b_ctrl)
            self._bubbles.append((b_ctrl, is_user, text, bh))
            _layout_bubbles()

        _add_bubble("assistant", "✦ LibreOffice AI Copilot by 2BigDev\nMax Security • Account Auth • Human Approval\nAsk to edit Writer/Calc/Impress or change LibreOffice's whole theme.")

        btn_approve = make_ctrl("Button", "btnApprove", 8, h - 124, 184, 28, {"Label": "✓ Grant Permission & Apply", "Enabled": False, "BackgroundColor": 0x166534, "TextColor": 0xFFFFFF})
        btn_reject = make_ctrl("Button", "btnReject", 198, h - 124, 78, 28, {"Label": "Dismiss", "Enabled": False, "BackgroundColor": 0x1E1F24, "TextColor": 0xECEEF2})
        txt_in = make_ctrl("Edit", "txtInput", 8, h - 88, w - 92, 68, {"MultiLine": True, "BackgroundColor": 0x18191D, "TextColor": 0xECEEF2, "Text": ""})
        btn_send = make_ctrl("Button", "btnSend", w - 78, h - 88, 70, 68, {"Label": "↑ Send", "DefaultButton": True, "BackgroundColor": 0xFFFFFF, "TextColor": 0x0B0C0E})

        def on_resize(nw, nh):
            nw, nh = max(260, nw), max(380, nh)
            cont.setPosSize(0, 0, nw, nh, 15)
            btn_approve.setPosSize(8, nh - 124, 184, 28, 15)
            btn_reject.setPosSize(198, nh - 124, 78, 28, 15)
            txt_in.setPosSize(8, nh - 88, nw - 92, 68, 15)
            btn_send.setPosSize(nw - 78, nh - 88, 70, 68, 15)
            _layout_bubbles()

        parent_win.addWindowListener(_ResizeListener(on_resize))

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

        def on_send():
            msg = txt_in.getText().strip()
            if not msg:
                return
            if DANGEROUS_PROMPT_RE.search(msg):
                _add_bubble("assistant", "🛡 Blocked by Max Security Policy: shell commands, private paths, and macros are forbidden.")
                return
            tok = _ensure_token(ctx, frame)
            if not tok:
                _add_bubble("assistant", "⚠ Account sign-in is required to use AI Copilot.")
                return
            txt_in.setText("")
            c = _load_cfg()
            lbl_status.setText(f"✦ {c['ollama_model']} • {c['email']}")
            mode = cmb_mode.getSelectedItem() or "auto"
            _add_bubble("user", msg)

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
                    _add_bubble("assistant", f"✦ Whole-LibreOffice Theme Proposal:\nIcons: {app_theme['symbol_style']} | Scheme: {app_theme['color_scheme']}\n{app_theme['summary']}\nClick '✓ Grant Permission & Apply'.")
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
                    _add_bubble("assistant", f"✦ Proposed Edit ({edit_plan.get('action')}):\n{edit_plan.get('summary')}\nClick '✓ Grant Permission & Apply'.")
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
                _add_bubble("assistant", "\n".join(lines))
                set_pending(plan=plan, theme=theme, edit_plan=edit_plan)
            except urllib.error.HTTPError as he:
                body = he.read().decode("utf-8", errors="ignore")
                _add_bubble("assistant", f"⚠ Server ({he.code}): {body[:140]}")
            except Exception as exc:
                _add_bubble("assistant", f"⚠ ERROR: {exc}")

        def on_approve():
            c = _load_cfg()
            try:
                tok = _ensure_token(ctx, frame)
                base = c["api_url"].rstrip("/")
                if self._last_app_theme:
                    _apply_libreoffice_app_theme(ctx, self._last_app_theme)
                    _add_bubble("assistant", f"✓ Updated LibreOffice theme: {self._last_app_theme['symbol_style']} / {self._last_app_theme['color_scheme']}")
                    set_pending()
                elif self._last_edit_plan:
                    _apply_edit_to_active_doc(self._last_edit_plan)
                    _add_bubble("assistant", f"✓ Applied edit: {self._last_edit_plan.get('summary')}")
                    set_pending()
                elif self._last_plan:
                    doc_res = _http_json(f"{base}/api/v1/copilot/documents/build", self._last_plan, method="POST", token=tok)
                    file_path = doc_res["versions"][0]["file_path"]
                    _add_bubble("assistant", f"✓ Built '{doc_res['title']}' (v1.odt)")
                    set_pending()
                    desktop = smgr.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
                    desktop.loadComponentFromURL(uno.systemPathToFileUrl(file_path), "_blank", 0, ())
                elif self._last_theme:
                    t_res = _http_json(f"{base}/api/v1/copilot/themes/save", self._last_theme, method="POST", token=tok)
                    _apply_libreoffice_app_theme(ctx, self._last_theme)
                    try:
                        bg = int(str(self._last_theme.get("bg_primary", "#0B0C0E")).lstrip("#"), 16)
                        cont_model.BackgroundColor = bg
                    except Exception:
                        pass
                    _add_bubble("assistant", f"✓ Applied Theme Studio '{t_res['name']}' to LibreOffice & Sidebar")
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

        btn_send.addActionListener(_ClickListener(on_send))
        btn_approve.addActionListener(_ClickListener(on_approve))
        btn_reject.addActionListener(_ClickListener(on_reject))
        btn_hist.addActionListener(_ClickListener(on_history))
        btn_cfg.addActionListener(_ClickListener(on_cfg))
        btn_doc.addActionListener(_ClickListener(lambda: txt_in.setText("Create a 1-page project proposal with a budget table")))
        btn_theme.addActionListener(_ClickListener(lambda: txt_in.setText("Switch LibreOffice to LibreOffice Dark theme with colibre_dark icons")))
        btn_proof.addActionListener(_ClickListener(on_proof))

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


g_ImplementationHelper = unohelper.ImplementationHelper()
g_ImplementationHelper.addImplementation(CopilotHandler, IMPLEMENTATION_NAME, SERVICES)
g_ImplementationHelper.addImplementation(CopilotSidebarFactory, SIDEBAR_FACTORY_NAME, SIDEBAR_FACTORY_SERVICES)
