"""Standalone UNO worker executed by LibreOffice's bundled Python on Windows (or directly if uno is importable)."""
import json
import sys
import uno
from com.sun.star.beans import PropertyValue


def pv(name, value):
    p = PropertyValue()
    p.Name = name
    p.Value = value
    return p


def connect(host="127.0.0.1", port=2002):
    local = uno.getComponentContext()
    resolver = local.ServiceManager.createInstanceWithContext(
        "com.sun.star.bridge.UnoUrlResolver", local
    )
    ctx = resolver.resolve(
        f"uno:socket,host={host},port={port};urp;StarOffice.ComponentContext"
    )
    return ctx.ServiceManager.createInstanceWithContext(
        "com.sun.star.frame.Desktop", ctx
    )


def open_doc(desktop, path):
    url = uno.systemPathToFileUrl(str(path))
    # MacroExecutionMode 0 = NEVER_EXECUTE
    return desktop.loadComponentFromURL(
        url, "_blank", 0, (pv("Hidden", True), pv("MacroExecutionMode", 0))
    )


def list_paragraphs(doc):
    out = []
    i = 0
    enum = doc.Text.createEnumeration()
    while enum.hasMoreElements():
        el = enum.nextElement()
        if el.supportsService("com.sun.star.text.Paragraph"):
            out.append({"index": i, "text": el.String})
            i += 1
    return out


def replace_paragraph(doc, index, expected_old, new_text):
    i = 0
    enum = doc.Text.createEnumeration()
    while enum.hasMoreElements():
        el = enum.nextElement()
        if el.supportsService("com.sun.star.text.Paragraph"):
            if i == index:
                if el.String != expected_old:
                    raise ValueError("Paragraph changed since the suggestion was made")
                el.String = new_text
                return True
            i += 1
    raise IndexError("Paragraph not found")


def save_as(doc, out_path, kind):
    filters = {
        "odt": "writer8",
        "docx": "MS Word 2007 XML",
        "pdf": "writer_pdf_Export",
    }
    doc.storeToURL(
        uno.systemPathToFileUrl(str(out_path)),
        (pv("FilterName", filters[kind]),),
    )


def main():
    req = json.loads(sys.stdin.read())
    action = req["action"]
    host = req.get("host", "127.0.0.1")
    port = int(req.get("port", 2002))
    path = req["path"]

    desktop = connect(host, port)
    doc = open_doc(desktop, path)
    try:
        if action == "list_paragraphs":
            result = list_paragraphs(doc)
        elif action == "replace_and_save":
            replace_paragraph(
                doc,
                int(req["index"]),
                req["expected_old"],
                req["new_text"],
            )
            save_as(doc, req["out_path"], req.get("kind", "odt"))
            result = {"replaced": True, "out_path": req["out_path"]}
        elif action == "export_pdf":
            save_as(doc, req["out_path"], "pdf")
            result = {"exported": True, "out_path": req["out_path"]}
        elif action == "save_as":
            save_as(doc, req["out_path"], req["kind"])
            result = {"saved": True, "out_path": req["out_path"]}
        else:
            raise ValueError(f"Unknown UNO action: {action}")
        print(json.dumps({"ok": True, "result": result}))
    finally:
        doc.close(True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}))
        sys.exit(1)
