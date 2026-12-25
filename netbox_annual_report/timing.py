from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

BJ = ZoneInfo("Asia/Shanghai")


def start(y):
    return datetime(y, 1, 1, tzinfo=BJ)


def release(y):
    return start(y + 1)


def cutoff(y):
    return release(y) + timedelta(days=7)


def slot(y, t):
    t = t.astimezone(BJ)
    r = release(y)
    if t >= cutoff(y):
        return "final"
    if t < r - timedelta(hours=1):
        return None
    if t < r:
        return "warm"
    return "day" + str(max(0, (t - r - timedelta(hours=2)).days))


def phase(e, t):
    if e.sealed:
        return "已定稿"
    if t >= cutoff(e.year):
        return "定稿异常" if e.problem else "待定稿"
    if t >= release(e.year):
        return "更新中"
    return "预览中"


def eligible(u, e):
    return (
        u.is_authenticated
        and u.is_active
        and u.date_joined < release(e.year)
        and not e.excluded.filter(pk=u.pk).exists()
    )
