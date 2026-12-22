"""LibreOffice AI Copilot UNO Extension (cross-platform, stdlib-only HTTP client)."""
import json
import urllib.error
import urllib.parse
import urllib.request

import uno
import unohelper
from com.sun.star.awt import MessageBoxButtons as MSG_BUTTONS
from com.sun.star.awt.MessageBoxType import INFOBOX, QUERYBOX, WARNINGBOX
from com.sun.star.frame import XDispatch, XDispatchProvider
from com.sun.star.lang import XInitialization, XServiceInfo

IMPLEMENTATION_NAME = "org.group11.loaicopilot.CopilotHandler"
SERVICES = ("com.sun.star.frame.ProtocolHandler",)
DEFAULT_OLLAMA_URL = "http://localhost:11434"
DEFAULT_LT_URL = "http://localhost:8081"


def _msgbox(ctx, frame, title, message, box_type=INFOBOX, buttons=MSG_BUTTONS.BUTTONS_OK):
    toolkit = ctx.ServiceManager.createInstanceWithContext("com.sun.star.awt.Toolkit", ctx)
    win = frame.getContainerWindow() if frame else None
    box = toolkit.createMessageBox(win, box_type, buttons, title, message)
    return box.execute()


def _http_json(url, payload):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _http_form(url, params):
    data = urllib.parse.urlencode(params).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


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

    def _handle_proofread(self, selected_text):
        try:
            res = _http_form(f"{DEFAULT_LT_URL}/v2/check", {"text": selected_text, "language": "en-US"})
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
        try:
            payload = {
                "model": "llama3.2:1b",
                "stream": False,
                "messages": [
                    {"role": "system", "content": "Rewrite the text clearly. Return ONLY the rewritten text."},
                    {"role": "user", "content": selected_text},
                ],
            }
            res = _http_json(f"{DEFAULT_OLLAMA_URL}/api/chat", payload)
            suggested = res["message"]["content"].strip()
        except Exception as exc:
            _msgbox(self.ctx, self.frame, "Ollama Unavailable", f"Local Ollama not reachable:\n{exc}", WARNINGBOX)
            return

        # Human approval gate before touching the document
        choice = _msgbox(
            self.ctx,
            self.frame,
            "Approve AI Suggestion?",
            f"Original:\n{selected_text}\n\nSuggested:\n{suggested}\n\nApply this change?",
            QUERYBOX,
            MSG_BUTTONS.BUTTONS_YES_NO,
        )
        if choice == 2:  # YES
            text_range.setString(suggested)


g_ImplementationHelper = unohelper.ImplementationHelper()
g_ImplementationHelper.addImplementation(CopilotHandler, IMPLEMENTATION_NAME, SERVICES)
