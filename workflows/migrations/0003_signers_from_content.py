from django.conf import settings
from django.db import migrations

# v135-thu2: reviewers ("Kiểm soát") accept, then the approver ("Phê duyệt")
# approves; the code is given at approval. Editions waiting "Chờ trình ký" in
# v135-thu had no recorded decisions, so they go back to draft; names typed in
# the content become signer rows without an account (kept for the record).
NOTE = (
    "Phần mềm đổi sang luồng Kiểm soát → Phê duyệt: chọn người Soạn thảo, "
    "Kiểm soát, Phê duyệt theo tài khoản rồi gửi trình duyệt lại."
)
RANK = {"author": 1, "reviewer": 2, "approver": 3}
MAX = {"author": 2, "reviewer": 8, "approver": 1}


def _person(value):
    value = value if isinstance(value, dict) else {}
    name = " ".join(str(value.get("name") or "").split())[:120]
    title = " ".join(str(value.get("title") or "").split())[:120]
    return name, title


def _account_name(User, pk):
    account = User.objects.filter(pk=pk, is_active=True).first()
    if account is None:
        return ""
    name = f"{account.first_name} {account.last_name}".strip() or account.username
    return " ".join(name.split())[:120]


def forward(apps, schema_editor):
    Document = apps.get_model("workflows", "Document")
    Edition = apps.get_model("workflows", "Edition")
    Signer = apps.get_model("workflows", "Signer")
    User = apps.get_model(settings.AUTH_USER_MODEL)
    Edition.objects.filter(status="review").update(status="draft", return_note=NOTE)
    Document.objects.filter(state="review").update(state="draft")
    for edition in Edition.objects.filter(composed=True).order_by("pk"):
        content = dict(edition.content or {})
        # (name, title, account): typed names have no account.
        people = {"author": [], "reviewer": [], "approver": []}
        for role, key in (("author", "author"), ("approver", "approver")):
            name, title = _person(content.pop(key, None))
            if name:
                people[role].append((name, title, None))
        for item in content.pop("reviewers", None) or []:
            name, title = _person(item)
            if name:
                people["reviewer"].append((name, title, None))
        if not people["author"] and edition.status == "draft" and edition.created_by_id:
            # A draft with no author written: its creator, as a new draft has.
            name = _account_name(User, edition.created_by_id)
            if name:
                people["author"].append((name, "", edition.created_by_id))
        issued = edition.status == "issued"
        for role, rows in people.items():
            for position, (name, title, account) in enumerate(rows[: MAX[role]]):
                Signer.objects.create(
                    edition_id=edition.pk,
                    role=role,
                    rank=RANK[role],
                    position=position,
                    user_id=account,
                    name=name,
                    title=title,
                    decision="accepted" if issued else "pending",
                    decided_at=edition.issued_at if issued else None,
                )
        Edition.objects.filter(pk=edition.pk).update(content=content)


class Migration(migrations.Migration):
    dependencies = [
        ("workflows", "0002_review_approval_flow"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [migrations.RunPython(forward, migrations.RunPython.noop)]
