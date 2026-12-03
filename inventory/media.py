"""Warehouse attachments: product photos and receipt documents."""

from hashlib import sha256

from django.core.exceptions import ValidationError
from django.db import transaction

from system_storage.files import store_file

from .models import ProductPhoto, ReceiptAttachment


@transaction.atomic
def add_product_photo(product, user, validated, caption=""):
    type(product).objects.select_for_update().get(pk=product.pk)
    existing = ProductPhoto.objects.filter(
        product=product, file__sha256=sha256(validated[0]).hexdigest()
    ).first()
    if existing:
        return existing
    if product.photos.count() >= 5:
        raise ValidationError("Mỗi mã hàng tối đa 5 ảnh.")
    file = store_file(
        validated,
        {"kind": "product", "key": str(product.qr_token), "name": product.sku},
        "anh-hang-hoa-" + sha256(validated[0]).hexdigest()[:12] + ".jpg",
    )
    existing = ProductPhoto.objects.filter(product=product, file=file).first()
    if existing:
        return existing
    if product.photos.count() >= 5:
        raise ValidationError(
            "Mỗi mã hàng tối đa 5 ảnh. Ảnh đã lưu được giữ để đối chiếu."
        )
    return ProductPhoto.objects.create(
        product=product, file=file, uploaded_by=user, caption=caption
    )


@transaction.atomic
def add_receipt_attachment(doc, user, validated, upload_name, **metadata):
    from .models import Document

    doc = Document.objects.select_for_update().get(pk=doc.pk)
    if doc.kind != "IN" or doc.status == "CANCELLED":
        raise ValidationError("Chỉ thêm hồ sơ vào phiếu nhập chưa hủy.")
    from django.core.exceptions import PermissionDenied

    from .access import may_attach
    from .services import documents_for

    if not documents_for(user).filter(pk=doc.pk).exists() or not may_attach(doc, user):
        raise PermissionDenied
    existing = ReceiptAttachment.objects.filter(
        document=doc,
        file__sha256=sha256(validated[0]).hexdigest(),
        voided_at__isnull=True,
    ).first()
    if existing:
        return existing
    if doc.attachments.count() >= 20:
        raise ValidationError("Mỗi đợt nhập tối đa 20 tệp hồ sơ.")
    filename = (
        "".join(
            c
            for c in str(upload_name).replace(chr(92), "/").split("/")[-1]
            if ord(c) >= 32 and ord(c) != 127
        )[:150]
        or "ho-so"
    )
    file = store_file(
        validated,
        {
            "kind": "receipt",
            "key": str(doc.pk),
            "name": f"PK-{doc.pk:06d}",
            "year": str(doc.business_date.year),
        },
        filename,
    )
    existing = ReceiptAttachment.objects.filter(
        document=doc, file=file, voided_at__isnull=True
    ).first()
    if existing:
        return existing
    if doc.attachments.count() >= 20:
        raise ValidationError("Mỗi đợt nhập tối đa 20 tệp hồ sơ.")
    attachment = ReceiptAttachment.objects.create(
        document=doc, file=file, uploaded_by=user, filename=filename, **metadata
    )
    from .services import audit_document

    audit_document(
        doc,
        user,
        "FILE_ADD",
        {
            "attachment": {
                "id": attachment.pk,
                "filename": filename,
                "invoice_number": attachment.invoice_number,
                "sha256": file.sha256,
            }
        },
    )
    return attachment
