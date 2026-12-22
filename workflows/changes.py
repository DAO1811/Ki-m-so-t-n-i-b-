"""What changed in a document between two versions, for the people who check
it: the text sent the previous time (after "Yêu cầu sửa"), or the edition
issued before (a revision), against the text now.

Each "Gửi trình duyệt" keeps a copy of what was sent (EditionEvent.snapshot),
so the comparison is with what the reviewers actually saw.
"""

import difflib
import re

from django.utils.html import escape
from django.utils.safestring import mark_safe

from .content import (
    ALL_DEPARTMENTS,
    DISTRIBUTION,
    NA,
    SOP_TEXTS,
    STEP_FIELDS,
    STEP_LABELS,
    codes,
)
from .models import Signer

ROLE_LABELS = {
    Signer.AUTHOR: "Soạn thảo",
    Signer.REVIEWER: "Kiểm soát",
    Signer.APPROVER: "Phê duyệt",
}
# Words (with combining accents, for text typed as decomposed Unicode),
# punctuation marks one by one, and the spaces between them: "tế." and
# "tế," then differ only by the mark, not by the whole word.
TOKENS = re.compile(r"\s+|[\w\u0300-\u036f]+|[^\w\s]")
WORD = re.compile(r"[\w\u0300-\u036f]+")
# Word marks cost (words before) x (words after); beyond this the whole text
# is shown before / after (very long sections rewritten from scratch).
WORD_LIMIT = 1_500_000
CONTEXT = 12  # unchanged words kept around a change
ROW_TABLES = {
    "abbreviations": (
        ("abbr", "full", "meaning"),
        {"abbr": "Viết tắt", "full": "Tiếng Anh đầy đủ", "meaning": "Giải nghĩa"},
    ),
    "glossary": (("term", "meaning"), {"term": "Thuật ngữ", "meaning": "Dịch nghĩa"}),
    "steps": (STEP_FIELDS, STEP_LABELS),
    "forms": (
        ("no", "name", "storage", "unit"),
        {
            "no": "Số biểu mẫu",
            "name": "Tên biểu mẫu",
            "storage": "Hình thức lưu trữ",
            "unit": "Đơn vị lưu trữ",
        },
    ),
    "sections": (("heading", "body"), {"heading": "Tiêu đề", "body": "Nội dung"}),
}


def snapshot(edition, signers=None):
    """The version of an edition that people check (kept when it is sent)."""
    rows = list(signers) if signers is not None else list(edition.signers.all())
    rank = {role: n for n, role in enumerate(ROLE_LABELS)}
    rows.sort(key=lambda s: (rank.get(s.role, 9), s.position, s.pk or 0))
    return {
        "title": edition.title or "",
        "change_pages": edition.change_pages or "",
        "change_summary": edition.change_summary or "",
        "signers": [[s.role, s.name or "", s.title or ""] for s in rows],
        "content": edition.content or {},
    }


