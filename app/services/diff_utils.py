"""Word-level diff helper using Python stdlib difflib (zero external deps)."""
import difflib
import re


def compute_word_diff(original: str, suggested: str) -> dict:
    a = re.findall(r"\S+|\s+", original or "")
    b = re.findall(r"\S+|\s+", suggested or "")
    sm = difflib.SequenceMatcher(None, a, b)
    tokens: list[dict] = []
    added = 0
    removed = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            tokens.append({"op": "equal", "text": "".join(a[i1:i2])})
        elif tag in ("replace", "delete"):
            del_txt = "".join(a[i1:i2])
            if del_txt.strip():
                removed += len(del_txt.split())
            tokens.append({"op": "delete", "text": del_txt})
            if tag == "replace":
                ins_txt = "".join(b[j1:j2])
                if ins_txt.strip():
                    added += len(ins_txt.split())
                tokens.append({"op": "insert", "text": ins_txt})
        elif tag == "insert":
            ins_txt = "".join(b[j1:j2])
            if ins_txt.strip():
                added += len(ins_txt.split())
            tokens.append({"op": "insert", "text": ins_txt})
    return {"tokens": tokens, "added_words": added, "removed_words": removed}
