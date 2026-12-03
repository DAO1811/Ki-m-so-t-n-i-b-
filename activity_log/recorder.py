"""Turn a request into one activity row; never let logging break the action."""

import logging
import re
from urllib.parse import urlsplit

from django.apps import apps
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.db import transaction
from django.urls import Resolver404, resolve

from . import catalog
from .models import Activity

logger = logging.getLogger(__name__)
SAFE_METHODS = {"GET", "HEAD", "OPTIONS", "TRACE"}
FILENAME = re.compile(r"filename\*?=(?:UTF-8'')?\"?([^\";]+)\"?", re.IGNORECASE)
CHOICE = re.compile(r"^[A-Za-z0-9_-]{1,24}$")
HTML_OK = {"product_labels", "stocktake_paper"}  # a printable page is success


def cut(value, size):
    value = " ".join(str(value or "").split())
    return value if len(value) <= size else value[: size - 1] + "…"


def identity(user):
    if user is None or not getattr(user, "is_authenticated", False):
        return {"user": None, "username": "", "full_name": ""}
    return {
        "user": user,
        "username": cut(user.get_username(), 150),
        "full_name": cut(user.get_full_name(), 150),
    }


def client(request):
    if request is None or not hasattr(request, "META"):
        return {"ip": "", "device": ""}
    from device_sessions.services import describe
    from login_guard.services import client_ip

    ip = client_ip(request)
    return {
        "ip": "" if ip == "unknown" else ip[:45],
        "device": cut(describe(request.META.get("HTTP_USER_AGENT", "")), 80),
    }


def record(request, *, user, action, label, category, **fields):
    """Insert one row in its own savepoint; failures are logged, not raised."""
    try:
        values = {
            **identity(user),
            **client(request),
            "action": cut(action, 100),
            "label": cut(label, 160),
            "category": category,
            "target": cut(fields.get("target", ""), 200),
            "object_type": str(fields.get("object_type", ""))[:16],
            "object_id": cut(fields.get("object_id", ""), 40),
            "result": fields.get("result", "ok"),
            "note": cut(fields.get("note", ""), 300),
            "method": str(getattr(request, "method", "") or "")[:8],
            "path": cut(getattr(request, "path", ""), 300),
            "status": fields.get("status"),
        }
        if username := fields.get("username"):
            values["username"] = cut(username, 150)
        with transaction.atomic():
            Activity.objects.create(**values)
    except Exception:  # noqa: BLE001 - the user's own action must never fail here
        logger.exception("Không ghi được nhật ký hoạt động")


def describe(object_type, pk):
    """(text, type, id) for the record an action is about; plain '#id' if gone."""
    try:
        pk = int(pk)
    except (TypeError, ValueError):
        return "", "", ""
    text = f"#{pk}"
    try:
        if object_type == "document":
            from inventory.models import Document

            text = str(Document.objects.only("id", "kind").get(pk=pk))
        elif object_type == "attachment":
            from inventory.models import ReceiptAttachment

            item = ReceiptAttachment.objects.select_related("document").get(pk=pk)
            return f"Hồ sơ #{pk} · {item.document}", "document", item.document_id
        elif object_type == "product":
            from inventory.models import Product

            text = str(Product.objects.only("id", "sku", "name").get(pk=pk))
        elif object_type == "warehouse":
            from inventory.models import Warehouse

            text = str(Warehouse.objects.only("id", "code", "name").get(pk=pk))
        elif object_type == "stocktake":
            text = f"KK-{pk:06d}"
        elif object_type == "user":
            person = get_user_model().objects.get(pk=pk)
            name = person.get_full_name()
            text = (
                f"{person.get_username()} ({name})" if name else person.get_username()
            )
        elif object_type in catalog.DESCRIBERS:
            text = catalog.DESCRIBERS[object_type](pk) or text
        elif object_type == "deviation":
            from deviations.models import Case

            text = Case.objects.only("id", "created_at").get(pk=pk).code
    except Exception:  # noqa: BLE001 - a missing record still gets its number
        pass
    return text, object_type, pk


def target(name, kwargs):
    spec = catalog.TARGETS.get(name)
    if not spec or spec[1] not in kwargs:
        return {}
    text, object_type, object_id = describe(spec[0], kwargs[spec[1]])
    return {"target": text, "object_type": object_type, "object_id": object_id}


def admin_action(url_name, kwargs):
    """Label and record for a page of the Django admin site (/admin/)."""
    for config in apps.get_app_configs():
        prefix = config.label + "_"
        if not url_name.startswith(prefix):
            continue
        rest = url_name[len(prefix) :]
        for suffix, word in catalog.ADMIN_WORDS.items():
            if not rest.endswith("_" + suffix):
                continue
            try:
                model = config.get_model(rest[: -len(suffix) - 1])
            except LookupError:
                continue
            name = str(model._meta.verbose_name)
            found = f"{name} #{kwargs['object_id']}" if "object_id" in kwargs else ""
            return f"Trang quản trị: {word} {name}", found
    return "Trang quản trị", ""


