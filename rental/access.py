"""Who may use the rental module: standard Django permissions (portable).

Admin (superuser) has everything. Others need a permission or one of the
groups created by this module: "Cho thuê đồ – nhân viên" (use) and
"Cho thuê đồ – quản lý" (use + manage), set in Quản trị (/admin/) → Người dùng.
"""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

STAFF_GROUP = "Cho thuê đồ – nhân viên"
MANAGER_GROUP = "Cho thuê đồ – quản lý"


def can_manage(user):
    return bool(
        user.is_authenticated
        and user.is_active
        and (user.is_superuser or user.has_perm("rental.manage_rental"))
    )


def can_use(user):
    return can_manage(user) or bool(
        user.is_authenticated and user.is_active and user.has_perm("rental.use_rental")
    )


def use_required(view):
    @login_required
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not can_use(request.user):
            raise PermissionDenied("Bạn chưa được cấp quyền dùng phân hệ cho thuê đồ.")
        return view(request, *args, **kwargs)

    return wrapped


def manage_required(view):
    @login_required
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not can_manage(request.user):
            raise PermissionDenied("Chỉ quản lý cho thuê được làm việc này.")
        return view(request, *args, **kwargs)

    return wrapped
