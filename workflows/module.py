from foundation.modules import Module, register


def placeholder_menu(request, route, access):
    # No business features yet: shown to Admins only (owner decision 14/11/2026).
    return [] if access.get("admin") else None


register(
    Module(
        key="processes",
        label="Quy trình",
        icon="file",
        order=50,
        menu=placeholder_menu,
        view_prefixes=("workflows.",),
        guard=lambda request, name, kwargs, codes: False,
        labels={"processes": "Quy trình"},
    )
)