def compare(old, new, doc_type, *, change_control=True):
    """[{"label": section, "items": [{"what": str, "html": safe}]}], in the
    order of the document. Nothing changed: [].

    change_control=False leaves out "Kiểm soát sửa đổi" (the pages and the
    summary of this edition's changes): against an earlier issued edition it
    always differs and says nothing about the content."""
    old, new = old or {}, new or {}
    a, b = old.get("content") or {}, new.get("content") or {}
    out = []

    def add(label, items):
        if items:
            out.append({"label": label, "items": items})

    add("Tên tài liệu", _text("", old.get("title"), new.get("title")))
    add("Người ký", _signers(old.get("signers") or [], new.get("signers") or []))
    if change_control:
        add(
            "Kiểm soát sửa đổi",
            _text("Trang sửa đổi", old.get("change_pages"), new.get("change_pages"))
            + _text(
                "Nội dung sửa đổi chính", old.get("change_summary"), new.get("change_summary")
            ),
        )
    if doc_type == "SOP":
        distribution = []
        for key, label in DISTRIBUTION.items():
            distribution += _text(
                label,
                _departments((a.get("distribution") or {}).get(key)),
                _departments((b.get("distribution") or {}).get(key)),
            )
        add("Kiểm soát phân phối", distribution)
        for key in ("purpose", "scope"):
            add(SOP_TEXTS[key][0], _text("", a.get(key), b.get(key)))
        add(
            "3. Đối tượng áp dụng",
            _text("", _departments(a.get("audience")), _departments(b.get("audience"))),
        )
        add("4.1. Các chữ viết tắt", _rows("abbreviations", a, b))
        add("4.2. Phiên dịch ngôn ngữ", _rows("glossary", a, b))
        add(SOP_TEXTS["general_rules"][0], _text("", a.get("general_rules"), b.get("general_rules")))
        add(SOP_TEXTS["process_name"][0], _text("", a.get("process_name"), b.get("process_name")))
        add("5.2. Các bước thực hiện", _rows("steps", a, b))
        add(SOP_TEXTS["notes"][0], _text("", a.get("notes"), b.get("notes")))
        add("7. Biểu mẫu sử dụng", _rows("forms", a, b))
        add(SOP_TEXTS["remarks"][0], _text("", a.get("remarks"), b.get("remarks")))
        add(
            SOP_TEXTS["flowchart_note"][0],
            _text("", a.get("flowchart_note"), b.get("flowchart_note")),
        )
    else:
        add(
            "Áp dụng cho",
            _text("", _departments(a.get("applies_to")), _departments(b.get("applies_to"))),
        )
        add("Đơn vị quản lý bản gốc", _text("", a.get("master_unit"), b.get("master_unit")))
        add(
            "Tài liệu áp dụng cùng",  # as printed: nothing chosen reads "N/A"
            _text(
                "", ", ".join(codes(a.get("related_docs"))), ", ".join(codes(b.get("related_docs")))
            ),
        )
        add("Nội dung", _rows("sections", a, b))
        add("Biểu mẫu sử dụng", _rows("forms", a, b))
    return out


def count(sections):
    return sum(len(section["items"]) for section in sections)


# ------------------------------------------------------------------ pieces


def _joined(value, sep=", "):
    if isinstance(value, (list, tuple)):
        return sep.join(str(v) for v in value if str(v).strip())
    return str(value or "")


def _departments(value):
    """{"names", "all", "note"} as it reads on paper."""
    if not isinstance(value, dict):
        return _joined(value)
    names = ALL_DEPARTMENTS if value.get("all") else _joined(value.get("names"))
    note = str(value.get("note") or "").strip()
    return f"{names} ({note})" if note and names else names or note


def _same(old, new):
    """Equal as read: spaces aside, and "N/A" typed is the "N/A" printed for
    a field left empty."""
    return _plain(old) == _plain(new)


def _plain(value):
    text = " ".join(str(value or "").split())
    return "" if text.upper() == NA else text


def _text(what, old, new):
    old, new = str(old or ""), str(new or "")
    if _same(old, new):
        return []
    return [{"what": what, "html": words(old, new)}]


def words(old, new):
    """The new text with removed words struck out and added words marked."""
    a, b = TOKENS.findall(old), TOKENS.findall(new)
    if not a:
        return mark_safe(f"<ins>{escape(new)}</ins>")
    if not b:
        return mark_safe(f"<del>{escape(old)}</del>")
    if len(a) * len(b) > WORD_LIMIT:
        return mark_safe(f"<del>{escape(old)}</del> <ins>{escape(new)}</ins>")
    opcodes = difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
    # Only spaces or marks in common between two changes is no real match:
    # "Ban hành và áp dụng" → "Bổ sung nguyên tắc" reads as one phrase
    # replaced, not as words struck out and added in turn around the spaces.
    runs = []  # [equal?, old tokens, new tokens]
    for n, (tag, i1, i2, j1, j2) in enumerate(opcodes):
        same = tag == "equal" and not (0 < n < len(opcodes) - 1 and _no_word(a[i1:i2]))
        if not same and runs and not runs[-1][0]:
            runs[-1][1] += a[i1:i2]
            runs[-1][2] += b[j1:j2]
        else:
            runs.append([same, a[i1:i2], b[j1:j2]])
    parts = []
    for n, (same, before, after) in enumerate(runs):
        if same:
            parts.append(_context(before, first=n == 0, last=n == len(runs) - 1))
            continue
        if before:
            parts.append(f"<del>{escape(''.join(before))}</del>")
        if after:
            parts.append(f"<ins>{escape(''.join(after))}</ins>")
    return mark_safe("".join(parts))


