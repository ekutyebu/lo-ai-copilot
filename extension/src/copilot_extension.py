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
        dlg_w, dlg_h = 240, 220
        dlg_model.Width = dlg_w
        dlg_model.Height = dlg_h
        dlg_model.Title = "AI Copilot Chat (Local-First)"

        _add_ctrl(dlg_model, "FixedText", "lblMode", 8, 6, 40, 12, {"Label": "Mode:"})
        _add_ctrl(
            dlg_model,
            "ListBox",
            "cmbMode",
            50,
            5,
            85,
            14,
            {"Dropdown": True, "StringItemList": ("auto", "generate_doc", "create_theme", "chat"), "SelectedItems": (0,)},
        )
        _add_ctrl(dlg_model, "Button", "btnHist", 142, 5, 42, 14, {"Label": "History"})
        _add_ctrl(dlg_model, "Button", "btnCfg", 188, 5, 44, 14, {"Label": "Settings"})

        _add_ctrl(
            dlg_model,
            "Edit",
            "txtLog",
            8,
            24,
            224,
            132,
            {
                "MultiLine": True,
                "ReadOnly": True,
                "VScroll": True,
                "Text": "Ask Copilot to build a styled document, create a new theme, or answer a question.",
            },
        )
        _add_ctrl(dlg_model, "Button", "btnApprove", 8, 160, 118, 15, {"Label": "Approve & Apply/Build", "Enabled": False})
        _add_ctrl(dlg_model, "Edit", "txtInput", 8, 180, 174, 30, {"MultiLine": True, "Text": ""})
        _add_ctrl(dlg_model, "Button", "btnSend", 186, 180, 46, 30, {"Label": "Send", "DefaultButton": True})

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
            dlg.setPosSize(px, py, dlg_rect.Width, dlg_rect.Height, 3)  # 3 = X + Y
        except Exception:
            pass

        txt_log = dlg.getControl("txtLog")
        txt_in = dlg.getControl("txtInput")
        cmb_mode = dlg.getControl("cmbMode")
        btn_approve = dlg.getControl("btnApprove")

        def append_line(line):
            cur = txt_log.getText()
            txt_log.setText((cur + "\n\n" + line).strip())

        def on_send():
            msg = txt_in.getText().strip()
            if not msg:
                return
            txt_in.setText("")
            mode = cmb_mode.getSelectedItem() or "auto"
            append_line(f"You: {msg}")
            try:
                tok = _login_token(cfg)
                res = _http_json(
                    f"{cfg['api_url'].rstrip('/')}/api/v1/copilot/chat",
                    {"message": msg, "mode": mode},
                    method="POST",
                    token=tok,
                )
                append_line(f"Copilot: {res['content']}")
                extra = res.get("payload_json") or {}
                self._last_plan = extra.get("plan")
                self._last_theme = extra.get("theme")
                btn_approve.setEnable(bool(self._last_plan or self._last_theme))
            except Exception as exc:
                append_line(f"[Error] {exc}")

        def on_approve():
            try:
                tok = _login_token(cfg)
                base = cfg["api_url"].rstrip("/")
                if self._last_plan:
                    doc_res = _http_json(f"{base}/api/v1/copilot/documents/build", self._last_plan, method="POST", token=tok)
                    file_path = doc_res["versions"][0]["file_path"]
                    append_line(f"[Approved] Built '{doc_res['title']}' at {file_path}")
                    self._last_plan = None
                    btn_approve.setEnable(False)
                    # Open the newly built ODT in LibreOffice
                    desktop = smgr.createInstanceWithContext("com.sun.star.frame.Desktop", self.ctx)
                    desktop.loadComponentFromURL(uno.systemPathToFileUrl(file_path), "_blank", 0, ())
                elif self._last_theme:
                    t_res = _http_json(f"{base}/api/v1/copilot/themes/save", self._last_theme, method="POST", token=tok)
                    append_line(f"[Approved] Saved theme '{t_res['name']}'")
                    self._last_theme = None
                    btn_approve.setEnable(False)
            except Exception as exc:
                append_line(f"[Approve Error] {exc}")

        def on_history():
            try:
                tok = _login_token(cfg)
                msgs = _http_json(f"{cfg['api_url'].rstrip('/')}/api/v1/copilot/history", method="GET", token=tok)
                lines = [f"[{m['role']}] {m['content']}" for m in msgs[-10:]]
                txt_log.setText("\n\n".join(lines) or "No history yet.")
            except Exception as exc:
                append_line(f"[History Error] {exc}")

        def on_cfg():
            self._open_settings_dialog()

        dlg.getControl("btnSend").addActionListener(_ClickListener(on_send))
        btn_approve.addActionListener(_ClickListener(on_approve))
        dlg.getControl("btnHist").addActionListener(_ClickListener(on_history))
        dlg.getControl("btnCfg").addActionListener(_ClickListener(on_cfg))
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
