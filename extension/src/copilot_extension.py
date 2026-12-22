"""LibreOffice AI Copilot UNO Extension v2.0 (cross-platform, stdlib-only HTTP client)."""
import json
import pathlib
import urllib.error
import urllib.parse
import urllib.request

import uno
import unohelper
from com.sun.star.awt import MessageBoxButtons as MSG_BUTTONS
from com.sun.star.awt import XActionListener, XWindowListener
from com.sun.star.awt.MessageBoxType import INFOBOX, QUERYBOX, WARNINGBOX
from com.sun.star.frame import XDispatch, XDispatchProvider
from com.sun.star.lang import XInitialization, XServiceInfo
from com.sun.star.ui import LayoutSize, XSidebarPanel, XToolPanel, XUIElement, XUIElementFactory
from com.sun.star.ui.UIElementType import TOOLPANEL

IMPLEMENTATION_NAME = "org.group11.loaicopilot.CopilotHandler"
SERVICES = ("com.sun.star.frame.ProtocolHandler",)
SIDEBAR_FACTORY_NAME = "org.group11.loaicopilot.SidebarFactory"
SIDEBAR_FACTORY_SERVICES = ("com.sun.star.ui.UIElementFactory",)
CONFIG_FILE = pathlib.Path.home() / ".lo_ai_copilot_config.json"