def _no_word(tokens):
    return not any(WORD.fullmatch(token) for token in tokens)


def _context(tokens, *, first, last):
    """Unchanged words between changes; long runs are shortened with "…"."""
    keep = CONTEXT * 2  # tokens: words, marks and the spaces between them
    if len(tokens) <= keep * 2 + 1:
        return escape("".join(tokens))
    head = "" if first else escape("".join(tokens[:keep]))
    tail = "" if last else escape("".join(tokens[-keep:]))
    return f"{head}<span class=\"pt-gap\">…</span>{tail}"


def _signers(old, new):
    items = []
    for role, label in ROLE_LABELS.items():
        before = [_person(row) for row in old if row and row[0] == role]
        after = [_person(row) for row in new if row and row[0] == role]
        if before == after:
            continue
        removed = [p for p in before if p not in after]
        added = [p for p in after if p not in before]
        parts = [f"<del>{escape(p)}</del>" for p in removed]
        parts += [f"<ins>{escape(p)}</ins>" for p in added]
        if not parts:
            parts = [escape("Đổi thứ tự: " + "; ".join(after))]
        items.append({"what": label, "html": mark_safe(" ".join(parts))})
    return items


def _person(row):
    name = str(row[1] if len(row) > 1 else "").strip()
    title = str(row[2] if len(row) > 2 else "").strip()
    return f"{name} – {title}" if title else name


def _cell(value):
    return _joined(value, "; ") if isinstance(value, (list, tuple)) else str(value or "")


def _rows(table, a, b):
    """Rows added, removed or changed (cell by cell), matched in order."""
    fields, labels = ROW_TABLES[table]
    before = [r for r in (a.get(table) or []) if isinstance(r, dict)]
    after = [r for r in (b.get(table) or []) if isinstance(r, dict)]
    key_a = [tuple(" ".join(_cell(r.get(f)).split()) for f in fields) for r in before]
    key_b = [tuple(" ".join(_cell(r.get(f)).split()) for f in fields) for r in after]
    items = []
    matcher = difflib.SequenceMatcher(None, key_a, key_b, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        pairs = min(i2 - i1, j2 - j1) if tag == "replace" else 0
        for k in range(pairs):
            old_row, new_row = before[i1 + k], after[j1 + k]
            for field in fields:
                old_cell, new_cell = _cell(old_row.get(field)), _cell(new_row.get(field))
                if not _same(old_cell, new_cell):
                    name = _row_name(table, new_row, j1 + k)
                    items.append(
                        {
                            "what": f"{name[:1].upper()}{name[1:]} – {labels[field]}",
                            "html": words(old_cell, new_cell),
                        }
                    )
        for i in range(i1 + pairs, i2):
            items.append(
                {
                    "what": f"Bỏ {_row_name(table, before[i], i)}",
                    "html": mark_safe(f"<del>{escape(_summary(before[i], fields, labels))}</del>"),
                }
            )
        for j in range(j1 + pairs, j2):
            items.append(
                {
                    "what": f"Thêm {_row_name(table, after[j], j)}",
                    "html": mark_safe(f"<ins>{escape(_summary(after[j], fields, labels))}</ins>"),
                }
            )
    return items


def _row_name(table, row, index):
    n = index + 1
    if table == "steps":
        name = str(row.get("name") or "").strip()
        return f"bước {n}" + (f" “{name[:80]}”" if name else "")
    if table == "forms":
        no = str(row.get("no") or "").strip()
        name = str(row.get("name") or "").strip()
        label = f"BM{int(no):02d}" if no.isdigit() else f"biểu mẫu dòng {n}"
        return label + (f" “{name[:80]}”" if name else "")
    if table == "sections":
        heading = str(row.get("heading") or "").strip()
        return f"mục {n}" + (f" “{heading[:80]}”" if heading else "")
    key = str(row.get("abbr") or row.get("term") or "").strip()
    return f"“{key[:80]}”" if key else f"dòng {n}"


def _summary(row, fields, labels):
    return " · ".join(
        f"{labels[field]}: {_cell(row.get(field))}"
        for field in fields
        if _cell(row.get(field)).strip()
    )