def before_view(request, kwargs):
    """Called once the request has passed every lock; None means not logged."""
    match = request.resolver_match
    if match is None:
        return None
    if request.method in SAFE_METHODS:
        # A GET is logged only if it turns out to be a download (see after).
        return (
            {"download": True, "name": match.view_name}
            if request.method == "GET"
            else None
        )
    user = request.user
    if not user.is_authenticated:
        return None  # sign-in attempts are recorded by the auth signals
    name = match.view_name
    if request.path.startswith(catalog.FACE_API):
        if request.path != catalog.FACE_ENROLL:
            return None
        name = catalog.FACE_ENROLL
    if name in catalog.SKIP_NAMES:
        return None
    state = {"download": False, "name": name, "user": user, "kwargs": dict(kwargs)}
    if name == "document_post":
        from inventory.models import Document

        doc = Document.objects.filter(pk=kwargs.get("pk")).only("kind", "status")
        if doc := doc.first():
            state["label"] = doc.action_label
    elif name == "document_close":
        action = str(kwargs.get("action", "")).upper()
        state["label"] = catalog.CLOSE_LABELS.get(action, catalog.LABELS[name])
    elif name == "operation_new":
        state["label"] = catalog.KIND_LABELS.get(str(kwargs.get("kind", "")).upper())
    elif match.namespace == "admin":
        state["label"], state["target"] = admin_action(match.url_name or "", kwargs)
    state.update(target(name, kwargs))
    return state


def queued_messages(request):
    storage = getattr(request, "_messages", None)
    return [
        (item.level, str(item.message))
        for item in getattr(storage, "_queued_messages", None) or []
    ]


def posted(request, field):
    """A field the view itself already parsed; never parse an upload for this."""
    if request.method != "POST" or not hasattr(request, "_post"):
        return ""
    return request.POST.get(field, "")


def choice(request):
    for field in catalog.CHOICE_FIELDS:
        value = posted(request, field)
        if value and CHOICE.match(value):
            return catalog.CHOICE_WORDS.get(value.lower(), value)
    return ""


def outcome(request, response, name, failed):
    status = response.status_code
    if status >= 500:
        return "error"
    if status in (401, 403):
        return "denied"
    if status >= 400 or failed:
        return "failed"
    if 300 <= status < 400:
        return "ok"
    html = response.get("Content-Type", "").startswith("text/html")
    if html and name not in HTML_OK:
        return "invalid"  # a form shown again with its errors: nothing saved
    return "ok"


def redirect_target(response):
    location = response.get("Location", "") if 300 <= response.status_code < 400 else ""
    if not location:
        return {}
    try:
        match = resolve(urlsplit(location).path)
    except Resolver404:
        return {}
    return target(match.url_name or "", match.kwargs)


def after_response(request, response, state):
    name = state["name"]
    if state["download"]:
        disposition = response.get("Content-Disposition", "")
        user = getattr(request, "user", None)
        if not disposition.lower().startswith("attachment") or not getattr(
            user, "is_authenticated", False
        ):
            return
        found = FILENAME.search(disposition)
        record(
            request,
            user=user,
            action=name,
            label=catalog.DOWNLOAD_LABELS.get(name, "Tải tệp / xuất dữ liệu"),
            category="data",
            note=f"Tệp: {found.group(1)}" if found else "",
            result="ok" if response.status_code < 400 else "failed",
            status=response.status_code,
        )
        return
    if response.status_code == 423:
        return  # the session was locked: nothing was done
    notes = queued_messages(request)
    errors = [text for level, text in notes if level >= messages.ERROR]
    label = state.get("label") or catalog.LABELS.get(name)
    if not label and name == "document_new":
        kind = (posted(request, "kind") or request.GET.get("kind", "")).upper()
        label = catalog.KIND_LABELS.get(kind, catalog.LABELS[name])
    label = label or "Thao tác khác"
    if picked := choice(request):
        label = f"{label} – {picked}"
    note = errors[-1] if errors else (notes[-1][1] if notes else "")
    if name.startswith("admin:") and (action := posted(request, "action")):
        count = len(request.POST.getlist("_selected_action"))
        note = cut(f"Hành động {action} · {count} dòng. {note}", 300)
    found = {
        k: state[k] for k in ("target", "object_type", "object_id") if state.get(k)
    }
    if not found.get("object_id"):
        found.update(redirect_target(response))
    record(
        request,
        user=state["user"],
        action=name,
        label=label,
        category="system" if name.startswith("admin:") else catalog.category(name),
        result=outcome(request, response, name, bool(errors)),
        note=note,
        status=response.status_code,
        **found,
    )
