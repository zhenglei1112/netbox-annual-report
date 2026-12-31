"""Generation and immutable publication. No business writes."""

from datetime import timedelta
import logging
from time import sleep

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection, transaction
from django.utils import timezone

from .models import Batch, Edition, Snapshot
from .sources import scan
from .timing import cutoff, release, slot

logger = logging.getLogger(__name__)
ERROR_NOTES = {
    "cutoff": "未到截止时点",
    "cutoff_drift": "截止时点延迟超限",
    "stale": "批次已失效",
    "revision": "配置已变更",
    "expired": "已过截止时点",
    "incomplete capture": "截止快照不完整",
}


def _setting(name, default, minimum=1):
    cfg = getattr(settings, "PLUGINS_CONFIG", {}).get("netbox_annual_report") or {}
    try:
        value = int(cfg.get(name, default))
    except (TypeError, ValueError):
        return default
    return max(minimum, value)


def batch_timeout():
    return timedelta(minutes=_setting("batch_timeout_minutes", 30, minimum=1))


def cutoff_drift():
    return timedelta(seconds=_setting("cutoff_drift_seconds", 60, minimum=1))


def expire_stale(e, now):
    timeout = batch_timeout()
    deadline = now - timeout
    expired = e.batches.exclude(slot="final").filter(
        state="running", created__lt=deadline
    ).update(state="failed", note="执行超时", finished=now)
    if now >= cutoff(e.year) + timeout:
        expired += e.batches.filter(
            slot="final", state="running", created__lt=deadline
        ).update(state="failed", note="执行超时", finished=now)
    return expired


def has_active_final(e, now):
    if e.batches.filter(slot="final", state__in=["captured", "ready"]).exists():
        return True
    running = e.batches.filter(slot="final", state="running")
    if now < cutoff(e.year) + batch_timeout():
        return running.exists()
    return running.filter(created__gte=now - batch_timeout()).exists()


def db_clock():
    if connection.vendor == "postgresql":
        with connection.cursor() as c:
            c.execute("SELECT clock_timestamp()")
            return c.fetchone()[0]
    return timezone.now()


def arm(end):
    # Wait until the cutoff boundary without taking table locks on source apps.
    while True:
        now = db_clock()
        delay = (end - now).total_seconds()
        if delay <= 0:
            return True
        if delay < 0.025:
            sleep(delay + 0.001)
            return True
        sleep(max(0.002, delay - 0.015))


def activate(e, b, now, seal=False):
    if e.sealed or b.edition_id != e.pk or b.state != "ready":
        return False
    e.active = b
    e.problem = ""
    if seal:
        e.sealed = now
    e.save(update_fields=["active", "sealed", "problem"])
    return True


@transaction.atomic
def manual_seal(pk, expected, user, reason):
    e = Edition.objects.select_for_update().get(pk=pk)
    now = timezone.now()
    if not (
        now >= cutoff(e.year)
        and e.problem
        and reason.strip()
        and expected
        and e.active_id == expected
        and not e.sealed
    ):
        return False
    b = e.active
    if b.created >= cutoff(e.year) or b.slot == "preview" or b.state != "ready":
        return False
    expire_stale(e, now)
    if e.batches.filter(slot="final", state__in=["running", "captured", "ready"]).exists():
        return False
    Batch.objects.create(
        edition=e,
        slot="confirm",
        state="confirmed",
        operator=user,
        finished=now,
        note=f"确认批次 {expected} · " + reason[:120],
    )
    return activate(e, b, now, True)


def recover(e, b):
    # A persisted cutoff batch can be published without reading any mutable business data again.
    if b.state == "captured":
        if b.copies.count() != b.total:
            raise ValueError("incomplete capture")
        b.state = "ready"
        b.finished = timezone.now()
        b.save(update_fields=["state", "finished"])
    return activate(e, b, timezone.now(), True)


