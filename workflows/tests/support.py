from datetime import date
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from pypdf import PdfWriter

from workflows import services
from workflows.models import Department, Edition, Member

ISSUE = date(2026, 11, 2)
EFFECTIVE = date(2026, 11, 4)


def user(username, **extra):
    return get_user_model().objects.create_user(username, password="x", **extra)


def admin(username="qt-admin"):
    return get_user_model().objects.create_superuser(username, password="x")


def member(account, role, *departments):
    row = Member.objects.create(user=account, role=role)
    row.departments.set(departments)
    return row


def department(code="RISKC", name="Kiểm soát nội bộ", **extra):
    return Department.objects.create(code=code, name=name, **extra)


def complete(document, **content):
    """Fill the open edition with everything the template requires."""
    edition = document.editions.get(status__in=Edition.OPEN)
    data = dict(edition.content)
    data["author"] = {"name": "Người Soạn", "title": "Chuyên viên"}
    data["approver"] = {"name": "Người Duyệt", "title": "Giám đốc"}
    if document.doc_type == "SOP":
        data.update(
            {
                "purpose": "Mục đích thử",
                "scope": "Phạm vi thử",
                "audience": "- Phòng thử",
                "steps": [
                    {
                        "name": "Lập phiếu",
                        "owner": "Nhân viên",
                        "time": "Trong ngày",
                        "description": "Lập phiếu đề nghị",
                        "forms": "BM01",
                        "tools": "Phần mềm",
                        "receiver": "Trưởng phòng",
                    }
                ],
                "forms": [
                    {"no": 1, "name": "Phiếu đề nghị", "storage": "File mềm", "unit": "KSNB"}
                ],
                "distribution": {
                    "master": "KSNB",
                    "online": "Tất cả",
                    "photo": "Kho",
                    "training": "Kho",
                },
            }
        )
    else:
        data["sections"] = [{"heading": "Quy ước", "body": "Nội dung thử"}]
    data.update(content)
    edition.content = data
    edition.save()
    return edition


def issued(account, dept, doc_type="SOP", title="Quy trình thử"):
    document = services.create_document(
        account, doc_type=doc_type, department_id=dept.pk, title=title
    )
    complete(document)
    services.submit(document.pk, account)
    services.assign_code(document.pk, account)
    services.issue(document.pk, account, issue_date=ISSUE, effective_date=EFFECTIVE)
    document.refresh_from_db()
    return document


def pdf_upload(name="ban-ky.pdf"):
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    output = BytesIO()
    writer.write(output)
    return SimpleUploadedFile(name, output.getvalue(), content_type="application/pdf")


def docx_upload(name="bieu-mau.docx", *, macro=False):
    import zipfile

    output = BytesIO()
    with zipfile.ZipFile(output, "w") as package:
        main = (
            "application/vnd.ms-word.document.macroEnabled.main+xml"
            if macro
            else "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
        )
        package.writestr(
            "[Content_Types].xml",
            f'<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Override PartName="/word/document.xml" ContentType="{main}"/></Types>',
        )
        package.writestr("word/document.xml", "<w:document/>")
        if macro:
            package.writestr("word/vbaProject.bin", b"\x00\x01")
    return SimpleUploadedFile(name, output.getvalue())
