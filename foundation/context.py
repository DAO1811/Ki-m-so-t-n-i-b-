"""Template context shared by every module: menu, page title and rights."""

from .modules import page_labels
from .navigation import build_modules
from .permissions import access_context

DEFAULT_PAGE_NAME = "Quản lý kho"


def platform_context(request):
    if not request.user.is_authenticated:
        return {}
    route = request.resolver_match.url_name if request.resolver_match else ""
    route = route or ""
    access = access_context(request.user)
    modules = build_modules(request, route, access)
    return {
        "navigation_modules": modules,
        "current_module": next((m for m in modules if m["active"]), None),
        "page_name": page_labels().get(route, DEFAULT_PAGE_NAME),
        "access": access,
        "route_name": route,
    }