def generate(pk, force=False, operator=None):
    now = timezone.now()
    with transaction.atomic():
        e = Edition.objects.select_for_update().get(pk=pk)
        end = cutoff(e.year)
        if e.sealed:
            return
        key = slot(e.year, now)
        if key is None:
            if not force:
                return
            key = "preview"
        if now >= end - timedelta(seconds=90):
            key = "final"
        ready = e.batches.filter(slot=key, state__in=["ready", "captured"]).first()
        if ready and key == "final" and now >= end:
            recover(e, ready)
            return
        if key == "final" and now >= end and not ready:
            expire_stale(e, now)
            if e.batches.filter(slot=key, state="running").exists():
                return
            # Do not infer past state from live data after a missed boundary.
            e.problem = "未取得可验证的截止快照，请核对最近成功批次。"
            e.save(update_fields=["problem"])
            return
        if ready and not force:
            return
        if not force and e.batches.filter(slot=key, state="failed").count() >= 3:
            return
        expire_stale(e, now)
        if e.batches.filter(state="running").exists():
            return
        b = Batch.objects.create(edition=e, slot=key, operator_id=operator)
    try:
        if key == "final":
            arm(end)
        with transaction.atomic():
            if connection.vendor == "postgresql":
                with connection.cursor() as c:
                    c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            if key == "final":
                db_now = db_clock()
                if db_now < end:
                    raise ValueError("cutoff")
                if db_now - end > cutoff_drift():
                    raise ValueError("cutoff_drift")
                captured_at = db_now
                b.created = end
            else:
                captured_at = timezone.now()
                b.created = captured_at
            users = list(
                get_user_model()
                .objects.filter(is_active=True, date_joined__lt=release(e.year))
                .exclude(pk__in=e.excluded.values("pk"))
                .values_list("pk", flat=True)
            )
            people, summary = scan(e.year, b.created, users)
            b.total = len(users)
            b.summary = summary
            b.summary["theme"] = e.theme
            b.summary["revision"] = e.revision
            if key == "final":
                b.summary["captured_at"] = captured_at.isoformat()
                if not Batch.objects.filter(
                    pk=b.pk, state="running", edition__sealed__isnull=True
                ).exists():
                    raise ValueError("stale")
                # Save all derived facts atomically, before publication. No re-query after cutoff.
                Snapshot.objects.bulk_create(
                    [Snapshot(batch=b, owner_id=u, data=d) for u, d in people.items()], batch_size=100
                )
                updated = Batch.objects.filter(
                    pk=b.pk, state="running", edition__sealed__isnull=True
                ).update(
                    summary=b.summary,
                    total=b.total,
                    created=b.created,
                    done=b.total,
                    state="captured",
                )
                if not updated:
                    raise ValueError("stale")
            else:
                b.save(update_fields=["summary", "total", "created"])
        if key == "final":
            with transaction.atomic():
                current = Edition.objects.select_for_update().get(pk=pk)
                if current.sealed and current.active_id == b.pk:
                    return
                fresh = current.batches.filter(pk=b.pk, state="captured").first()
                if not fresh:
                    raise ValueError("stale")
                recover(current, fresh)
            return
        items = list(people.items())
        for i in range(0, len(items), 250):
            Snapshot.objects.bulk_create(
                [Snapshot(batch=b, owner_id=u, data=d) for u, d in items[i : i + 250]], batch_size=100
            )
            b.done = min(i + 250, b.total)
            b.save(update_fields=["done"])
        with transaction.atomic():
            current = Edition.objects.select_for_update().get(pk=pk)
            if (
                current.sealed
                or current.revision != e.revision
                or not current.batches.filter(pk=b.pk, state="running").exists()
            ):
                raise ValueError("revision")
            if key != "final" and timezone.now() >= end:
                raise ValueError("expired")
            b.finished = timezone.now()
            b.state = "ready"
            b.save(update_fields=["finished", "state"])
            activate(current, b, b.finished)
    except Exception as exc:
        logger.exception("Annual report batch %s failed", b.pk)
        with transaction.atomic():
            current = Edition.objects.select_for_update().get(pk=pk)
            msg = "未能验证截止时点，请核查。" if key == "final" else "生成失败，请检查数据源和任务。"
            note = ERROR_NOTES.get(str(exc), "执行异常") if isinstance(exc, ValueError) else "执行异常"
            Batch.objects.filter(pk=b.pk, state="running").update(
                state="failed", finished=timezone.now(), note=note
            )
            if not current.sealed:
                current.problem = msg
                current.save(update_fields=["problem"])
        raise


def tick():
    now = timezone.now()
    failures = 0
    for e in Edition.objects.filter(sealed=None):
        if not slot(e.year, now):
            continue
        if (
            e.problem
            and now >= cutoff(e.year)
            and not e.batches.filter(slot="final", state__in=["captured", "ready"]).exists()
        ):
            continue
        try:
            generate(e.pk)
        except Exception:
            failures += 1
    if failures:
        raise RuntimeError("年度报告批次未完成，请查看管理中心")
