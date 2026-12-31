from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from .jobs import Rebuild
from .models import Edition, Reading
from .presentation import present
from .publish import has_active_final, manual_seal
from .sources import inspect_sources
from .timing import BJ, cutoff, eligible, phase, release

NS = "plugins:netbox_annual_report:"


def manager(u):
    if not u.is_active:
        return False
    if u.is_superuser:
        return True
    perm = "netbox_annual_report.manage_edition"
    if not u.has_perm(perm):
        return False
    cache = getattr(u, "_object_perm_cache", None)
    if cache is None or perm not in cache:
        return True
    limits = cache.get(perm)
    return not limits or any(not x for x in limits)


def accessible(u, e, now):
    return eligible(u, e) and (now >= release(e.year) or manager(u))


def pick(u, e, now):
    if not e.active_id:
        return None
    if now >= release(e.year) and e.active.slot == "preview":
        return None
    return e.active.copies.filter(owner=u).first()


@never_cache
@login_required
@require_GET
def entry(request):
    u = request.user
    now = timezone.now()
    links = []
    for e in (
        Edition.objects.filter(year__gte=u.date_joined.astimezone(BJ).year)
        .exclude(excluded=u)
        .order_by("-year")
        .select_related("active")
        .defer("active__summary")
    ):
        live = now >= release(e.year)
        if not u.is_active or not (live or manager(u)):
            continue
        invite = (
            live
            and e.active_id
            and e.active.slot != "preview"
            and not e.reading.filter(owner=u, invited=True).exists()
            and e.active.copies.filter(owner=u).exists()
        )
        # An opened newer edition must never trigger an older invitation.
        links.append(
            dict(
                year=e.year,
                url=reverse(NS + "report", args=[e.year]),
                state=reverse(NS + "state", args=[e.year]),
                invite=bool(invite and not any(not x["preview"] for x in links)),
                preview=not live,
            )
        )
    return JsonResponse({"links": links})


@never_cache
@login_required
@require_GET
def report(request, year):
    u = request.user
    e = get_object_or_404(Edition.objects.select_related("active"), year=year)
    now = timezone.now()
    if not accessible(u, e, now):
        raise Http404
    preview = now < release(year)
    snap = pick(u, e, now)
    if not snap:
        messages.info(request, "年度报告尚未生成。" if preview else "年度报告正在准备中，请稍后再看。")
        return redirect(NS + "manage" if preview else "home")
    data = present(u, e, e.active, snap.data)
    read = None
    if not preview:
        read, _ = Reading.objects.update_or_create(
            edition=e, owner=u, defaults={"invited": True, "opened": True}
        )
    data.update(
        preview=preview,
        chapter=read.chapter if read else "",
        completed=read.completed if read else False,
        state=reverse(NS + "state", args=[year]),
        back=reverse(NS + "manage" if preview else "home"),
    )
    return render(request, "netbox_annual_report/report.html", {"payload": data})


@never_cache
@login_required
@require_POST
@transaction.atomic
def state(request, year):
    u = request.user
    e = get_object_or_404(Edition, year=year)
    if (
        not eligible(u, e)
        or timezone.now() < release(year)
        or not e.active_id
        or e.active.slot == "preview"
        or not e.active.copies.filter(owner=u).exists()
    ):
        raise Http404
    action = request.POST.get("action")
    row, _ = Reading.objects.select_for_update().get_or_create(edition=e, owner=u)
    if action == "invite":
        show = not row.invited and not row.opened
        row.invited = True
        row.save(update_fields=["invited"])
        return JsonResponse({"show": show})
    chapter = request.POST.get("chapter", "")
    if not row.opened or chapter not in (
        "intro",
        "days",
        "night",
        "fault",
        "cut",
        "work",
        "world",
        "badge",
        "end",
    ):
        raise Http404
    row.chapter = chapter
    row.completed = row.completed or chapter == "end"
    row.save(update_fields=["chapter", "completed"])
    return JsonResponse({"ok": True})


