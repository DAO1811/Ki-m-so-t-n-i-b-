from django.contrib.admin import AdminSite

from core.permissions import is_admin


class CompanyAdminSite(AdminSite):
    def has_permission(self, request):
        return is_admin(request.user)
