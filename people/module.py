from foundation.modules import Module, register


def placeholder_menu(request, route, access):
    # No business features yet: shown to Admins only (owner decision 14/11/2026).
    return [] if access.get("admin") else None


register(
    Module(
        key="human_resources",
        label="Quản lý nhân sự",
        icon="users",
        order=60,
        menu=placeholder_menu,
        view_prefixes=("people.",),
        guard=lambda request, name, kwargs, codes: False,
        labels={"human_resources": "Quản lý nhân sự"},
    )
)