def update_config(request):
    post = request.POST
    action = post.get("action")
    year = int(post["year"])
    if not 2026 <= year <= 2099:
        raise ValueError
    if action == "create":
        max_year = max(2026, timezone.now().astimezone(BJ).year + 1)
        if year > max_year:
            raise ValueError
        e, new = Edition.objects.get_or_create(year=year)
        if not new:
            raise ValueError
        return "已创建年度配置"
    e = get_object_or_404(Edition, year=year)
    if e.sealed:
        raise ValueError
    if action == "seal":
        if post.get("confirmed") != "1":
            raise ValueError
        if not manual_seal(e.pk, int(post["batch"]), request.user, post.get("reason", "")):
            raise ValueError
        return "已按所选批次定稿"
    if action == "generate":
        if (
            timezone.now() >= cutoff(year)
            and not e.batches.filter(slot="final", state__in=["captured", "ready"]).exists()
        ):
            raise ValueError
        Rebuild.enqueue(edition_id=e.pk, actor_id=request.user.pk, user=request.user)
        return "年度报告生成任务已提交"
    if action != "save":
        raise ValueError
    with transaction.atomic():
        e = Edition.objects.select_for_update().get(pk=e.pk)
        if (
            e.sealed
            or timezone.now() >= cutoff(year)
            or int(post["revision"]) != e.revision
            or e.batches.filter(slot="final", state__in=["running", "captured"]).exists()
        ):
            raise ValueError
        theme = post["theme"].strip()
        if not 1 <= len(theme) <= 40:
            raise ValueError
        e.theme = theme
        e.revision += 1
        e.save(update_fields=["theme", "revision"])
        ids = [int(x) for x in post.getlist("excluded")]
        e.excluded.set(get_user_model().objects.filter(pk__in=ids))
    return "配置已保存，下一批次使用新配置"


@never_cache
@login_required
def manage(request):
    if not manager(request.user):
        raise PermissionDenied
    if request.method == "GET" and request.headers.get("HX-Request") == "true":
        from django.http import HttpResponse

        return HttpResponse(headers={"HX-Redirect": reverse(NS + "manage")})
    if request.method == "POST":
        try:
            messages.success(request, update_config(request))
        except (ValueError, KeyError):
            messages.warning(request, "配置或批次已变化，请核对年份、定稿状态和操作原因。")
        except Http404:
            raise
        except Exception:
            messages.error(request, "操作失败，请检查后台队列及数据库状态。")
        year = request.POST.get("year", "")
        if not year.isdecimal() or len(year) != 4 or not Edition.objects.filter(year=int(year)).exists():
            return redirect(reverse(NS + "manage"))
        return redirect(reverse(NS + "manage") + "?year=" + year)
    editions = Edition.objects.order_by("-year")
    selected = request.GET.get("year", "")
    e = (
        get_object_or_404(editions, year=int(selected))
        if selected.isdecimal() and len(selected) == 4
        else editions.first()
    )
    if not e:
        raise Http404
    now = timezone.now()
    checks = list(inspect_sources())
    if e.active:
        for item in checks:
            for last in e.active.summary.get("checks", []):
                if item["label"] == last["label"]:
                    item["coverage"] = last.get("coverage", "")
    jobs = list(e.batches.select_related("operator").defer("summary")[:15])
    for job in jobs:
        job.local = job.created.astimezone(BJ).strftime("%m-%d %H:%M")
        job.label = {
            "warm": "预生成",
            "final": "定稿",
            "confirm": "人工定稿",
            "preview": "预览",
            "day0": "首发补齐",
        }.get(job.slot, "每日更新")
        job.status_text = {
            "running": "进行中",
            "failed": "失败",
            "ready": "完成",
            "confirmed": "已确认",
            "captured": "等待定稿",
        }.get(job.state, "未知")
        job.elapsed = f"{max(0, int(((job.finished or now) - job.created).total_seconds()))} 秒"
    from .jobs import Schedule

    queue = "尚未检测到周期任务"
    if hasattr(Schedule, "get_jobs"):
        last = Schedule.get_jobs().order_by("-pk").first()
        if last:
            queue = last.get_status_display()
    tabs = [
        ("release", "发布管理"),
        ("checks", "数据源检查"),
        ("jobs", "生成任务"),
        ("config", "年度配置"),
    ]
    max_year = max(2026, now.astimezone(BJ).year + 1)
    existing_years = set(editions.values_list("year", flat=True))
    nextyear = next((y for y in range(2026, max_year + 1) if y not in existing_years), None)
    can_create = nextyear is not None
    has_final = has_active_final(e, now)
    return render(
        request,
        "netbox_annual_report/manage.html",
        dict(
            e=e,
            editions=editions,
            jobs=jobs,
            tabs=tabs,
            queue=queue,
            active_time=e.active.created.astimezone(BJ).strftime("%Y-%m-%d %H:%M")
            if e.active_id
            else "",
            selected=set(e.excluded.values_list("pk", flat=True)),
            users=get_user_model().objects.order_by("username").only("username"),
            phase=phase(e, now),
            checks=checks,
            nextyear=nextyear,
            max_year=max_year,
            can_create=can_create,
            can_edit=not e.sealed and now < cutoff(e.year),
            can_seal=not e.sealed
            and e.problem
            and now >= cutoff(e.year)
            and e.active_id
            and e.active.slot != "preview"
            and not has_final,
            invited=e.reading.filter(invited=True).count(),
            opened=e.reading.filter(opened=True).count(),
            completed=e.reading.filter(completed=True).count(),
        ),
    )
