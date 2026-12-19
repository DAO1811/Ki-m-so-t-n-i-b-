"""Structured content of a document, following the company templates.

SOP: biểu mẫu HD-RISKC-001-BM01 (sections 1–8, 7-column step table).
QĐ / HD: control information + signatures + numbered content sections, as in
the signed QĐ-RISKC-001 and HD-RISKC-001.
"""

import json
import re
from itertools import zip_longest

from django.core.exceptions import ValidationError

from .markup import is_blank

MAX_REVIEWERS = 8
MAX_JSON = 400_000

STEP_FIELDS = ("name", "owner", "time", "description", "forms", "tools", "receiver")
STEP_LABELS = {
    "name": "Bước thực hiện",
    "owner": "Trách nhiệm thực hiện",
    "time": "Thời gian",
    "description": "Mô tả nội dung",
    "forms": "Biểu mẫu sử dụng",
    "tools": "Công cụ thực hiện/đo lường",
    "receiver": "Đơn vị tiếp nhận",
}
TABLES = {
    # prefix: (fields, max rows, max length per cell)
    "reviewers": (("name", "title"), MAX_REVIEWERS, 120),
    "abbreviations": (("abbr", "full", "meaning"), 100, 300),
    "glossary": (("term", "meaning"), 100, 500),
    "steps": (STEP_FIELDS, 100, 3000),
    "forms": (("no", "name", "storage", "unit"), 50, 300),
    "sections": (("heading", "body"), 40, 20000),
}
SOP_TEXTS = {
    "purpose": ("1. Mục đích", 5000),
    "scope": ("2. Phạm vi áp dụng", 5000),
    "audience": ("3. Đối tượng áp dụng", 5000),
    "general_rules": ("5.1. Quy định chung", 10000),
    "process_name": ("Tên quy trình ở mục 5.2", 200),
    "notes": ("6. Lưu ý", 10000),
    "remarks": ("Ghi chú", 10000),
    "flowchart_note": ("8. Lưu đồ quy trình", 2000),
}
DISTRIBUTION = {
    "master": "Lưu bản gốc",
    "online": "Xem online",
    "photo": "Lưu bản photo",
    "training": "Đào tạo",
}
COMMON_TEXTS = {
    "applies_to": ("Dòng áp dụng dưới tên tài liệu", 300),
    "master_unit": ("Đơn vị quản lý bản gốc", 120),
    "related_docs": ("Tài liệu áp dụng cùng", 300),
}
APPLIES_DEFAULT = "Áp dụng cho tất cả phòng ban tại Lemon Digital"
FIRST_EDITION_NOTE = "Ban hành và áp dụng lần đầu."
FORM_TOKEN = re.compile(r"\bBM\s*0*(\d{1,2})\b", re.IGNORECASE)


def default_content(doc_type, department):
    base = {
        "author": {"name": "", "title": ""},
        "reviewers": [],
        "approver": {"name": "", "title": ""},
        "forms": [],
        "applies_to": APPLIES_DEFAULT,
        "master_unit": department.name,
        "related_docs": "N/A",
    }
    if doc_type == "SOP":
        base.update(
            {
                "distribution": {"master": department.name, "online": "", "photo": "", "training": ""},
                "purpose": "",
                "scope": "",
                "audience": "",
                "abbreviations": [],
                "glossary": [],
                "general_rules": "",
                "process_name": "",
                "steps": [],
                "notes": "",
                "remarks": "",
                "flowchart_note": "",
            }
        )
    else:
        base["sections"] = [
            {"heading": "Mục đích", "body": ""},
            {"heading": "Phạm vi áp dụng", "body": ""},
            {"heading": "Nội dung", "body": ""},
        ]
    return base


def _clean(value):
    return str(value or "").replace("\r\n", "\n").replace("\r", "\n").strip()


def _text(post, name, label, limit, errors):
    value = _clean(post.get(name, ""))
    if len(value) > limit:
        errors.append(f"{label}: tối đa {limit} ký tự.")
        value = value[:limit]
    return value


def _rows(post, prefix, errors):
    fields, max_rows, limit = TABLES[prefix]
    columns = [post.getlist(f"{prefix}__{field}") for field in fields]
    rows = []
    for values in zip_longest(*columns, fillvalue=""):
        row = {field: _clean(value) for field, value in zip(fields, values)}
        if not any(row[f] for f in fields if f != "no"):
            continue
        for field in fields:
            cap = 200 if field == "heading" else limit
            if len(row[field]) > cap:
                errors.append(f"Một dòng ở bảng có ô dài quá {cap} ký tự.")
                row[field] = row[field][:cap]
        rows.append(row)
    if len(rows) > max_rows:
        errors.append(f"Bảng tối đa {max_rows} dòng.")
        rows = rows[:max_rows]
    return rows


def _person(post, prefix, errors):
    return {
        "name": _text(post, prefix + "__name", "Họ và tên", 120, errors),
        "title": _text(post, prefix + "__title", "Chức vụ", 120, errors),
    }


def number_forms(rows, issued_max):
    """Keep each form's BM number; new rows continue after the highest one.

    Numbers already issued in an earlier edition are never given to another
    form (QĐ-RISKC-001: codes are not reused).
    """
    used, out = set(), []
    for row in rows:
        raw = row.get("no", "")
        number = int(raw) if str(raw).isdigit() and 0 < int(raw) < 100 else None
        if number in used:
            number = None
        if number:
            used.add(number)
        out.append({**row, "no": number})
    next_no = max([issued_max, *used, 0]) + 1
    for row in out:
        if row["no"] is None:
            row["no"] = next_no
            next_no += 1
    if next_no > 100:
        raise ValidationError("Mỗi tài liệu tối đa 99 biểu mẫu (BM01–BM99).")
    return out


