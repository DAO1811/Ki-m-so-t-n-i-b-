from foundation.modules import Module, register

from .navigation import LABELS, modules


def rental_menu(request, route, access):
    # Rental keeps its own Django permissions (rental/access.py); its views
    # check them directly, so no middleware guard is registered.
    found = modules(request.user, route)
    return found[0][3] if found else None


register(
    Module(
        key="rental",
        label="Cho thuê đồ",
        icon="money",
        order=40,
        menu=rental_menu,
        labels=LABELS,
    )
)
