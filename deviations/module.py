from foundation.modules import Module, register

from .access import route_allowed
from .navigation import LABELS, sections


def deviations_guard(request, name, kwargs, codes):
    return route_allowed(request.user, name, request.method)


register(
    Module(
        key="deviations",
        label="Xử lý sai lệch",
        icon="alert",
        order=20,
        menu=lambda request, route, access: sections(route, access),
        view_prefixes=("deviations.",),
        guard=deviations_guard,
        labels={**LABELS, "deviations": "Xử lý sai lệch"},
    )
)
