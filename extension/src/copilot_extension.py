"""LibreOffice AI Copilot UNO Extension v2.0 (cross-platform, stdlib-only HTTP client)."""
import json
import pathlib
import urllib.error
import urllib.parse
import urllib.request

import uno
import unohelper
from com.sun.star.awt import MessageBoxButtons as MSG_BUTTONS
from com.sun.star.awt import XActionListener
from com.sun.star.awt.MessageBoxType import INFOBOX, QUERYBOX, WARNINGBOX
from com.sun.star.frame import XDispatch, XDispatchProvider
from com.sun.star.lang import XInitialization, XServiceInfo

IMPLEMENTATION_NAME = "org.group11.loaicopilot.CopilotHandler"
SERVICES = ("com.sun.star.frame.ProtocolHandler",)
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
            self._open_chat_dialog()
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


g_ImplementationHelper = unohelper.ImplementationHelper()
g_ImplementationHelper.addImplementation(CopilotHandler, IMPLEMENTATION_NAME, SERVICES)
