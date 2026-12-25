"""Aggregate only explicit actor IDs. Never carry source descriptions, customer names or amounts."""

from collections import Counter, defaultdict
from datetime import date, datetime

from .timing import BJ, release, start

FAULTS = {
    "fiber_break": "光缆中断",
    "power_fault": "供电故障",
    "device_fault": "设备故障",
    "ac_fault": "空调故障",
}
QUALITY = {"fiber_degradation": "光缆劣化", "fiber_jitter": "光缆抖动"}
RESULT = {"completed": "完成", "incomplete": "未完成", "unsatisfactory": "不理想"}


def day(t):
    return t.astimezone(BJ).date() if isinstance(t, datetime) else t


def ratio(n, d):
    return f"{n / d:.2%}" if d else "暂无判定"


def duration(seconds):
    if seconds is None:
        return "暂无已恢复记录"
    minutes = int(seconds // 60)
    return (
        f"{minutes // 60} 小时 {minutes % 60} 分"
        if minutes >= 60
        else f"{minutes} 分 {int(seconds % 60)} 秒"
    )


class Part:
    def __init__(self, title, kind):
        self.title = title
        self.kind = kind
        self.counts = Counter()
        self.ids = set()
        self.days = set()
        self.detail = {}
        self.misc = defaultdict(set)
        self.times = []
        self.dates = set()

    def observe(self, *values):
        self.dates.update(day(v).isoformat() for v in values if v)

    def touch(self, pk, t=None):
        self.ids.add(pk)
        if t:
            self.days.add(day(t).isoformat())
            self.observe(t)

    def dump(self):
        return dict(
            title=self.title,
            kind=self.kind,
            ids=sorted(self.ids),
            days=sorted(self.days),
            metrics={**self.counts, **self.detail},
            bounds=[min(self.dates), max(self.dates)] if self.dates else [],
        )


def fault(part, obj, roles, asof):
    c = part.counts
    category = obj.fault_category
    if category in QUALITY or category in FAULTS:
        part.observe(obj.fault_occurrence_time)
    if category in QUALITY:
        c[QUALITY[category]] += 1
        part.touch(obj.pk)
        return
    if category not in FAULTS:
        return
    if obj.pk in part.ids:
        return
    part.touch(obj.pk)
    c["关联故障" if roles else "故障总数"] += 1
    for role in set(roles):
        c[role] += 1
    c[FAULTS[category]] += 1
    if (
        category != "fiber_break"
        or obj.is_suspended
        or obj.fault_status == "suspended"
        or (
            obj.interruption_reason == "cable_rectification"
            and obj.interruption_reason_detail == "planned_reporting"
        )
    ):
        return
    c["专项中断"] += 1
    t = obj.fault_recovery_time
    if not t or t >= asof:
        c["未恢复"] += 1
    elif t >= obj.fault_occurrence_time:
        seconds = (t - obj.fault_occurrence_time).total_seconds()
        part.times.append(seconds)
        c["已恢复"] += 1
        c["历时至少 6 小时"] += int(seconds >= 21600)
    else:
        c["时间异常"] += 1


def finish_fault(part):
    if part.counts["专项中断"]:
        times = part.times
        part.detail["中断平均恢复历时"] = duration(sum(times) / len(times) if times else None)
        if times:
            part.detail["最长恢复历时"] = duration(max(times))
            part.detail["累计恢复历时"] = duration(sum(times))


def cutover(part, obj, registered, implemented, asof, personal):
    if not registered and not implemented:
        return
    part.touch(obj.pk, obj.registered_at if registered and personal else None)
    part.observe(obj.registered_at if registered else None, obj.started_at if implemented else None)
    c = part.counts
    if personal:
        c["关联任务"] = len(part.ids)
    if registered:
        c["登记任务"] += 1
    if not implemented:
        return
    c["主管关联实施" if personal else "实际实施"] += 1
    c[RESULT.get(obj.cutover_result, "效果未填")] += 1
    c[{"yes": "超时", "no": "未超时", "pending": "待判定"}.get(obj.is_timeout, "超时未填")] += 1
    if obj.completed_at and obj.started_at <= obj.completed_at < asof:
        part.times.append((obj.completed_at - obj.started_at).total_seconds())


def finish_cutover(part):
    c = part.counts
    if c["主管关联实施"] or c["实际实施"]:
        part.detail["完成比例"] = ratio(c["完成"], sum(c[k] for k in RESULT.values()))
        part.detail["超时率"] = ratio(c["超时"], c["超时"] + c["未超时"])
        if part.times:
            part.detail["平均实施历时"] = duration(sum(part.times) / len(part.times))


def inyear(t, year, asof):
    if not t:
        return False
    if isinstance(t, datetime):
        return start(year) <= t < min(release(year), asof)
    return t.year == year and t <= day(asof)


def streak(days):
    best = run = 0
    prev = None
    for s in sorted(set(days)):
        n = date.fromisoformat(s).toordinal()
        run = run + 1 if prev == n - 1 else 1
        best = max(best, run)
        prev = n
    return best


def badge(parts, days, requests, objects, nights, is_new):
    # Saturation prevents a single bulk request dominating sustained participation.
    scores = {}

    def add(name, value, goal):
        if value:
            scores[name] = max(scores.get(name, 0), min(100, round(value * 100 / goal, 2)))

    for part in parts:
        m = part["metrics"]
        match part["kind"]:
            case "fault":
                add("网络守护者", m.get("关联故障", 0), 40)
            case "cut":
                add("光路领航员", m.get("主管关联实施", 0), 20)
            case "weekly":
                add("时光记录官", m.get("周报周数", 0), 42)
            case "oa" | "rms":
                add("协作先锋", m.get("办理节点", m.get("完成任务", 0)), 60)
            case "contract":
                add("秩序构建者", m.get("合规管理合同", 0), 35)
    if requests:
        scores["连接筑造师"] = (
            min(requests / 400, 1) * 35
            + min(objects / 1000, 1) * min(1, requests / 20) * 25
            + min(len(days) / 120, 1) * 40
        )
    add("星夜守望者", len(nights), 32)
    add("持之以恒", streak(days), 30)
    add("多面能手", len({p["kind"] for p in parts if p["kind"] != "log"}), 7)
    rank = sorted(scores, key=lambda n: -scores[n])
    if not rank or scores[rank[0]] < 8:
        return ("初见微光" if is_new else "微光同行者"), []
    return rank[0], [k for k in rank[1:] if scores[k] >= 8][:3]
