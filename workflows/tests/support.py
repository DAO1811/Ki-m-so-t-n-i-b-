from datetime import date
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from pypdf import PdfWriter

from workflows import services
from workflows.models import Department, Edition, Member, Signer

ISSUE = date(2026, 11, 2)
EFFECTIVE = date(2026, 11, 4)


def user(username, **extra):
    return get_user_model().objects.create_user(username, password="x", **extra)


def admin(username="qt-admin"):
    return get_user_model().objects.create_superuser(username, password="x")


def member(account, role, *departments, can_approve=False):
    row = Member.objects.create(user=account, role=role, can_approve=can_approve)
    row.departments.set(departments)
    return row


def department(code="RISKC", name="Kiểm soát nội bộ", **extra):
    return Department.objects.create(code=code, name=name, **extra)


def _account(username, first_name, **row):
    account = get_user_model().objects.filter(username=username).first()
    if account is None:
        account = user(username, first_name=first_name)
        member(account, Member.VIEWER, **row)
    return account


def reviewer(username="qt-soat"):
    """A member who can be chosen as "Kiểm soát"."""
    return _account(username, "Soát Xét")


def director(username="qt-giamdoc"):
    """A member marked "Được phê duyệt tài liệu"."""
    return _account(username, "Giám Đốc", can_approve=True)


def sign(document, *, reviewers=None, approver=None):
    """Choose who reviews and approves the open edition (the author stays)."""
    edition = document.editions.get(status__in=Edition.OPEN)
    edition.signers.exclude(role=Signer.AUTHOR).delete()
    if reviewers is None:
        reviewers = [reviewer()] if document.doc_type == "SOP" else []
    for position, account in enumerate(reviewers):
        name, title = services.person(account)
        Signer.objects.create(
            edition=edition,
            role=Signer.REVIEWER,
            user=account,
            name=name,
            title=title,
            position=position,
        )
    account = approver or director()
    name, title = services.person(account)
    Signer.objects.create(
        edition=edition, role=Signer.APPROVER, user=account, name=name, title=title
    )
    return edition


def complete(document, *, signers=True, **content):
    """Fill the open edition with everything the template requires."""
    edition = document.editions.get(status__in=Edition.OPEN)
    data = dict(edition.content)
    if document.doc_type == "SOP":
        data.update(
            {
                "purpose": "Mục đích thử",
                "scope": "Phạm vi thử",
                "audience": {"names": ["Kiểm soát nội bộ"], "all": False, "note": ""},
                "steps": [
                    {
                        "name": "Lập phiếu",
                        "owner": ["Nhân viên"],
                        "time": "Trong ngày",
                        "description": "Lập phiếu đề nghị",
                        "forms": ["BM01"],
                        "tools": "Phần mềm",
                        "receiver": ["Trưởng phòng"],
                    }
                ],
                "forms": [
                    {"no": 1, "name": "Phiếu đề nghị", "storage": "File mềm", "unit": "Kiểm soát nội bộ"}
                ],
            }
        )
    else:
        data["sections"] = [{"heading": "Quy ước", "body": "Nội dung thử"}]
    data.update(content)
    edition.content = data
    edition.save()
    if signers:
        sign(document)
    return edition


def pass_review(document, author):
    """Send for review, every reviewer accepts, the approver approves."""
    services.submit(document.pk, author)
    edition = document.editions.get(status__in=Edition.OPEN)
    for row in edition.signers.filter(role=Signer.REVIEWER).select_related("user"):
        services.review(document.pk, row.user, accept=True)
    approver = edition.signers.get(role=Signer.APPROVER).user
    services.approve(document.pk, approver, accept=True)
    document.refresh_from_db()
    return document


def issued(account, dept, doc_type="SOP", title="Quy trình thử"):
    document = services.create_document(
        account, doc_type=doc_type, department_id=dept.pk, title=title
    )
    complete(document)
    pass_review(document, account)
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
