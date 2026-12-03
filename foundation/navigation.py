"""Builds the module switcher and side menu from the module registry."""

from django.urls import reverse

from .modules import registered


def build_modules(request, route, access):
    """Permission-filtered menu of every registered module; grants nothing."""
    modules = []
    for module in registered():
        if module.menu is None:
            continue
        groups = module.menu(request, route, access)
        if groups is None:
            continue
        active = any(item["active"] for group in groups for item in group["items"])
        modules.append(
            {
                "key": module.key,
                "label": module.label,
                "icon": module.icon,
                "sections": groups,
                "active": active or route == module.key,
                "url": reverse(module.key) if not groups else "",
            }
        )
    if not any(entry["active"] for entry in modules):
        defaults = {module.key for module in registered() if module.default}
        for entry in modules:
            if entry["key"] in defaults:
                entry["active"] = True
                break
    return modules
