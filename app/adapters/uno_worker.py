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
    if doc.supportsService("com.sun.star.text.TextDocument"):
        enum = doc.Text.createEnumeration()
        while enum.hasMoreElements():
            el = enum.nextElement()
            if el.supportsService("com.sun.star.text.Paragraph"):
                out.append({"index": i, "text": el.String})
                i += 1
    elif doc.supportsService("com.sun.star.sheet.SpreadsheetDocument"):
        sheets = doc.Sheets
        for s_idx in range(sheets.Count):
            sheet = sheets.getByIndex(s_idx)
            out.append({"index": i, "text": f"[Sheet: {sheet.Name}]"})
            i += 1
    elif doc.supportsService("com.sun.star.presentation.PresentationDocument"):
        pages = doc.DrawPages
        for p_idx in range(pages.Count):
            page = pages.getByIndex(p_idx)
            texts = []
            for sh_idx in range(page.Count):
                sh = page.getByIndex(sh_idx)
                if hasattr(sh, "String") and sh.String:
                    texts.append(sh.String)
            out.append({"index": i, "text": f"[Slide {p_idx + 1}] " + " | ".join(texts)})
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


def _hex_to_int(hex_str, default=0x1E3A8A):
    try:
        return int(str(hex_str).lstrip("#"), 16)
    except Exception:
        return default


def apply_theme_to_doc(doc, theme):
    if not theme:
        return
    p_styles = doc.StyleFamilies.getByName("ParagraphStyles")
    primary = _hex_to_int(theme.get("primary_color", "#1E3A8A"), 0x1E3A8A)
    accent = _hex_to_int(theme.get("accent_color", "#0EA5E9"), 0x0EA5E9)
    h_font = theme.get("heading_font", "Liberation Sans")
    b_font = theme.get("body_font", "Liberation Serif")
    h_size = float(theme.get("heading_size_pt", 16))
    b_size = float(theme.get("body_size_pt", 11))

    if p_styles.hasByName("Title"):
        st = p_styles.getByName("Title")
        st.CharFontName = h_font
        st.CharColor = primary
        st.CharHeight = h_size + 6
    if p_styles.hasByName("Heading 1"):
        st = p_styles.getByName("Heading 1")
        st.CharFontName = h_font
        st.CharColor = primary
        st.CharHeight = h_size
    if p_styles.hasByName("Heading 2"):
        st = p_styles.getByName("Heading 2")
        st.CharFontName = h_font
        st.CharColor = accent
        st.CharHeight = max(11.0, h_size - 2)
    if p_styles.hasByName("Standard"):
        st = p_styles.getByName("Standard")
        st.CharFontName = b_font
        st.CharHeight = b_size


def add_page_number_footer(doc):
    try:
        pg_styles = doc.StyleFamilies.getByName("PageStyles")
        std = pg_styles.getByName("Standard")
        std.FooterIsOn = True
        footer_text = std.FooterText
        cursor = footer_text.createTextCursor()
        footer_text.insertString(cursor, "Page ", False)
        field = doc.createInstance("com.sun.star.text.TextField.PageNumber")
        footer_text.insertTextContent(cursor, field, False)
    except Exception:
        pass


def build_document_from_plan(desktop, plan, theme, out_path, kind="odt"):
    from com.sun.star.text.ControlCharacter import PARAGRAPH_BREAK

    doc = desktop.loadComponentFromURL(
        "private:factory/swriter", "_blank", 0, (pv("Hidden", True),)
    )
    try:
        apply_theme_to_doc(doc, theme)
        if plan.get("add_page_numbers", True):
            add_page_number_footer(doc)

        text = doc.Text
        cursor = text.createTextCursor()

        # Title
        cursor.ParaStyleName = "Title"
        text.insertString(cursor, plan.get("title", "Untitled Document"), False)
        text.insertControlCharacter(cursor, PARAGRAPH_BREAK, False)

        for block in plan.get("blocks", []):
            btype = block.get("type", "paragraph")
            if btype == "heading_1":
                cursor.ParaStyleName = "Heading 1"
                text.insertString(cursor, block.get("text", ""), False)
                text.insertControlCharacter(cursor, PARAGRAPH_BREAK, False)
            elif btype == "heading_2":
                cursor.ParaStyleName = "Heading 2"
                text.insertString(cursor, block.get("text", ""), False)
                text.insertControlCharacter(cursor, PARAGRAPH_BREAK, False)
            elif btype == "paragraph":
                cursor.ParaStyleName = "Standard"
                text.insertString(cursor, block.get("text", ""), False)
                text.insertControlCharacter(cursor, PARAGRAPH_BREAK, False)
            elif btype == "bullet_list":
                cursor.ParaStyleName = "Standard"
                for item in block.get("items", []):
                    text.insertString(cursor, f"• {item}", False)
                    text.insertControlCharacter(cursor, PARAGRAPH_BREAK, False)
            elif btype == "table":
                rows = block.get("rows", [])
                if rows and rows[0]:
                    num_rows = len(rows)
                    num_cols = max(len(r) for r in rows)
                    table = doc.createInstance("com.sun.star.text.TextTable")
                    table.initialize(num_rows, num_cols)
                    text.insertTextContent(cursor, table, False)
                    for r_idx, row in enumerate(rows):
                        for c_idx in range(num_cols):
                            val = str(row[c_idx]) if c_idx < len(row) else ""
                            col_letter = chr(ord("A") + c_idx)
                            cell = table.getCellByName(f"{col_letter}{r_idx + 1}")
                            cell.setString(val)
                    cursor.gotoEnd(False)
                    text.insertControlCharacter(cursor, PARAGRAPH_BREAK, False)

        save_as(doc, out_path, kind)
        return {"built": True, "out_path": out_path}
    finally:
        doc.close(True)


def main():
    req = json.loads(sys.stdin.read())
    action = req["action"]
    host = req.get("host", "127.0.0.1")
    port = int(req.get("port", 2002))

    desktop = connect(host, port)
    if action == "build_document":
        result = build_document_from_plan(
            desktop, req["plan"], req.get("theme"), req["out_path"], req.get("kind", "odt")
        )
        print(json.dumps({"ok": True, "result": result}))
        return

    path = req["path"]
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
        elif action == "apply_theme":
            apply_theme_to_doc(doc, req["theme"])
            save_as(doc, req["out_path"], req.get("kind", "odt"))
            result = {"themed": True, "out_path": req["out_path"]}
        elif action == "execute_edit_plan":
            plan = req["plan"]
            act = plan["action"]
            if act == "replace_paragraph":
                replace_paragraph(doc, int(plan.get("paragraph_index", 0)), plan.get("expected_old", ""), plan.get("new_text", ""))
            elif act == "append_paragraph":
                from com.sun.star.text.ControlCharacter import PARAGRAPH_BREAK
                cursor = doc.Text.createTextCursor()
                cursor.gotoEnd(False)
                doc.Text.insertControlCharacter(cursor, PARAGRAPH_BREAK, False)
                doc.Text.insertString(cursor, plan.get("new_text", ""), False)
            elif act == "find_replace":
                desc = doc.createReplaceDescriptor()
                desc.SearchString = plan.get("find_text", "")
                desc.ReplaceString = plan.get("replace_text", "")
                doc.replaceAll(desc)
            else:
                raise ValueError(f"Unsupported edit action: {act}")
            save_as(doc, req["out_path"], req.get("kind", "odt"))
            result = {"edited": True, "action": act, "out_path": req["out_path"]}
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
