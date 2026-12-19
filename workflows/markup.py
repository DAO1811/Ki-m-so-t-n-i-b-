"""Very small, safe text formatting for document content.

Everything typed is HTML-escaped first; only these marks become formatting:

- a line starting with "- ", "+ " or "• "   -> bullet item
- a line starting with "|"                   -> table row ("| a | b |");
  a second row of dashes ("|---|---|") makes the first row a header
- **đậm** and *nghiêng*
- every other line is its own paragraph (numbering such as "1." or "a)" is
  kept exactly as typed).
"""

import re

from django.utils.html import escape
from django.utils.safestring import mark_safe

BULLET = re.compile(r"^\s*(?:[-+•])\s+(.*)$")
SEPARATOR = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)*\|?\s*$")
BOLD = re.compile(r"\*\*(?=\S)([^<>]+?)(?<=\S)\*\*")
# Never spans a tag made above (escaped text has no raw < or >).
ITALIC = re.compile(r"(?<![\*\w])\*(?=[^\s*])([^<>]+?)(?<=[^\s*])\*(?![\*\w])")


def inline(text):
    html = escape(text)
    html = BOLD.sub(r"<strong>\1</strong>", html)
    return ITALIC.sub(r"<em>\1</em>", html)


def _cells(line):
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [cell.strip() for cell in line.split("|")]


def _table(rows):
    header = None
    if len(rows) > 1 and SEPARATOR.match(rows[1]):
        header, rows = _cells(rows[0]), rows[2:]
    body = [_cells(row) for row in rows if not SEPARATOR.match(row)]
    width = max([len(header or [])] + [len(r) for r in body] + [1])
    out = ['<table class="pt-text-table">']
    if header:
        out.append(
            "<thead><tr>"
            + "".join(
                f"<th>{inline(c)}</th>" for c in header + [""] * (width - len(header))
            )
            + "</tr></thead>"
        )
    out.append("<tbody>")
    for row in body:
        out.append(
            "<tr>"
            + "".join(f"<td>{inline(c)}</td>" for c in row + [""] * (width - len(row)))
            + "</tr>"
        )
    out.append("</tbody></table>")
    return "".join(out)


def render(text):
    lines = str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        if line.lstrip().startswith("|"):
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                rows.append(lines[i])
                i += 1
            out.append(_table(rows))
            continue
        if BULLET.match(line):
            items = []
            while i < len(lines) and BULLET.match(lines[i]):
                items.append(f"<li>{inline(BULLET.match(lines[i]).group(1))}</li>")
                i += 1
            out.append("<ul>" + "".join(items) + "</ul>")
            continue
        out.append(f"<p>{inline(line.strip())}</p>")
        i += 1
    return mark_safe("".join(out))


def is_blank(text):
    return not str(text or "").strip()
