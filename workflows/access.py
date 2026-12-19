"""Who may use the Quy trình module.

Roles live in this module's own table (workflows_member); they grant nothing
outside it and no warehouse right grants anything here. Admins (superusers)
have full access, as in every other module.

- Xem tài liệu: every document in force, of every department (owner decision
  18/12/2026: "Xem tất cả phòng ban"); drafts only of their own departments.
- Soạn thảo: also drafts and revises documents of their own departments.
- Quản lý tài liệu: all departments; issues, retires, registers paper
  documents, manages departments and members (only an Admin can appoint or
  change a manager or an approver).
- Kiểm soát / Phê duyệt are given per edition: the people chosen on its
  signature table see that edition (even from another department) and decide
  on it. Only members marked "Được phê duyệt tài liệu" and Admins can be
  chosen to approve.
"""

from django.core.exceptions import PermissionDenied

from core.permissions import is_admin

from .models import Edition, Member, Signer

_MISSING = object()

# Route name -> minimum role. Unknown names are refused (fail closed).
ROUTES = {
    "processes": "member",
    "process_detail": "member",
    "process_print": "member",
    "process_file": "member",
    "process_guide": "member",
    "process_new": "author",
    "process_edit": "author",
    "process_submit": "author",
    # Document control sends an approved edition back (checked in the service).
    "process_reopen": "manager",
    "process_cancel": "author",
    "process_revise": "author",
    "process_file_add": "author",
    "process_file_remove": "author",
    "process_withdraw": "author",
    # Reviewers and approvers may hold any role; the service checks that the
    # edition was given to them.
    "process_review": "member",
    "process_approve": "member",
    "process_register": "manager",
    "process_issue": "manager",
    "process_retire": "manager",
    "process_departments": "manager",
    "process_department_edit": "manager",
    "process_members": "manager",
    "process_member_edit": "manager",
}
READ_ONLY = {
    "processes",
    "process_detail",
    "process_print",
    "process_file",
    "process_guide",
}


def member(user):
    """The user's active membership row, cached on the user object."""
    if not user or not user.is_authenticated or not user.is_active:
        return None
    cached = getattr(user, "_workflows_member", _MISSING)
    if cached is _MISSING:
        cached = (
            Member.objects.filter(user=user).prefetch_related("departments").first()
        )
        user._workflows_member = cached
    return cached


def forget(user):
    if user is not None and hasattr(user, "_workflows_member"):
        del user._workflows_member


def can_use(user):
    return is_admin(user) or member(user) is not None


def is_manager(user):
    if is_admin(user):
        return True
    row = member(user)
    return bool(row and row.role == Member.MANAGER)


def can_author(user):
    if is_admin(user):
        return True
    row = member(user)
    return bool(row and row.role in (Member.AUTHOR, Member.MANAGER))


def can_approve(user):
    """May be chosen as "Phê duyệt" (director) on a signature table."""
    if is_admin(user):
        return True
    row = member(user)
    return bool(row and row.can_approve)


def eligible(role, user, document):
    """May this account hold this role on the document's signature table?"""
    if user is None or not user.is_active:
        return False
    if role == Signer.AUTHOR:
        return can_edit(user, document)
    if role == Signer.REVIEWER:
        return can_use(user)
    if role == Signer.APPROVER:
        return can_approve(user)
    return False


def is_signer(user, document):
    """Chosen to review or approve the document's edition being prepared."""
    if not user or not user.is_authenticated:
        return False
    return Signer.objects.filter(
        edition__document=document,
        edition__status__in=Edition.OPEN,
        user=user,
        role__in=(Signer.REVIEWER, Signer.APPROVER),
    ).exists()


def department_ids(user):
    """Departments the user belongs to (managers and Admins: None = all)."""
    if is_manager(user):
        return None
    row = member(user)
    return {d.pk for d in row.departments.all()} if row else set()


def in_department(user, department_id):
    ids = department_ids(user)
    return ids is None or department_id in ids


def can_edit(user, document):
    """Draft or revise this document (its department's authors, managers)."""
    return can_author(user) and in_department(user, document.department_id)


def can_see_unissued(user, document):
    """Drafts, editions under review, approved ones, cancelled ones."""
    if not can_use(user):
        return False
    return in_department(user, document.department_id) or is_signer(user, document)


def can_see(user, document):
    if not can_use(user):
        return False
    if document.state in (document.ACTIVE, document.RETIRED):
        return True
    return can_see_unissued(user, document)


def can_see_edition(user, edition):
    if not can_see(user, edition.document):
        return False
    return edition.status == edition.ISSUED or can_see_unissued(
        user, edition.document
    )


def require_use(user):
    if not can_use(user):
        raise PermissionDenied("Bạn chưa được thêm vào phân hệ Quy trình.")


def require_manager(user):
    if not is_manager(user):
        raise PermissionDenied(
            "Chỉ người quản lý tài liệu hoặc Admin được thực hiện thao tác này."
        )


def require_edit(user, document):
    if not can_edit(user, document):
        raise PermissionDenied(
            "Chỉ người soạn thảo của phòng ban này, người quản lý tài liệu "
            "hoặc Admin được sửa tài liệu này."
        )


def require_see(user, document):
    if not can_see(user, document):
        raise PermissionDenied("Bạn không xem được tài liệu này.")


def route_allowed(user, name, method):
    """Called by the software's permission middleware for non-Admins."""
    need = ROUTES.get(name)
    if need is None or not user.is_active:
        return False
    if name in READ_ONLY and method not in ("GET", "HEAD"):
        return False
    if need == "member":
        return can_use(user)
    if need == "author":
        return can_author(user)
    return is_manager(user)
