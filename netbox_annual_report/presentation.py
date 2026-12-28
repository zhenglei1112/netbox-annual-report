from collections import Counter

from django.apps import apps

from .metrics import badge, day, streak
from .timing import BJ


def _unconstrained(user, perm):
    if not user.has_perm(perm):
        return False
    cache = getattr(user, "_object_perm_cache", None)
    if cache is None or perm not in cache:
        return True
    constraints = cache.get(perm)
    return not constraints or any(not item for item in constraints)


def allowed(user, label, ids):
    try:
        model = apps.get_model(label)
    except LookupError:
        return False
    if user.is_superuser:
        return True
    perm = f"{model._meta.app_label}.view_{model._meta.model_name}"
    if _unconstrained(user, perm):
        return True
    # Whole-platform aggregates require unconstrained permission. Fail closed on unknown scopes.
    if not ids or not hasattr(model.objects, "restrict") or not user.has_perm(perm):
        return False
    existing = 0
    permitted = 0
    for i in range(0, len(ids), 2000):
        chunk = ids[i : i + 2000]
        existing += model.objects.filter(pk__in=chunk).values("pk").distinct().count()
        permitted += (
            model.objects.restrict(user, "view").filter(pk__in=chunk).values("pk").distinct().count()
        )
    return permitted == existing


def clean(p):
    return {k: p[k] for k in ("title", "kind", "metrics")} | {"bounds": p.get("bounds", [])}


def present(user, edition, batch, data):
    year = edition.year
    days = Counter()
    requests = {}
    objects = 0
    parts = []
    visible = []
    modules = Counter()
    for label, p in data.items():
        if not allowed(user, label, p["ids"]):
            continue
        if p["kind"] == "log":
            objects += len(p["ids"])
            for rid, t in p["requests"]:
                if rid not in requests or t < requests[rid]:
                    requests[rid] = t
            title = apps.get_model(label)._meta.verbose_name
            modules[str(title)] += len(p["ids"])
        else:
            parts.append(clean(p))
            days.update(p["days"])
    for label, p in batch.summary.get("platform", {}).items():
        if allowed(user, label, []):
            visible.append(clean(p))
    moments = list(requests.values())
    days.update(t[:10] for t in moments)
    nights = {t[:10] for t in moments if int(t[11:13]) < 6 or int(t[11:13]) >= 22}
    joined = day(user.date_joined)
    parts.sort(key=lambda p: (p["kind"], p["title"]))
    name, tags = badge(parts, days, len(requests), objects, nights, joined.year == year)
    bounds = [min(moments)[:10], max(moments)[:10]] if moments else []
    visible.sort(key=lambda p: (not any(p["metrics"].values()), p["title"]))
    coverage = "变更日志仅按现存记录统计。"
    if bounds and moments:
        coverage = f"个人可见变更记录从 {bounds[0]} 至 {bounds[1]}，期间可能有缺失。"
    coverage += " 活跃日按北京时间对可核实的变更和业务操作去重，未记录的日期不代表没有工作。"
    counts = Counter(t[:10] for t in moments)
    stats = {
        "有记录的活跃日": len(days),
        "最长连续天数": streak(days),
        "变更请求": len(requests),
        "涉及对象": objects,
        "夜间变更日": len(nights),
    }
    if counts:
        stats.update(
            {
                "首条可见变更": min(moments),
                "最后可见变更": max(moments),
                "请求最多的一天": max(sorted(counts), key=counts.get),
            }
        )
    return dict(
        year=year,
        theme=batch.summary.get("theme", edition.theme),
        name=user.get_full_name() or user.get_username(),
        joined=joined.isoformat(),
        asof=batch.created.astimezone(BJ).strftime("%Y-%m-%d %H:%M"),
        sealed=bool(edition.sealed),
        badge=name,
        tags=tags,
        parts=parts,
        platform=visible,
        days=dict(days),
        stats=stats,
        modules=dict(modules.most_common()),
        coverage=coverage,
        months=[sum(d.startswith(f"{year}-{m:02}-") for d in days) for m in range(1, 13)],
    )
