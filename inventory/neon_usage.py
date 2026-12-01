"""Neon storage of this project and of every project in the account.

Owner request 01/12/2026: report the total Neon storage in use (all projects,
including other apps such as catte-royal-online) and the total Neon allows.
PostgreSQL inside the app only sees its own branch, so these numbers come from
the Neon API (free; the app only sends GET requests). Needs NEON_API_KEY and
NEON_PROJECT_ID on the hosting; without them the page explains how to add them.
A project-scoped key shows this project only; an organization key also lists
the other projects but can manage all of them, so it is the owner's choice.

How Neon counts storage (neon.com/docs/introduction/plans, updated 29/11/2026):
a root branch counts its logical data size; a child branch counts the smaller of
its changes since creation and its logical size. Free plan: 1 GB per project
and 20 GB across all projects (enforced independently), 10 branches per project.
"""

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings
from django.core.cache import caches
from django.utils import timezone

API = "https://console.neon.tech/api/v2"
FREE_ACCOUNT_LIMIT = 20 * 1024**3  # "20 GB total across all projects"
PROJECT_ID = re.compile(r"^[a-z0-9-]{1,60}$")
BUDGET_SECONDS = 15  # the whole refresh, so a slow Neon never hangs the page
cache = caches["storage"]


class NeonUnavailable(Exception):
    pass


def configured():
    return bool(
        getattr(settings, "NEON_API_KEY", "")
        and PROJECT_ID.match(getattr(settings, "NEON_PROJECT_ID", "") or "")
    )


def cache_key():
    return "neon-usage-v1:" + settings.NEON_PROJECT_ID


def cached():
    return cache.get(cache_key()) if configured() else None


def _get(path, deadline):
    left = deadline - time.monotonic()
    if left <= 0:
        raise NeonUnavailable("Neon phản hồi quá chậm")
    request = urllib.request.Request(
        API + path,
        headers={
            "Authorization": "Bearer " + settings.NEON_API_KEY,
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=min(left, 6)) as response:
            return json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        reason = {
            401: "khóa Neon không hợp lệ hoặc đã bị thu hồi",
            403: "khóa Neon không có quyền với mục này",
            404: "không tìm thấy dự án Neon",
        }.get(exc.code, f"Neon trả lỗi {exc.code}")
        raise NeonUnavailable(reason) from None
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        raise NeonUnavailable("không kết nối được Neon") from None


def project_storage(branches):
    """(root, child) bytes Neon counts for one project, from its branches.

    written_data_bytes stands in for a child's own changes: restore branches
    that nobody writes to stay at 0, as Neon bills them."""
    root = child = 0
    for branch in branches:
        logical = int(branch.get("logical_size") or 0)
        if branch.get("parent_id"):
            child += min(int(branch.get("written_data_bytes") or 0), logical)
        else:
            root += logical
    return root, child


def _entry(project, branches):
    root, child = project_storage(branches)
    limit = int(project.get("branch_logical_size_limit_bytes") or 0) or None
    used = root + child
    return {
        "id": project.get("id", ""),
        "name": project.get("name") or project.get("id", ""),
        "used_bytes": used,
        "root_bytes": root,
        "child_bytes": child,
        "limit_bytes": limit,
        "percent": round(min(used * 100 / limit, 100), 1) if limit else None,
        "branches": len(branches),
        "archived": bool(branches)
        and all(b.get("current_state") == "archived" for b in branches),
    }


def _account(org, current, deadline):
    projects, cursor = [], ""
    for _ in range(10):
        query = {"org_id": org, "limit": 100}
        if cursor:
            query["cursor"] = cursor
        page = _get("/projects?" + urllib.parse.urlencode(query), deadline)
        projects += page["projects"]
        cursor = (page.get("pagination") or {}).get("cursor") or ""
        if len(page["projects"]) < 100 or not cursor:
            break
    rows = []
    for item in projects:
        if item.get("id") == current["id"]:
            rows.append({**current, "current": True})
        elif PROJECT_ID.match(item.get("id") or ""):
            branches = _get(f"/projects/{item['id']}/branches", deadline)["branches"]
            rows.append({**_entry(item, branches), "current": False})
    rows.sort(key=lambda row: (not row["current"], -row["used_bytes"]))
    return rows


def measure(force=False):
    """This project and, when the key may list them, every project of the
    account. Cached 10 minutes; GET requests only."""
    if not configured():
        return None
    if not force and (result := cached()):
        return result
    deadline = time.monotonic() + BUDGET_SECONDS
    pid = settings.NEON_PROJECT_ID
    project = _get(f"/projects/{pid}", deadline)["project"]
    branches = _get(f"/projects/{pid}/branches", deadline)["branches"]
    owner = project.get("owner") or {}
    plan = owner.get("subscription_type") or ""
    current = _entry(project, branches)
    result = {
        "measured_at": timezone.now().isoformat(),
        "plan": plan,
        "free": plan.startswith("free"),
        "branches_limit": owner.get("branches_limit"),
        "project": current,
        "account": None,
        "account_error": "",
    }
    org = project.get("org_id") or ""
    if PROJECT_ID.match(org):
        try:
            rows = _account(org, current, deadline)
            result["account"] = {
                "projects": rows,
                "count": len(rows),
                "used_bytes": sum(row["used_bytes"] for row in rows),
                "limit_bytes": FREE_ACCOUNT_LIMIT if result["free"] else None,
            }
        except NeonUnavailable as exc:
            result["account_error"] = str(exc)
        except (KeyError, TypeError, ValueError):
            result["account_error"] = "Neon trả dữ liệu không đúng dạng"
    cache.set(cache_key(), result, 600)
    return result
