"""Registry of the company modules shown in the workspace.

Each app describes itself in its own ``module.py`` (menu, page titles and the
permission check for its views) and registers it here. The shared layout,
menu and permission middleware only read this registry, so adding or changing
one module no longer means editing another module's code.
"""

from dataclasses import dataclass, field
from typing import Callable, Mapping, Optional

# menu(request, route, access) -> list of sections, [] for a single landing
# link (the URL named after the module key), or None to hide the module.
Menu = Callable[[object, str, Mapping[str, bool]], Optional[list]]
# guard(request, route, kwargs, codes) -> True when a non-Admin may open the view.
Guard = Callable[[object, str, Mapping[str, object], frozenset], bool]


@dataclass(frozen=True)
class Module:
    key: str
    label: str
    icon: str
    order: int
    menu: Optional[Menu] = None
    labels: Mapping[str, str] = field(default_factory=dict)
    view_prefixes: tuple = ()
    guard: Optional[Guard] = None
    default: bool = False


_registry: dict = {}


def register(module):
    if module.key in _registry and _registry[module.key] != module:
        raise ValueError(f"Module {module.key!r} is already registered")
    _registry[module.key] = module
    return module


def registered():
    return sorted(_registry.values(), key=lambda module: (module.order, module.key))


def page_labels():
    labels = {}
    for module in registered():
        labels.update(module.labels)
    return labels


def module_for_view(view_module_path):
    for module in registered():
        if module.view_prefixes and view_module_path.startswith(module.view_prefixes):
            return module
    return None
