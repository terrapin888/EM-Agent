"""B2B operations report exporter (UTF-8-BOM CSV and multi-sheet Excel XLSX).

Generates ready-to-share spreadsheets from stored emails (including urgency,
amount revision signals, and AI summaries) and extracted Todos/Deadlines.
Works with zero external dependencies (pure-stdlib OOXML fallback for .xlsx).
"""

from __future__ import annotations

import csv
import io
import zipfile
from xml.sax.saxutils import escape as xml_escape

from db.tables import Mail, Todo
from utils.mail_signals import compute_urgency, detect_amount_revision

MAIL_HEADERS = [
    "Date",
    "Type",
    "From",
    "Subject",
    "Classification",
    "Urgent",
    "Amount Revision",
    "Detected Amounts",
    "AI Summary",
]

TODO_HEADERS = [
    "Title",
    "Type",
    "Priority",
    "Due Date",
    "Status",
    "Linked Mail ID",
    "Description",
]


def build_operations_report_data(user_email: str) -> tuple[list[list[str]], list[list[str]]]:
    """Collect mail signal rows and todo rows for the given user."""
    mails = (
        Mail.query.filter_by(user_email=user_email)
        .order_by(Mail.date.desc())
        .all()
    )
    todos = (
        Todo.query.filter_by(user_email=user_email)
        .order_by(Todo.date.asc())
        .all()
    )

    mail_rows: list[list[str]] = []
    for m in mails:
        urgency = compute_urgency(m.subject or "", m.body or "")
        rev = detect_amount_revision(m.body or "")
        amounts = f"{rev['previous']} -> {rev['latest']}" if rev else ""
        mail_rows.append([
            m.date.strftime("%Y-%m-%d %H:%M") if m.date else "",
            m.mail_type or "inbox",
            m.from_ or "",
            m.subject or "",
            m.classification or "unknown",
            "YES" if urgency == "urgent" else "NO",
            "YES" if rev else "NO",
            amounts,
            (m.summary or "").replace("\r", " ").replace("\n", " "),
        ])

    todo_rows: list[list[str]] = []
    for t in todos:
        todo_rows.append([
            t.title or "",
            t.type or "task",
            t.priority or "medium",
            t.date.strftime("%Y-%m-%d") if t.date else "",
            t.status or "pending",
            t.mail_id or "",
            (t.event or "").replace("\r", " ").replace("\n", " "),
        ])

    return mail_rows, todo_rows


def export_report_csv(user_email: str) -> bytes:
    """Export operations report as UTF-8 with BOM CSV (opens cleanly in Korean Excel)."""
    mail_rows, todo_rows = build_operations_report_data(user_email)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(MAIL_HEADERS)
    writer.writerows(mail_rows)
    if todo_rows:
        writer.writerow([])
        writer.writerow(TODO_HEADERS)
        writer.writerows(todo_rows)
    return buf.getvalue().encode("utf-8-sig")


def _col_letter(idx: int) -> str:
    """Convert 1-based column index to Excel column letter (1 -> A, 27 -> AA)."""
    out = ""
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        out = chr(65 + rem) + out
    return out


def _build_sheet_xml(headers: list[str], rows: list[list[str]]) -> str:
    all_rows = [headers] + rows
    xml_rows = []
    for r_idx, row in enumerate(all_rows, start=1):
        cells = []
        for c_idx, val in enumerate(row, start=1):
            ref = f"{_col_letter(c_idx)}{r_idx}"
            text = xml_escape(str(val or ""))
            cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{text}</t></is></c>')
        xml_rows.append(f'<row r="{r_idx}">{"".join(cells)}</row>')
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(xml_rows)}</sheetData>'
        '</worksheet>'
    )


def export_report_xlsx(user_email: str) -> bytes:
    """Export operations report as a 2-sheet .xlsx workbook (Mails & Signals + Todos)."""
    mail_rows, todo_rows = build_operations_report_data(user_email)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '<Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '</Types>',
        )
        zf.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            '</Relationships>',
        )
        zf.writestr(
            "xl/workbook.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets>'
            '<sheet name="Mails &amp; Signals" sheetId="1" r:id="rId1"/>'
            '<sheet name="Todos &amp; Deadlines" sheetId="2" r:id="rId2"/>'
            '</sheets>'
            '</workbook>',
        )
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>'
            '</Relationships>',
        )
        zf.writestr("xl/worksheets/sheet1.xml", _build_sheet_xml(MAIL_HEADERS, mail_rows))
        zf.writestr("xl/worksheets/sheet2.xml", _build_sheet_xml(TODO_HEADERS, todo_rows))

    return buf.getvalue()
