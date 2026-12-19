"""Structured content of a document, following the company templates.

SOP: biểu mẫu HD-RISKC-001-BM01 (sections 1–8, 7-column step table).
QĐ / HD: control information + signatures + numbered content sections, as in
the signed QĐ-RISKC-001 and HD-RISKC-001.

Fields that refer to data the software already has are chosen, not typed
(owner, 19/12/2026): departments, the document's own forms, other documents'
codes and the storage forms. They are stored as the chosen text (department
name, code), so an issued edition keeps what was approved even if a name
changes later. Values typed before v135-thu2 are read as free text.
"""

import json
import re
from itertools import zip_longest

from django.core.exceptions import ValidationError

from .markup import is_blank

MAX_JSON = 400_000
STEP_FIELDS = ("name", "owner", "time", "description", "forms", "tools", "receiver")
# Step cells holding a list of chosen items (posted one per line).
STEP_LISTS = ("owner", "forms", "receiver")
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
    "abbreviations": (("abbr", "full", "meaning"), 100, 300),
    "glossary": (("term", "meaning"), 100, 500),
    "steps": (STEP_FIELDS, 100, 3000),
    "forms": (("no", "name", "storage", "unit"), 50, 300),
    "sections": (("heading", "body"), 40, 20000),
}
SOP_TEXTS = {
    "purpose": ("1. Mục đích", 5000),
    "scope": ("2. Phạm vi áp dụng", 5000),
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
# "Hình thức lưu trữ" of a form (biểu mẫu BM01 shows "Online", "File cứng").
STORAGE_CHOICES = (
    "Online",
    "File cứng",
    "File mềm",
    "File cứng và Online",
    "File cứng và file mềm",
)
ALL_DEPARTMENTS = "Tất cả phòng ban"
COMPANY = "Lemon Digital"
FIRST_EDITION_NOTE = "Ban hành và áp dụng lần đầu."
FORM_TOKEN = re.compile(r"\bBM\s*0*(\d{1,2})\b", re.IGNORECASE)
NA = "N/A"


def _clean(value):
    return str(value or "").replace("\r\n", "\n").replace("\r", "\n").strip()


def _line(value, limit=300):
    return " ".join(str(value or "").split())[:limit]


# ------------------------------------------------------------ value shapes


def dept_list(value, known=()):
    """A list of departments: {"names": [...], "all": bool, "note": text}.

    Text typed before v135-thu2 becomes the names when every part is a known
    department, otherwise it is kept as the note.
    """
    if isinstance(value, dict):
        names = [_line(n, 120) for n in value.get("names") or []]
        return {
            "names": list(dict.fromkeys(n for n in names if n)),
            "all": bool(value.get("all")),
            "note": _clean(value.get("note"))[:500],
        }
    text = _clean(value)
    parts = [p.strip(" -•\t") for p in re.split(r"[,;\n]", text)]
    parts = [p for p in parts if p]
    if parts and known and all(p in known for p in parts):
        return {"names": list(dict.fromkeys(parts)), "all": False, "note": ""}
    return {"names": [], "all": False, "note": text}


def dept_parts(value):
    """Lines to show: "Tất cả phòng ban" and/or the names, then the note."""
    value = dept_list(value)
    parts = ([ALL_DEPARTMENTS] if value["all"] else []) + value["names"]
    return parts, value["note"]


def dept_text(value, sep=", "):
    parts, note = dept_parts(value)
    return sep.join(parts + ([note] if note else []))


def dept_blank(value):
    value = dept_list(value)
    return not value["names"] and not value["all"] and is_blank(value["note"])


def items(value):
    """Chosen items of a step cell (a list; older content: one text)."""
    if isinstance(value, (list, tuple)):
        return [x for x in (_line(v) for v in value) if x]
    text = _clean(value)
    return [text] if text else []


def form_numbers(values):
    """BM numbers named in a step's "Biểu mẫu sử dụng"."""
    numbers = set()
    for value in items(values):
        numbers.update(int(n) for n in FORM_TOKEN.findall(value))
    return numbers


def codes(value):
    """"Tài liệu áp dụng cùng": codes chosen (older content: one text)."""
    if isinstance(value, (list, tuple)):
        return [x for x in (_line(v, 60) for v in value) if x and x != NA]
    text = _clean(value)
    return [] if not text or text.upper() == NA else [text]


def default_content(doc_type, department, master=None):
    base = {"forms": [], "related_docs": []}
    if doc_type == "SOP":
        base.update(
            {
                "distribution": {
                    "master": {"names": [master or department.name], "all": False, "note": ""},
                    "online": {"names": [], "all": True, "note": ""},
                    "photo": {"names": [department.name], "all": False, "note": ""},
                    "training": {"names": [department.name], "all": False, "note": ""},
                },
                "purpose": "",
                "scope": "",
                "audience": {"names": [department.name], "all": False, "note": ""},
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
        base.update(
            {
                "applies_to": {"names": [], "all": True, "note": ""},
                "master_unit": master or department.name,
                "sections": [
                    {"heading": "Mục đích", "body": ""},
                    {"heading": "Phạm vi áp dụng", "body": ""},
                    {"heading": "Nội dung", "body": ""},
                ],
            }
        )
    return base


# ----------------------------------------------------------------- parsing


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
        row = {}
        for field, value in zip(fields, values):
            if prefix == "steps" and field in STEP_LISTS:
                row[field] = [_line(v) for v in _clean(value).split("\n") if _line(v)][:20]
            else:
                row[field] = _clean(value)
        if not any(row[f] for f in fields if f != "no"):
            continue
        for field in fields:
            cap = 200 if field == "heading" else limit
            if isinstance(row[field], str) and len(row[field]) > cap:
                errors.append(f"Một dòng ở bảng có ô dài quá {cap} ký tự.")
                row[field] = row[field][:cap]
        rows.append(row)
    if len(rows) > max_rows:
        errors.append(f"Bảng tối đa {max_rows} dòng.")
        rows = rows[:max_rows]
    return rows


def _departments(post, prefix, allowed, errors, *, single=False):
    names = [_line(n, 120) for n in post.getlist(prefix + "__names")]
    names = list(dict.fromkeys(n for n in names if n))
    unknown = [n for n in names if n not in allowed]
    if unknown:
        errors.append("Phòng ban không có trong danh sách: " + ", ".join(unknown) + ".")
        names = [n for n in names if n in allowed]
    everyone = not single and post.get(prefix + "__all") == "1"
    if single:
        names = names[:1]
    return {
        "names": [] if everyone else names,
        "all": everyone,
        "note": _text(post, prefix + "__note", "Ghi thêm", 500, errors),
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


def parse(post, doc_type, issued_max=0, *, departments=(), documents=(), keep=None):
    """Read the editor form; returns (content, errors).

    departments: names that may be chosen; documents: codes that may be
    chosen; keep: the stored content, whose values stay valid even if a name
    has since changed (so saving never silently drops them).
    """
    errors = []
    keep = keep or {}
    allowed = set(departments) | _kept_names(keep)
    content = {}
    try:
        forms = number_forms(_rows(post, "forms", errors), issued_max)
    except ValidationError as exc:
        errors.extend(exc.messages)
        forms = []
    kept_storage = {row.get("storage") for row in keep.get("forms") or []}
    for row in forms:
        if row["storage"] and row["storage"] not in STORAGE_CHOICES + tuple(kept_storage):
            errors.append(f"Biểu mẫu BM{row['no']:02d}: chọn Hình thức lưu trữ trong danh sách.")
            row["storage"] = ""
        if row["unit"] and row["unit"] not in allowed:
            errors.append(f"Biểu mẫu BM{row['no']:02d}: chọn Đơn vị lưu trữ trong danh sách phòng ban.")
            row["unit"] = ""
    content["forms"] = forms
    allowed_codes = set(documents) | set(codes(keep.get("related_docs")))
    related = []
    for raw in post.getlist("related_docs"):  # the picker posts one code per line
        related.extend(_line(c, 60) for c in str(raw).split("\n"))
    related = list(dict.fromkeys(c for c in related if c and c != NA))
    if any(c not in allowed_codes for c in related):
        errors.append("Tài liệu áp dụng cùng: chọn tài liệu có trong phần mềm.")
        related = [c for c in related if c in allowed_codes]
    content["related_docs"] = related
    if doc_type == "SOP":
        for key, (label, limit) in SOP_TEXTS.items():
            content[key] = _text(post, key, label, limit, errors)
        content["distribution"] = {
            key: _departments(
                post, "distribution__" + key, allowed, errors, single=key == "master"
            )
            for key in DISTRIBUTION
        }
        content["audience"] = _departments(post, "audience", allowed, errors)
        for prefix in ("abbreviations", "glossary", "steps"):
            content[prefix] = _rows(post, prefix, errors)
        _step_choices(content["steps"], forms, keep, errors)
    else:
        content["applies_to"] = _departments(post, "applies_to", allowed, errors)
        master = _line(post.get("master_unit", ""), 120)
        if master and master not in allowed:
            errors.append("Đơn vị quản lý bản gốc: chọn phòng ban trong danh sách.")
            master = ""
        content["master_unit"] = master
        content["sections"] = _rows(post, "sections", errors)
    if len(json.dumps(content, ensure_ascii=False)) > MAX_JSON:
        errors.append("Nội dung quá dài. Hãy tách thành tài liệu hoặc phụ lục riêng.")
    return content, errors


def _step_choices(steps, forms, keep, errors):
    """Step cells chosen from lists: "N/A" alone, and only the forms listed
    in section 7 (values saved earlier are kept as they were)."""
    known = {f"BM{int(row['no']):02d}" for row in forms}
    kept = {v for step in keep.get("steps") or [] for v in items(step.get("forms"))}
    for index, step in enumerate(steps, start=1):
        for key in STEP_LISTS:
            values = step.get(key) or []
            if NA in values and len(values) > 1:
                step[key] = values = [v for v in values if v != NA]
        unknown = [v for v in step["forms"] if v != NA and v not in known | kept]
        if unknown:
            errors.append(
                f"Bước {index}: Biểu mẫu sử dụng chọn trong danh sách biểu mẫu ở mục 7 "
                "hoặc N/A."
            )
            step["forms"] = [v for v in step["forms"] if v not in unknown]


def _kept_names(content):
    names = set()
    for value in list((content.get("distribution") or {}).values()) + [
        content.get("audience"),
        content.get("applies_to"),
    ]:
        if isinstance(value, dict):
            names.update(value.get("names") or [])
    names.add(content.get("master_unit") or "")
    names.update(row.get("unit") or "" for row in content.get("forms") or [])
    names.discard("")
    return names


def form_code(document, number):
    return f"{document.code or '[Mã gốc]'}-BM{int(number):02d}"


# ------------------------------------------------------------------ checks


def signer_problems(document, signers):
    """Errors about the signature table (who writes, reviews, approves)."""
    from . import access
    from .models import Signer

    found = []
    by_role = {role: [s for s in signers if s.role == role] for role, _ in Signer.ROLES}
    if not by_role[Signer.AUTHOR]:
        found.append("Chưa chọn người Soạn thảo.")
    if document.doc_type == "SOP" and not by_role[Signer.REVIEWER]:
        found.append("Quy trình cần ít nhất một người Kiểm soát.")
    if not by_role[Signer.APPROVER]:
        found.append("Chưa chọn người Phê duyệt.")
    typed = [s.name for s in signers if s.user_id is None]
    if typed:
        found.append(
            "Chọn tài khoản cho người ký đã ghi tay trước đây: " + ", ".join(typed) + "."
        )
    users = {role: [s.user_id for s in rows if s.user_id] for role, rows in by_role.items()}
    if len(set(users[Signer.REVIEWER])) != len(users[Signer.REVIEWER]) or len(
        set(users[Signer.AUTHOR])
    ) != len(users[Signer.AUTHOR]):
        found.append("Một người được chọn hai lần ở cùng vai trò.")
    if set(users[Signer.AUTHOR]) & set(users[Signer.REVIEWER] + users[Signer.APPROVER]):
        found.append("Người Soạn thảo không được đồng thời Kiểm soát hoặc Phê duyệt.")
    if set(users[Signer.APPROVER]) & set(users[Signer.REVIEWER]):
        found.append("Người Phê duyệt không được đồng thời Kiểm soát.")
    for signer in signers:
        if signer.user_id and not access.eligible(signer.role, signer.user, document):
            found.append(
                f"{signer.name} không còn quyền {signer.get_role_display()} tài liệu này "
                "(tài khoản bị khóa, bị gỡ khỏi phân hệ hoặc đổi vai trò). Chọn người khác."
            )
    return found


def checks(edition, signers=None):
    """Self-check list from HD-RISKC-001 (errors block sending for review)."""
    doc, content = edition.document, edition.content or {}
    found = []

    def error(text):
        found.append(("error", text))

    def warning(text):
        found.append(("warning", text))

    if not edition.composed:
        return found
    if signers is None:
        signers = list(edition.signers.select_related("user"))
    if is_blank(edition.title):
        error("Chưa có tên tài liệu.")
    for text in signer_problems(doc, signers):
        error(text)
    if edition.number > 1 and is_blank(edition.change_summary):
        error("Lần ban hành mới phải ghi Nội dung sửa đổi chính (mục Kiểm soát sửa đổi).")
    forms = content.get("forms", [])
    for row in forms:
        if is_blank(row.get("storage")) or is_blank(row.get("unit")):
            warning(f"Biểu mẫu BM{int(row['no']):02d}: chọn Hình thức lưu trữ và Đơn vị lưu trữ.")
    if doc.doc_type == "SOP":
        for key in ("purpose", "scope"):
            if is_blank(content.get(key)):
                error(f"Mục {SOP_TEXTS[key][0]} còn trống (ghi N/A nếu không áp dụng).")
        if dept_blank(content.get("audience")):
            error("Mục 3. Đối tượng áp dụng: chọn bộ phận áp dụng.")
        steps = content.get("steps", [])
        if not steps:
            error("Mục 5.2 chưa có bước thực hiện nào.")
        for index, step in enumerate(steps, start=1):
            missing = [STEP_LABELS["name"]] if is_blank(step.get("name")) else []
            if not items(step.get("owner")):
                missing.append(STEP_LABELS["owner"])
            if is_blank(step.get("description")):
                missing.append(STEP_LABELS["description"])
            if missing:
                error(f"Bước {index}: chưa ghi {', '.join(missing)}.")
            optional = [
                STEP_LABELS[f]
                for f in ("time", "forms", "tools", "receiver")
                if not items(step.get(f))
            ]
            if optional:
                warning(f"Bước {index}: chưa ghi {', '.join(optional)} (chọn N/A nếu không áp dụng).")
        used = set()
        for step in steps:
            used.update(form_numbers(step.get("forms")))
        known = {int(row["no"]) for row in forms}
        for row in forms:
            name = (row.get("name") or "").strip().lower()
            mentioned = int(row["no"]) in used or (
                name
                and any(name in " ".join(items(s.get("forms"))).lower() for s in steps)
            )
            if not mentioned:
                warning(
                    f"Biểu mẫu BM{int(row['no']):02d} ở mục 7 chưa được chọn ở bước nào "
                    "trong mục 5.2 (cột Biểu mẫu sử dụng)."
                )
        for number in sorted(used - known):
            error(
                f"Mục 5.2 chọn BM{number:02d} nhưng mục 7 không có biểu mẫu này "
                "(đã xóa hoặc đổi). Chọn lại biểu mẫu ở bước đó."
            )
        distribution = content.get("distribution", {})
        empty = [label for key, label in DISTRIBUTION.items() if dept_blank(distribution.get(key))]
        if empty:
            warning("Kiểm soát phân phối chưa chọn: " + ", ".join(empty) + ".")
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
            warning("Chưa chọn Đơn vị quản lý bản gốc.")
    if not doc.code:
        found.append(
            (
                "info",
                "Mã tài liệu được cấp tự động khi người Phê duyệt duyệt (sau khi Kiểm soát đồng ý).",
            )
        )
    return found


def blocking(found):
    return [text for level, text in found if level == "error"]
