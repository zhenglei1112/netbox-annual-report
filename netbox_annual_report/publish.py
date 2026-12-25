"""Generation and immutable publication. No business writes."""

from datetime import timedelta
from time import sleep

from django.contrib.auth import get_user_model
from django.db import connection, transaction
from django.utils import timezone

from .models import Batch, Edition, Snapshot
from .sources import scan
from .timing import cutoff, release, slot


def marker():
    with connection.cursor() as c:
        c.execute("SELECT pg_current_snapshot()::text,clock_timestamp()")
        return c.fetchone()


def arm(end):
    # Compare MVCC horizons on either side. No table locks or updates to source apps.
    while True:
        before, now = marker()
        delay = (end - now).total_seconds()
        if delay <= 0:
            return None
        if delay < 0.025:
            sleep(delay + 0.001)
            return before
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
    if e.batches.filter(slot="final", state__in=["captured", "ready"]).exists():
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
            if e.batches.filter(
                slot=key, state="running", created__gt=now - timedelta(minutes=30)
            ).exists():
                return
            # Do not infer past state from live data after a missed boundary.
            e.problem = "未取得可验证的截止快照，请核对最近成功批次。"
            e.save(update_fields=["problem"])
            return
        if ready and not force:
            return
        if not force and e.batches.filter(slot=key, state="failed").count() >= 3:
            return
        running = e.batches.filter(state="running")
        running.filter(created__lt=now - timedelta(minutes=30)).update(
            state="failed", note="执行超时", finished=now
        )
        if running.exists():
            return
        b = Batch.objects.create(edition=e, slot=key, operator_id=operator)
    try:
        before = arm(end) if key == "final" else None
        with transaction.atomic():
            if connection.vendor == "postgresql":
                with connection.cursor() as c:
                    c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            if key == "final":
                after, db_now = marker()
                if not before or before != after or db_now < end:
                    raise ValueError("cutoff")
                b.created = end
            else:
                b.created = timezone.now()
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
            b.save(update_fields=["summary", "total", "created"])
            if key == "final":
                # Save all derived facts atomically, before publication. No re-query after cutoff.
                Snapshot.objects.bulk_create(
                    [Snapshot(batch=b, owner_id=u, data=d) for u, d in people.items()], batch_size=100
                )
                b.done = b.total
                b.state = "captured"
                b.save(update_fields=["done", "state"])
        if key == "final":
            with transaction.atomic():
                current = Edition.objects.select_for_update().get(pk=pk)
                recover(current, b)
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
        with transaction.atomic():
            current = Edition.objects.select_for_update().get(pk=pk)
            msg = "未能验证截止时点，请核查。" if key == "final" else "生成失败，请检查数据源和任务。"
            Batch.objects.filter(pk=b.pk, state="running").update(
                state="failed", finished=timezone.now(), note=type(exc).__name__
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
