"""Fail-closed authorization for module views, alternate URLs and APIs.

Every module that lists ``view_prefixes`` and a ``guard`` in its registration
is checked here before its view runs. Admin passes; everyone else needs the
module's guard to allow the route. Modules without a guard (for example
rental, passkeys) enforce access in their own views.
"""

from django.core.exceptions import PermissionDenied
from django.utils.deprecation import MiddlewareMixin

from .modules import module_for_view
from .permissions import function_codes, is_admin

DENIED = "Bạn chưa được admin cấp quyền cho mục hoặc thao tác này."


class FunctionAccessMiddleware(MiddlewareMixin):
    def process_view(self, request, view, args, kwargs):
        module = module_for_view(view.__module__)
        if module is None or module.guard is None:
            return None
        if not request.user.is_authenticated or is_admin(request.user):
            return None
        route = request.resolver_match.url_name
        codes = frozenset(function_codes(request.user))
        if not module.guard(request, route, kwargs, codes):
            raise PermissionDenied(DENIED)
        return None
