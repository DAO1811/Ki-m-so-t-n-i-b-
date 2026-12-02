"""Nhật ký hoạt động: who did what, when, from where (Admin only)."""

from datetime import date, datetime, time, timedelta

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render
from django.urls import NoReverseMatch, reverse
from django.utils import timezone
from django.views.decorators.http import require_GET

from core.exporting import export_csv

from .catalog import LINKS
from .models import CATEGORIES, RESULTS, Activity

EXPORT_LIMIT = 20000


def require_admin(user):
    if not (user.is_active and user.is_superuser):
        raise PermissionDenied("Chỉ quản trị viên được xem nhật ký hoạt động.")


def date_range(request):
    today = timezone.localdate()
    try:
        start = date.fromisoformat(request.GET.get("from") or str(today - timedelta(6)))
        end = date.fromisoformat(request.GET.get("to") or str(today))
        if start > end or (end - start).days > 366:
            raise ValueError
    except ValueError:
        start, end = today - timedelta(6), today
        messages.error(
            request,
            "Khoảng ngày không hợp lệ (tối đa 366 ngày). Đang xem 7 ngày gần nhất.",
        )
    return start, end


def filtered(request, start, end):
    zone = timezone.get_current_timezone()
    rows = Activity.objects.filter(
        created_at__gte=datetime.combine(start, time.min, zone),
        created_at__lt=datetime.combine(end + timedelta(1), time.min, zone),
    )
    if (person := request.GET.get("user", "")).isdigit() and len(person) <= 18:
        rows = rows.filter(user_id=int(person))
    if (group := request.GET.get("category", "")) in dict(CATEGORIES):
        rows = rows.filter(category=group)
    if (result := request.GET.get("result", "")) in dict(RESULTS):
        rows = rows.filter(result=result)
    if q := request.GET.get("q", "").strip()[:100]:
        rows = rows.filter(
            Q(label__icontains=q)
            | Q(target__icontains=q)
            | Q(note__icontains=q)
            | Q(username__icontains=q)
            | Q(full_name__icontains=q)
            | Q(ip__icontains=q)
            | Q(device__icontains=q)
        )
    return rows


def link(row):
    name = LINKS.get(row.object_type)
    if not name or not row.object_id.isdigit():
        return ""
    try:
        return reverse(name, args=[int(row.object_id)])
    except NoReverseMatch:
        return ""


@login_required
@require_GET
def activity_log(request):
    require_admin(request.user)
    start, end = date_range(request)
    rows = filtered(request, start, end)
    if request.GET.get("export"):
        return export_csv(
            f"nhat-ky-hoat-dong-{start:%Y%m%d}-{end:%Y%m%d}",
            [
                "Thời gian",
                "Tên đăng nhập",
                "Họ tên",
                "Nhóm",
                "Thao tác",
                "Đối tượng",
                "Kết quả",
                "Ghi chú",
                "Thiết bị",
                "Địa chỉ IP",
                "Đường dẫn",
            ],
            (
                (
                    timezone.localtime(row.created_at).strftime("%d/%m/%Y %H:%M:%S"),
                    row.username,
                    row.full_name,
                    row.get_category_display(),
                    row.label,
                    row.target,
                    row.get_result_display(),
                    row.note,
                    row.device,
                    row.ip,
                    row.path,
                )
                for row in rows[:EXPORT_LIMIT].iterator()
            ),
        )
    page = Paginator(rows, 50).get_page(request.GET.get("page"))
    for row in page:
        row.link = link(row)
    return render(
        request,
        "activity_log/list.html",
        {
            "page_obj": page,
            "start": start,
            "end": end,
            "summary": {
                "total": rows.count(),
                "people": rows.exclude(user=None).values("user").distinct().count(),
                "failed_logins": rows.filter(action="login_failed").count(),
                "denied": rows.filter(result="denied").count(),
            },
            "people": get_user_model()
            .objects.order_by("username")
            .only("id", "username", "first_name", "last_name"),
            "categories": CATEGORIES,
            "results": RESULTS,
            "export_limit": EXPORT_LIMIT,
        },
    )
