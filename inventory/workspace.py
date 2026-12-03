"""Shared warehouse scope and presentation context for the workspace."""

from django.db.models import Q
from django.http import Http404

from .services import can_approve_adjustments, documents_for, warehouses_for


def selected_warehouse(request):
    if not request.user.is_authenticated:
        return None
    if hasattr(request, "_warehouse_scope_cache"):
        return request._warehouse_scope_cache
    raw = request.GET.get("warehouse", request.session.get("warehouse_scope", ""))
    if not raw:
        if "warehouse" in request.GET:
            request.session.pop("warehouse_scope", None)
        request._warehouse_scope_cache = None
        return None
    if not str(raw).isdigit() or len(str(raw)) > 18:
        raise Http404("Kho không hợp lệ.")
    warehouse = warehouses_for(request.user).filter(pk=raw).first()
    if warehouse is None:
        if "warehouse" in request.GET:
            raise Http404("Kho nằm ngoài phạm vi truy cập.")
        request.session.pop("warehouse_scope", None)
    if "warehouse" in request.GET and warehouse is not None:
        request.session["warehouse_scope"] = str(warehouse.pk)
    request._warehouse_scope_cache = warehouse
    return warehouse


def scoped_documents(request):
    qs = documents_for(request.user)
    warehouse = selected_warehouse(request)
    return (
        qs.filter(Q(source=warehouse) | Q(destination=warehouse)) if warehouse else qs
    )


def workspace_context(request):
    """Warehouse scope for the shared layout; the menu comes from foundation."""
    if not request.user.is_authenticated:
        return {}
    try:
        active = selected_warehouse(request)
    except Http404:
        active = None
    return {
        "workspace_warehouses": warehouses_for(request.user).order_by("code"),
        "active_warehouse": active,
        "can_approve_inventory_adjustments": can_approve_adjustments(request.user),
        "operation_kind": request.resolver_match.kwargs.get("kind", "").upper()
        if request.resolver_match
        else "",
    }
