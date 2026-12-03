"""Warehouse document rules built on the company permission catalogue."""

from foundation.permissions import KIND_MODULES, has_function, is_admin


def can_view_kind(user, kind):
    return has_function(user, KIND_MODULES.get(kind, "") + "_view")


def can_create_kind(user, kind):
    return has_function(user, KIND_MODULES.get(kind, "") + "_create")


def approval_key(doc):
    if doc.kind in ["COUNT", "ADJUST"]:
        return "adjustments_approve"
    return KIND_MODULES.get(doc.kind, "") + (
        "_receive" if doc.status == "TRANSIT" else "_approve"
    )


def may_attach(doc, user, *, void=False):
    return bool(
        has_function(user, "files_void" if void else "files_upload")
        and can_view_kind(user, "IN")
        and doc.kind == "IN"
        and doc.status != "CANCELLED"
        and (
            is_admin(user)
            or doc.created_by_id == user.pk
            or doc.destination.managers.filter(pk=user.pk).exists()
        )
    )