DEFAULT_CONFIG = {
    "api_url": "http://127.0.0.1:8000",
    "email": "editor@copilot.local",
    "password": "EditorPass123!",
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
            return merged
        except Exception:
            pass
    return dict(DEFAULT_CONFIG)


def _save_cfg(cfg):
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")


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


def _login_token(cfg):
    base = cfg["api_url"].rstrip("/")
    res = _http_json(
        f"{base}/api/v1/auth/login",
        {"email": cfg["email"], "password": cfg["password"]},
        method="POST",
    )
    return res["access_token"]


class _ClickListener(unohelper.Base, XActionListener):
    def __init__(self, fn):
        self.fn = fn

    def actionPerformed(self, ev):
        self.fn()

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


class CopilotHandler(unohelper.Base, XServiceInfo, XInitialization, XDispatchProvider, XDispatch):
    def __init__(self, ctx):
        self.ctx = ctx
        self.frame = None
        self._last_plan = None
        self._last_theme = None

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
                _msgbox(
                    self.ctx,
                    self.frame,
                    "AI Copilot Sidebar",
                    "Open the Sidebar (Ctrl+F5) and click the 'AI Copilot' tab on the right edge.",
                )
                return
            except Exception as exc:
                _msgbox(
                    self.ctx,
                    self.frame,
                    "AI Copilot Sidebar",
                    f"Press Ctrl+F5 to show the LibreOffice Sidebar and select 'AI Copilot'.\n({exc})",
                    WARNINGBOX,
                )
                return
        if url.Path == "settings":
            self._open_settings_dialog()
            return

        controller = self.frame.getController()
        doc = controller.getModel() if controller else None
        if not doc or not doc.supportsService("com.sun.star.text.TextDocument"):
            _msgbox(self.ctx, self.frame, "AI Copilot", "Open a Writer document first.", WARNINGBOX)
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

    def _open_chat_dialog(self):
        cfg = _load_cfg()
        smgr = self.ctx.ServiceManager
        dlg_model = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialogModel", self.ctx)
        dlg_w, dlg_h = 264, 248
        dlg_model.Width = dlg_w
        dlg_model.Height = dlg_h
        dlg_model.Title = "AI Copilot — LibreOffice Agent"
        dlg_model.BackgroundColor = 0xF5F6F8  # LibreOffice-native light neutral surface

        # Top status & mode bar (Antigravity-style compact header)
        _add_ctrl(
            dlg_model,
            "FixedText",
            "lblStatus",
            8,
            6,
            156,
            11,
            {"Label": f"● Local ({cfg['ollama_model']}) • Human Approval", "TextColor": 0x1B6AC9},
        )
        _add_ctrl(dlg_model, "Button", "btnHist", 168, 4, 42, 13, {"Label": "History"})
        _add_ctrl(dlg_model, "Button", "btnCfg", 214, 4, 42, 13, {"Label": "Settings"})

        # Mode + Quick Action Chips (Antigravity-style)
        _add_ctrl(
            dlg_model,
            "ListBox",
            "cmbMode",
            8,
            20,
            72,
            13,
            {"Dropdown": True, "StringItemList": ("auto", "generate_doc", "create_theme", "chat"), "SelectedItems": (0,)},
        )
        _add_ctrl(dlg_model, "Button", "btnChipDoc", 84, 20, 56, 13, {"Label": "+ Proposal"})
        _add_ctrl(dlg_model, "Button", "btnChipTheme", 144, 20, 54, 13, {"Label": "+ Theme"})
        _add_ctrl(dlg_model, "Button", "btnChipProof", 202, 20, 54, 13, {"Label": "Proofread"})

        # Structured conversation + plan/steps area
        _add_ctrl(
            dlg_model,
            "Edit",
            "txtLog",
            8,
            38,
            248,
            142,
            {
                "MultiLine": True,
                "ReadOnly": True,
                "VScroll": True,
                "BackgroundColor": 0xFFFFFF,
                "Text": (
                    "AI Copilot (Local-First)\n"
                    "----------------------------------------\n"
                    "Describe a document, theme, or edit.\n"
                    "  [1] Plan / Propose  ->  [2] Your Review  ->  [3] UNO Apply\n\n"
                    "Try '+ Proposal' or '+ Theme' above to start."
                ),
            },
        )

        # Approval & action bar
        _add_ctrl(
            dlg_model,
            "Button",
            "btnApprove",
            8,
            184,
            140,
            15,
            {"Label": "✓ Approve & Execute Plan", "Enabled": False, "BackgroundColor": 0x18A303, "TextColor": 0xFFFFFF},
        )
        _add_ctrl(dlg_model, "Button", "btnClear", 152, 184, 50, 15, {"Label": "Clear"})
        _add_ctrl(dlg_model, "Button", "btnReject", 206, 184, 50, 15, {"Label": "Dismiss", "Enabled": False})

        # Bottom composer
        _add_ctrl(
            dlg_model,
            "Edit",
            "txtInput",
            8,
            204,
            198,
            34,
            {"MultiLine": True, "BackgroundColor": 0xFFFFFF, "Text": ""},
        )
        _add_ctrl(
            dlg_model,
            "Button",
            "btnSend",
            210,
            204,
            46,
            34,
            {"Label": "Ask ▸", "DefaultButton": True, "BackgroundColor": 0x1B6AC9, "TextColor": 0xFFFFFF},
        )

        dlg = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialog", self.ctx)
        dlg.setModel(dlg_model)
        toolkit = smgr.createInstanceWithContext("com.sun.star.awt.Toolkit", self.ctx)
        dlg.createPeer(toolkit, self.frame.getContainerWindow())

        # Anchor bottom-right inside Writer container window
        try:
            win_rect = self.frame.getContainerWindow().getPosSize()
            dlg_rect = dlg.getPosSize()
            px = max(12, win_rect.Width - dlg_rect.Width - 24)
            py = max(40, win_rect.Height - dlg_rect.Height - 48)
            dlg.setPosSize(px, py, dlg_rect.Width, dlg_rect.Height, 3)
        except Exception:
            pass

        txt_log = dlg.getControl("txtLog")
        txt_in = dlg.getControl("txtInput")
        cmb_mode = dlg.getControl("cmbMode")
        btn_approve = dlg.getControl("btnApprove")
        btn_reject = dlg.getControl("btnReject")

        def append_block(block):
            cur = txt_log.getText()
            txt_log.setText((cur + "\n\n" + block).strip())

        def set_pending(plan, theme):
            self._last_plan = plan
            self._last_theme = theme
            has_pending = bool(plan or theme)
            btn_approve.setEnable(has_pending)
            btn_reject.setEnable(has_pending)

        def on_send():
            msg = txt_in.getText().strip()
            if not msg:
                return
            txt_in.setText("")
            mode = cmb_mode.getSelectedItem() or "auto"
            append_block(f"▶ YOU ({mode})\n{msg}")
            try:
                tok = _login_token(cfg)
                res = _http_json(
                    f"{cfg['api_url'].rstrip('/')}/api/v1/copilot/chat",
                    {"message": msg, "mode": mode},
                    method="POST",
                    token=tok,
                )
                extra = res.get("payload_json") or {}
                plan = extra.get("plan")
                theme = extra.get("theme")
                lines = [f"✦ COPILOT\n{res['content']}"]
                if plan:
                    lines.append("Steps / Blocks:")
                    for idx, b in enumerate(plan.get("blocks", [])[:6], 1):
                        label = b.get("text") or f"{b.get('type')} ({len(b.get('rows', b.get('items', [])))} items)"
                        lines.append(f"  {idx}. [{b.get('type')}] {label[:48]}")
                    lines.append("-> Click '✓ Approve & Execute Plan' to build.")
                elif theme:
                    lines.append(
                        f"Theme Spec: {theme.get('primary_color')} / {theme.get('accent_color')} | "
                        f"{theme.get('heading_font')} ({theme.get('heading_size_pt')}pt)"
                    )
                    lines.append("-> Click '✓ Approve & Execute Plan' to save.")
                append_block("\n".join(lines))
                set_pending(plan, theme)
            except Exception as exc:
                append_block(f"⚠ ERROR\n{exc}")

        def on_approve():
            try:
                tok = _login_token(cfg)
                base = cfg["api_url"].rstrip("/")
                if self._last_plan:
                    doc_res = _http_json(f"{base}/api/v1/copilot/documents/build", self._last_plan, method="POST", token=tok)
                    file_path = doc_res["versions"][0]["file_path"]
                    append_block(f"✓ EXECUTED\nBuilt '{doc_res['title']}' (v1.odt)\nOpening in LibreOffice...")
                    set_pending(None, None)
                    desktop = smgr.createInstanceWithContext("com.sun.star.frame.Desktop", self.ctx)
                    desktop.loadComponentFromURL(uno.systemPathToFileUrl(file_path), "_blank", 0, ())
                elif self._last_theme:
                    t_res = _http_json(f"{base}/api/v1/copilot/themes/save", self._last_theme, method="POST", token=tok)
                    append_block(f"✓ EXECUTED\nSaved theme '{t_res['name']}'.")
                    set_pending(None, None)
            except Exception as exc:
                append_block(f"⚠ APPROVE ERROR\n{exc}")

        def on_reject():
            set_pending(None, None)
            append_block("✕ DISMISSED\nProposal discarded. Document unchanged.")

        def on_history():
            try:
                tok = _login_token(cfg)
                msgs = _http_json(f"{cfg['api_url'].rstrip('/')}/api/v1/copilot/history", method="GET", token=tok)
                lines = [f"{'▶ YOU' if m['role']=='user' else '✦ COPILOT'}: {m['content']}" for m in msgs[-10:]]
                txt_log.setText("\n\n".join(lines) or "No history yet.")
            except Exception as exc:
                append_block(f"⚠ HISTORY ERROR\n{exc}")

        def on_chip_doc():
            txt_in.setText("Create a 1-page project proposal with an executive summary and budget table")

        def on_chip_theme():
            txt_in.setText("Create a clean Executive Blue & Slate LibreOffice theme")

        def on_chip_proof():
            controller = self.frame.getController()
            sel = controller.getSelection() if controller else None
            text = sel.getByIndex(0).getString().strip() if sel and sel.getCount() > 0 else ""
            if not text:
                append_block("⚠ Select text in the document first to proofread.")
                return
            self._handle_proofread(text)

        def on_clear():
            txt_log.setText("Chat cleared. Ready for your next instruction.")

        dlg.getControl("btnSend").addActionListener(_ClickListener(on_send))
        btn_approve.addActionListener(_ClickListener(on_approve))
        btn_reject.addActionListener(_ClickListener(on_reject))
        dlg.getControl("btnHist").addActionListener(_ClickListener(on_history))
        dlg.getControl("btnCfg").addActionListener(_ClickListener(self._open_settings_dialog))
        dlg.getControl("btnChipDoc").addActionListener(_ClickListener(on_chip_doc))
        dlg.getControl("btnChipTheme").addActionListener(_ClickListener(on_chip_theme))
        dlg.getControl("btnChipProof").addActionListener(_ClickListener(on_chip_proof))
        dlg.getControl("btnClear").addActionListener(_ClickListener(on_clear))
        dlg.execute()
        dlg.dispose()

    def _open_settings_dialog(self):
        cfg = _load_cfg()
        smgr = self.ctx.ServiceManager
        dlg_model = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialogModel", self.ctx)
        dlg_model.Width = 220
        dlg_model.Height = 165
        dlg_model.Title = "AI Copilot Settings & Configuration"

        fields = [
            ("api_url", "API URL:", 10),
            ("email", "Email:", 32),
            ("password", "Password:", 54),
            ("ollama_model", "Ollama Model:", 76),
            ("ollama_url", "Ollama URL:", 98),
            ("languagetool_url", "LanguageTool URL:", 120),
        ]
        for key, label, y in fields:
            _add_ctrl(dlg_model, "FixedText", f"lbl_{key}", 8, y + 2, 66, 12, {"Label": label})
            props = {"Text": str(cfg.get(key, ""))}
            if key == "password":
                props["EchoChar"] = ord("*")
            _add_ctrl(dlg_model, "Edit", f"ed_{key}", 76, y, 136, 14, props)

        _add_ctrl(dlg_model, "Button", "btnSave", 140, 142, 72, 16, {"Label": "Save Settings", "DefaultButton": True})

        dlg = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialog", self.ctx)
        dlg.setModel(dlg_model)
        toolkit = smgr.createInstanceWithContext("com.sun.star.awt.Toolkit", self.ctx)
        dlg.createPeer(toolkit, self.frame.getContainerWindow())

        def on_save():
            for key, _, _ in fields:
                cfg[key] = dlg.getControl(f"ed_{key}").getText().strip()
            _save_cfg(cfg)
            try:
                tok = _login_token(cfg)
                _http_json(
                    f"{cfg['api_url'].rstrip('/')}/api/v1/copilot/settings",
                    {
                        "ollama_model": cfg["ollama_model"],
                        "ollama_url": cfg["ollama_url"],
                        "languagetool_url": cfg["languagetool_url"],
                    },
                    method="PUT",
                    token=tok,
                )
            except Exception:
                pass
            dlg.endExecute()

        dlg.getControl("btnSave").addActionListener(_ClickListener(on_save))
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
            lines = []
            for m in matches[:5]:
                reps = ", ".join(r["value"] for r in m.get("replacements", [])[:3]) or "none"
                lines.append(f"- {m['message']} (Try: {reps})")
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


class CopilotSidebarPanel(unohelper.Base, XUIElement, XToolPanel, XSidebarPanel):
    """Embedded LibreOffice Sidebar panel using UnoControlContainer directly on parent_win."""

    def __init__(self, ctx, frame, parent_win, resource_url):
        self.ctx = ctx
        self.frame = frame
        self.ResourceURL = resource_url
        self.Frame = frame
        self.Type = TOOLPANEL
        self._last_plan = None
        self._last_theme = None
        self._last_edit_plan = None

        smgr = ctx.ServiceManager
        toolkit = smgr.createInstanceWithContext("com.sun.star.awt.Toolkit", ctx)

        cont = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlContainer", ctx)
        cont_model = smgr.createInstanceWithContext("com.sun.star.awt.UnoControlContainerModel", ctx)
        cont_model.BackgroundColor = 0x0B0C0E  # Antigravity obsidian dark background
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
        make_ctrl("FixedText", "lblStatus", 8, 8, w - 16, 18, {"Label": f"✦ {cfg['ollama_model']} • Local-First", "TextColor": 0xECEEF2})
        cmb_mode = make_ctrl("ListBox", "cmbMode", 8, 30, 120, 24, {"Dropdown": True, "StringItemList": ("auto", "edit_doc", "generate_doc", "create_theme", "chat"), "SelectedItems": (0,), "BackgroundColor": 0x18191D, "TextColor": 0xECEEF2})
        btn_hist = make_ctrl("Button", "btnHist", 134, 30, 68, 24, {"Label": "History", "BackgroundColor": 0x1E1F24, "TextColor": 0xECEEF2})
        btn_cfg = make_ctrl("Button", "btnCfg", 208, 30, 68, 24, {"Label": "Settings", "BackgroundColor": 0x1E1F24, "TextColor": 0xECEEF2})

        btn_doc = make_ctrl("Button", "btnChipDoc", 8, 60, 86, 24, {"Label": "+ Proposal", "BackgroundColor": 0x18191D, "TextColor": 0x93C5FD})
        btn_theme = make_ctrl("Button", "btnChipTheme", 100, 60, 84, 24, {"Label": "+ Theme", "BackgroundColor": 0x18191D, "TextColor": 0x93C5FD})
        btn_proof = make_ctrl("Button", "btnChipProof", 190, 60, 86, 24, {"Label": "Proofread", "BackgroundColor": 0x18191D, "TextColor": 0x93C5FD})

        # Flat bubble stack directly inside `cont` (nested UnoControlContainers fail to paint on Windows AWT)
        self._bubbles = []  # list of (ctrl, is_user, text, h)
        self._bubble_idx = 0

        def _layout_bubbles():
            cur_ps = cont.getPosSize()
            cw = max(240, cur_ps.Width or w)
            ch = max(380, cur_ps.Height or h)
            top_y = 92
            bot_y = ch - 130
            avail_h = max(120, bot_y - top_y)

            # Show only the most recent bubbles that fit in avail_h, stacked from top_y
            visible = []
            used_h = 0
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
            if is_user:
                b_model.BackgroundColor = 0x172554
                b_model.TextColor = 0xEFF6FF
            else:
                b_model.BackgroundColor = 0x18191D
                b_model.TextColor = 0xECEEF2
            b_model.Text = text
            b_ctrl.setModel(b_model)
            self._bubble_idx += 1
            cont.addControl(f"bubble_{self._bubble_idx}", b_ctrl)
            self._bubbles.append((b_ctrl, is_user, text, bh))
            _layout_bubbles()

        _add_bubble("assistant", "✦ LibreOffice AI Copilot by 2BigDev\nReady • Human Approval Gate\nAsk anything to edit, draft, or proofread.")

        btn_approve = make_ctrl("Button", "btnApprove", 8, h - 124, 184, 28, {"Label": "✓ Grant Permission & Apply", "Enabled": False, "BackgroundColor": 0x166534, "TextColor": 0xFFFFFF})
        btn_reject = make_ctrl("Button", "btnReject", 198, h - 124, 78, 28, {"Label": "Dismiss", "Enabled": False, "BackgroundColor": 0x1E1F24, "TextColor": 0xECEEF2})
        txt_in = make_ctrl("Edit", "txtInput", 8, h - 88, w - 92, 68, {"MultiLine": True, "BackgroundColor": 0x18191D, "TextColor": 0xECEEF2, "Text": ""})
        btn_send = make_ctrl("Button", "btnSend", w - 78, h - 88, 70, 68, {"Label": "↑ Send", "DefaultButton": True, "BackgroundColor": 0xFFFFFF, "TextColor": 0x0B0C0E})

        def on_resize(nw, nh):
            nw = max(260, nw)
            nh = max(380, nh)
            cont.setPosSize(0, 0, nw, nh, 15)
            btn_approve.setPosSize(8, nh - 124, 184, 28, 15)
            btn_reject.setPosSize(198, nh - 124, 78, 28, 15)
            txt_in.setPosSize(8, nh - 88, nw - 92, 68, 15)
            btn_send.setPosSize(nw - 78, nh - 88, 70, 68, 15)
            _layout_bubbles()

        parent_win.addWindowListener(_ResizeListener(on_resize))

        def append_block(block, role="assistant"):
            _add_bubble(role, block)

        def set_pending(plan, theme, edit_plan=None):
            self._last_plan = plan
            self._last_theme = theme
            self._last_edit_plan = edit_plan
            has_pending = bool(plan or theme or edit_plan)
            btn_approve.setEnable(has_pending)
            btn_reject.setEnable(has_pending)

        def _active_doc_paragraphs():
            ctrl = frame.getController()
            doc = ctrl.getModel() if ctrl else None
            if not doc or not doc.supportsService("com.sun.star.text.TextDocument"):
                return None, []
            out = []
            idx = 0
            enum = doc.Text.createEnumeration()
            while enum.hasMoreElements():
                el = enum.nextElement()
                if el.supportsService("com.sun.star.text.Paragraph"):
                    out.append({"index": idx, "text": el.String})
                    idx += 1
            return doc, out

        def _apply_edit_to_active_doc(edit_plan):
            ctrl = frame.getController()
            doc = ctrl.getModel() if ctrl else None
            if not doc or not doc.supportsService("com.sun.star.text.TextDocument"):
                raise RuntimeError("No active Writer document.")
            act = edit_plan.get("action")
            if act == "replace_paragraph":
                target_idx = int(edit_plan.get("paragraph_index", 0))
                idx = 0
                enum = doc.Text.createEnumeration()
                while enum.hasMoreElements():
                    el = enum.nextElement()
                    if el.supportsService("com.sun.star.text.Paragraph"):
                        if idx == target_idx:
                            el.String = edit_plan.get("new_text", "")
                            return
                        idx += 1
                raise IndexError("Paragraph not found")
            elif act == "append_paragraph":
                from com.sun.star.text.ControlCharacter import PARAGRAPH_BREAK
                cursor = doc.Text.createTextCursor()
                cursor.gotoEnd(False)
                doc.Text.insertControlCharacter(cursor, PARAGRAPH_BREAK, False)
                doc.Text.insertString(cursor, edit_plan.get("new_text", ""), False)
            elif act == "find_replace":
                desc = doc.createReplaceDescriptor()
                desc.SearchString = edit_plan.get("find_text", "")
                desc.ReplaceString = edit_plan.get("replace_text", "")
                doc.replaceAll(desc)

        def _apply_theme_to_active_doc(theme):
            ctrl = frame.getController()
            doc = ctrl.getModel() if ctrl else None
            if not doc or not doc.supportsService("com.sun.star.text.TextDocument"):
                return
            p_styles = doc.StyleFamilies.getByName("ParagraphStyles")
            primary = int(str(theme.get("primary_color", "#1E3A8A")).lstrip("#"), 16)
            accent = int(str(theme.get("accent_color", "#0EA5E9")).lstrip("#"), 16)
            if p_styles.hasByName("Heading 1"):
                st = p_styles.getByName("Heading 1")
                st.CharFontName = theme.get("heading_font", "Liberation Sans")
                st.CharColor = primary
            if p_styles.hasByName("Heading 2"):
                st = p_styles.getByName("Heading 2")
                st.CharFontName = theme.get("heading_font", "Liberation Sans")
                st.CharColor = accent
            if p_styles.hasByName("Standard"):
                st = p_styles.getByName("Standard")
                st.CharFontName = theme.get("body_font", "Liberation Serif")

        def _direct_ollama_fallback(msg, mode):
            """Zero-DB standalone fallback for Extension Store users without FastAPI/PostgreSQL."""
            c = _load_cfg()
            if mode == "create_theme" or any(k in msg.lower() for k in ("theme", "palette", "color")):
                res = _http_json(
                    f"{c['ollama_url'].rstrip('/')}/api/chat",
                    {
                        "model": c["ollama_model"],
                        "stream": False,
                        "format": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string"},
                                "primary_color": {"type": "string"},
                                "accent_color": {"type": "string"},
                                "heading_font": {"type": "string"},
                                "body_font": {"type": "string"},
                            },
                            "required": ["name", "primary_color", "accent_color", "heading_font", "body_font"],
                        },
                        "messages": [
                            {"role": "system", "content": "Return ONLY JSON for a LibreOffice document theme."},
                            {"role": "user", "content": msg},
                        ],
                    },
                    method="POST",
                )
                theme = json.loads(res["message"]["content"])
                return f"Proposed theme '{theme['name']}' ({theme['primary_color']} / {theme['accent_color']}).", None, theme, None
            res = _http_json(
                f"{c['ollama_url'].rstrip('/')}/api/chat",
                {
                    "model": c["ollama_model"],
                    "stream": False,
                    "messages": [
                        {"role": "system", "content": "You are LibreOffice AI Copilot by 2BigDev. Be concise and helpful."},
                        {"role": "user", "content": msg},
                    ],
                },
                method="POST",
            )
            return res["message"]["content"].strip(), None, None, None

        def on_send():
            msg = txt_in.getText().strip()
            if not msg:
                return
            txt_in.setText("")
            c = _load_cfg()
            mode = cmb_mode.getSelectedItem() or "auto"
            append_block(msg, role="user")
            try:
                if mode == "edit_doc":
                    _, paras = _active_doc_paragraphs()
                    preview = "\n".join(f"[{p['index']}] {p['text'][:220]}" for p in paras[:12])
                    ol_res = _http_json(
                        f"{c['ollama_url'].rstrip('/')}/api/chat",
                        {
                            "model": c["ollama_model"],
                            "stream": False,
                            "format": {
                                "type": "object",
                                "properties": {
                                    "summary": {"type": "string"},
                                    "action": {"type": "string", "enum": ["replace_paragraph", "append_paragraph", "find_replace"]},
                                    "paragraph_index": {"type": "integer"},
                                    "new_text": {"type": "string"},
                                    "find_text": {"type": "string"},
                                    "replace_text": {"type": "string"},
                                },
                                "required": ["summary", "action"],
                            },
                            "messages": [
                                {"role": "system", "content": "Return ONLY JSON for a safe LibreOffice edit plan."},
                                {"role": "user", "content": f"Paragraphs:\n{preview}\n\nRequest: {msg}"},
                            ],
                        },
                        method="POST",
                    )
                    edit_plan = json.loads(ol_res["message"]["content"])
                    append_block(f"✦ Proposed Edit ({edit_plan.get('action')}):\n{edit_plan.get('summary')}\n\nClick '✓ Grant Permission & Apply'.", role="assistant")
                    set_pending(None, None, edit_plan)
                    return

                try:
                    tok = _login_token(c)
                    res = _http_json(f"{c['api_url'].rstrip('/')}/api/v1/copilot/chat", {"message": msg, "mode": mode}, method="POST", token=tok)
                    extra = res.get("payload_json") or {}
                    plan = extra.get("plan")
                    theme = extra.get("theme")
                    edit_plan = extra.get("edit_plan")
                    content = res["content"]
                except Exception:
                    # Standalone fallback: talk directly to local Ollama without requiring FastAPI/PostgreSQL
                    content, plan, theme, edit_plan = _direct_ollama_fallback(msg, mode)

                lines = [f"✦ {content}"]
                if plan:
                    for idx, b in enumerate(plan.get("blocks", [])[:6], 1):
                        lines.append(f"  {idx}. [{b.get('type')}] {(b.get('text') or '')[:36]}")
                elif theme:
                    lines.append(f"Theme: {theme.get('primary_color')} / {theme.get('accent_color')}")
                append_block("\n".join(lines), role="assistant")
                set_pending(plan, theme, edit_plan)
            except Exception as exc:
                append_block(f"⚠ ERROR: {exc}", role="assistant")

        def on_approve():
            c = _load_cfg()
            try:
                base = c["api_url"].rstrip("/")
                if self._last_edit_plan:
                    _apply_edit_to_active_doc(self._last_edit_plan)
                    append_block(f"✓ Applied edit: {self._last_edit_plan.get('summary')}", role="assistant")
                    set_pending(None, None, None)
                elif self._last_plan:
                    tok = _login_token(c)
                    doc_res = _http_json(f"{base}/api/v1/copilot/documents/build", self._last_plan, method="POST", token=tok)
                    file_path = doc_res["versions"][0]["file_path"]
                    append_block(f"✓ Built '{doc_res['title']}' (v1.odt)", role="assistant")
                    set_pending(None, None, None)
                    desktop = smgr.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
                    desktop.loadComponentFromURL(uno.systemPathToFileUrl(file_path), "_blank", 0, ())
                elif self._last_theme:
                    _apply_theme_to_active_doc(self._last_theme)
                    try:
                        tok = _login_token(c)
                        _http_json(f"{base}/api/v1/copilot/themes/save", self._last_theme, method="POST", token=tok)
                    except Exception:
                        pass
                    append_block(f"✓ Applied theme '{self._last_theme.get('name')}'", role="assistant")
                    set_pending(None, None, None)
            except Exception as exc:
                append_block(f"⚠ APPROVE ERROR: {exc}", role="assistant")

        def on_reject():
            set_pending(None, None, None)
            append_block("✕ Proposal dismissed.", role="assistant")

        def on_history():
            c = _load_cfg()
            try:
                tok = _login_token(c)
                msgs = _http_json(f"{c['api_url'].rstrip('/')}/api/v1/copilot/history", method="GET", token=tok)
                for m in msgs[-6:]:
                    _add_bubble("user" if m["role"] == "user" else "assistant", m["content"])
            except Exception as exc:
                append_block(f"⚠ HISTORY ERROR: {exc}", role="assistant")

        def on_cfg():
            h = CopilotHandler(ctx)
            h.frame = frame
            h._open_settings_dialog()

        def on_proof():
            c = _load_cfg()
            try:
                controller = frame.getController()
                sel = controller.getSelection() if controller else None
                text = sel.getByIndex(0).getString().strip() if sel and sel.getCount() > 0 else ""
                if not text:
                    append_block("⚠ Select text in the document first.")
                    return
                res = _http_form(f"{c['languagetool_url'].rstrip('/')}/v2/check", {"text": text, "language": "en-US"})
                matches = res.get("matches", [])
                if not matches:
                    append_block("✓ LanguageTool: No grammar issues found.")
                    return
                out = ["✦ LanguageTool Matches:"]
                for m in matches[:5]:
                    reps = ", ".join(r["value"] for r in m.get("replacements", [])[:3]) or "none"
                    out.append(f"  - {m['message']} (Try: {reps})")
                append_block("\n".join(out))
            except Exception as exc:
                append_block(f"⚠ LanguageTool error: {exc}")

        btn_send.addActionListener(_ClickListener(on_send))
        btn_approve.addActionListener(_ClickListener(on_approve))
        btn_reject.addActionListener(_ClickListener(on_reject))
        btn_hist.addActionListener(_ClickListener(on_history))
        btn_cfg.addActionListener(_ClickListener(on_cfg))
        btn_doc.addActionListener(_ClickListener(lambda: txt_in.setText("Create a 1-page project proposal with a budget table")))
        btn_theme.addActionListener(_ClickListener(lambda: txt_in.setText("Create an Executive Blue & Slate LibreOffice theme")))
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
        frame = None
        parent_win = None
        for prop in args:
            if prop.Name == "Frame":
                frame = prop.Value
            elif prop.Name == "ParentWindow":
                parent_win = prop.Value
        return CopilotSidebarPanel(self.ctx, frame, parent_win, resource_url)


g_ImplementationHelper = unohelper.ImplementationHelper()
g_ImplementationHelper.addImplementation(CopilotHandler, IMPLEMENTATION_NAME, SERVICES)
g_ImplementationHelper.addImplementation(CopilotSidebarFactory, SIDEBAR_FACTORY_NAME, SIDEBAR_FACTORY_SERVICES)