def parse(post, doc_type, issued_max=0):
    """Read the editor form; returns (content, errors)."""
    errors = []
    content = {
        "author": _person(post, "author", errors),
        "approver": _person(post, "approver", errors),
        "reviewers": _rows(post, "reviewers", errors),
    }
    for key, (label, limit) in COMMON_TEXTS.items():
        content[key] = _text(post, key, label, limit, errors)
    try:
        content["forms"] = number_forms(_rows(post, "forms", errors), issued_max)
    except ValidationError as exc:
        errors.extend(exc.messages)
        content["forms"] = []
    if doc_type == "SOP":
        for key, (label, limit) in SOP_TEXTS.items():
            content[key] = _text(post, key, label, limit, errors)
        content["distribution"] = {
            key: _text(post, "distribution__" + key, label, 500, errors)
            for key, label in DISTRIBUTION.items()
        }
        for prefix in ("abbreviations", "glossary", "steps"):
            content[prefix] = _rows(post, prefix, errors)
    else:
        content["sections"] = _rows(post, "sections", errors)
    if len(json.dumps(content, ensure_ascii=False)) > MAX_JSON:
        errors.append("Nội dung quá dài. Hãy tách thành tài liệu hoặc phụ lục riêng.")
    return content, errors


def form_code(document, number):
    return f"{document.code or '[Mã gốc]'}-BM{int(number):02d}"


def checks(edition):
    """Self-check list from HD-RISKC-001 (errors block "trình ký")."""
    doc, content = edition.document, edition.content or {}
    found = []

    def error(text):
        found.append(("error", text))

    def warning(text):
        found.append(("warning", text))

    if not edition.composed:
        return found
    if is_blank(edition.title):
        error("Chưa có tên tài liệu.")
    if is_blank(content.get("author", {}).get("name")):
        error("Chưa ghi người Soạn thảo (họ tên, chức vụ).")
    if is_blank(content.get("approver", {}).get("name")):
        error("Chưa ghi người Phê duyệt (họ tên, chức vụ).")
    if edition.number > 1 and is_blank(edition.change_summary):
        error("Lần ban hành mới phải ghi Nội dung sửa đổi chính (mục Kiểm soát sửa đổi).")
    forms = content.get("forms", [])
    for row in forms:
        if is_blank(row.get("storage")) or is_blank(row.get("unit")):
            warning(
                f"Biểu mẫu BM{int(row['no']):02d}: ghi Hình thức lưu trữ và Đơn vị lưu trữ."
            )
    if doc.doc_type == "SOP":
        for key in ("purpose", "scope", "audience"):
            if is_blank(content.get(key)):
                error(f"Mục {SOP_TEXTS[key][0]} còn trống (ghi N/A nếu không áp dụng).")
        steps = content.get("steps", [])
        if not steps:
            error("Mục 5.2 chưa có bước thực hiện nào.")
        for index, step in enumerate(steps, start=1):
            missing = [
                STEP_LABELS[f] for f in ("name", "owner", "description") if is_blank(step.get(f))
            ]
            if missing:
                error(f"Bước {index}: chưa ghi {', '.join(missing)}.")
            optional = [
                STEP_LABELS[f]
                for f in ("time", "forms", "tools", "receiver")
                if is_blank(step.get(f))
            ]
            if optional:
                warning(
                    f"Bước {index}: chưa ghi {', '.join(optional)} (ghi N/A nếu không áp dụng)."
                )
        used = set()
        for step in steps:
            used.update(int(n) for n in FORM_TOKEN.findall(step.get("forms", "")))
        known = {int(row["no"]) for row in forms}
        for row in forms:
            name = (row.get("name") or "").strip().lower()
            mentioned = int(row["no"]) in used or (
                name and any(name in (s.get("forms") or "").lower() for s in steps)
            )
            if not mentioned:
                warning(
                    f"Biểu mẫu BM{int(row['no']):02d} ở mục 7 chưa được nêu ở bước nào "
                    "trong mục 5.2 (cột Biểu mẫu sử dụng)."
                )
        for number in sorted(used - known):
            warning(f"Mục 5.2 nêu BM{number:02d} nhưng mục 7 chưa có biểu mẫu này.")
        distribution = content.get("distribution", {})
        empty = [label for key, label in DISTRIBUTION.items() if is_blank(distribution.get(key))]
        if empty:
            warning("Kiểm soát phân phối chưa ghi: " + ", ".join(empty) + ".")
        for row in content.get("abbreviations", []):
            if is_blank(row.get("abbr")) or is_blank(row.get("meaning")):
                warning("Có dòng viết tắt thiếu chữ viết tắt hoặc giải nghĩa.")
                break
    else:
        sections = content.get("sections", [])
        if not any(not is_blank(s.get("body")) for s in sections):
            error("Chưa có nội dung (mục nào cũng trống).")
        for index, section in enumerate(sections, start=1):
            if is_blank(section.get("heading")):
                warning(f"Mục {index} chưa có tiêu đề.")
        if is_blank(content.get("master_unit")):
            warning("Chưa ghi Đơn vị quản lý bản gốc.")
    if not doc.code:
        found.append(
            (
                "info",
                "Chưa cấp mã. Người quản lý tài liệu cấp mã trước khi in bản trình ký.",
            )
        )
    return found


def blocking(found):
    return [text for level, text in found if level == "error"]
