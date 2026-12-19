"""The one entry point for permissions and approval levels (v133).

Chat, deviations, the assistant, rental, the activity log and the account
pages ask here who may do what, instead of reaching into the warehouse
module (inventory), where the grants are still kept today. When the grants
later move out of the warehouse module, only this file changes; the modules
that use it stay as they are. Behaviour is exactly that of inventory.access,
inventory.hierarchy and the FunctionAccess table: each function below hands
the call over unchanged.
"""

from inventory.access import FUNCTION_KEYS, FUNCTION_ROWS

# Also FunctionAccess, the table of grants (see __getattr__ below).
__all__ = [
    "FUNCTION_KEYS",
    "FUNCTION_ROWS",
    "approval_level",
    "function_codes",
    "has_function",
    "is_admin",
    "normalize_permissions",
]


def is_admin(user):
    from inventory import access

    return access.is_admin(user)


def has_function(user, code):
    from inventory import access

    return access.has_function(user, code)


def function_codes(user):
    from inventory import access

    return access.function_codes(user)


def normalize_permissions(codes):
    from inventory import access

    return access.normalize_permissions(codes)


def approval_level(user):
    from inventory import hierarchy

    return hierarchy.approval_level(user)


def __getattr__(name):
    # The table is looked up on first use, so importing this file never needs
    # the models to be loaded (config/admin_site.py imports it early).
    if name == "FunctionAccess":
        from inventory.models import FunctionAccess

        return FunctionAccess
    raise AttributeError(name)
