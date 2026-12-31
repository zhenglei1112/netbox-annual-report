import bootstrap  # noqa
import unittest
from datetime import timedelta
from types import SimpleNamespace as Obj
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, TestCase
from netbox_annual_report.metrics import (
    Part,
    fault,
    finish_fault,
    cutover,
    finish_cutover,
    streak,
    badge,
)
from netbox_annual_report.timing import start, release, slot, cutoff, eligible
from netbox_annual_report.models import Edition, Reading, Batch, Snapshot
from netbox_annual_report.publish import expire_stale, generate, manual_seal
from netbox_annual_report.presentation import allowed, present

R = release(2026)
BASE = "/plugins/annual-report/"
URL = BASE + "2026/"


class Metrics(unittest.TestCase):
    def test_timing(self):
        self.assertIsNone(slot(2026, R - timedelta(hours=2)))
        self.assertEqual(
            [slot(2026, R + timedelta(hours=n)) for n in [-1, 0, 25, 26, 167, 168]],
            ["warm", "day0", "day0", "day1", "day6", "final"],
        )

    def test_streak(self):
        self.assertEqual(streak(["2026-01-03", "2026-01-04", "2026-01-07"]), 2)

    def test_fault(self):
        p = Part("故障", "fault")
        for i, h in enumerate([4, 6, None]):
            x = Obj(
                pk=i,
                fault_category="fiber_break",
                fault_status="open",
                is_suspended=False,
                interruption_reason="",
                fault_occurrence_time=R - timedelta(hours=2),
                fault_recovery_time=R + timedelta(hours=h - 2) if h else None,
            )
            for _ in range(2):
                fault(p, x, ["值守人员", "运维主管"], cutoff(2026))
        jitter = Obj(pk=12, fault_category="fiber_jitter", fault_occurrence_time=R - timedelta(days=3))
        for _ in range(2):
            fault(p, jitter, ["线路主管"], R)
        self.assertEqual(p.dump()["bounds"], ["2026-12-29", "2026-12-31"])
        self.assertFalse(p.days)
        finish_fault(p)
        self.assertEqual(p.counts["关联故障"], 3)
        self.assertEqual(p.counts["未恢复"], 1)
        self.assertEqual(p.counts["光缆抖动"], 1)
        self.assertEqual(p.detail["中断平均恢复历时"], "5 小时 0 分")

    def test_cutover(self):
        p = Part("割接", "cut")
        for i in range(50):
            o = Obj(
                pk=i,
                registered_at=R - timedelta(days=3),
                started_at=R - timedelta(hours=2),
                completed_at=None,
                cutover_result=(
                    "completed"
                    if i < 42
                    else "incomplete"
                    if i < 44
                    else "unsatisfactory"
                    if i < 47
                    else ""
                ),
                is_timeout="no" if i < 40 else "yes" if i < 46 else "pending",
            )
            cutover(p, o, True, True, R, True)
        finish_cutover(p)
        self.assertEqual(p.counts["关联任务"], 50)
        self.assertEqual(p.detail, {"完成比例": "89.36%", "超时率": "13.04%"})

    def test_score(self):
        self.assertNotEqual(badge([], ["2026-01-01"], 1, 10000, [], False)[0], "连接筑造师")


class Flow(TestCase):
    def setUp(self):
        self.e = Edition.objects.get(year=2026)
        self.u = get_user_model().objects.create_user("owner", date_joined=start(2025))
        self.client.force_login(self.u)

    def test_eligibility(self):
        self.assertTrue(eligible(self.u, self.e))
        self.e.excluded.add(self.u)
        self.assertFalse(eligible(self.u, self.e))
        self.e.excluded.clear()
        self.u.date_joined = R
        self.assertFalse(eligible(self.u, self.e))

    def test_preview_admin(self):
        with patch("django.utils.timezone.now", return_value=start(2026)):
            self.assertEqual(self.client.get(URL).status_code, 404)
            self.assertEqual(self.client.get(BASE + "manage/").status_code, 403)
            self.u.is_superuser = True
            self.u.save()
            generate(self.e.pk, True)
            self.assertEqual(self.client.get(BASE + "manage/").status_code, 200)
            self.assertContains(self.client.get(URL), "annual-data")
            self.assertFalse(Reading.objects.exists())

    def test_release(self):
        with patch("django.utils.timezone.now", return_value=R):
            generate(self.e.pk)
            generate(self.e.pk)
            self.assertEqual(Batch.objects.count(), 1)
            state = URL + "state/"
            self.assertTrue(self.client.get(BASE + "entry/").json()["links"][0]["invite"])
            self.assertTrue(self.client.post(state, {"action": "invite"}).json()["show"])
            self.assertFalse(self.client.post(state, {"action": "invite"}).json()["show"])
            self.assertContains(self.client.get(URL + "?user=99"), "owner")
            self.client.post(state, {"chapter": "intro"})
            other = Client()
            other.force_login(self.u)
            self.assertContains(other.get(URL), '"chapter": "intro"')
            self.client.post(state, {"chapter": "end"})
            self.assertTrue(Reading.objects.get().completed)
            # Replaying from chapter 1 must keep completed=True.
            self.client.post(state, {"chapter": "intro"})
            self.assertTrue(Reading.objects.get().completed)
            self.e.excluded.add(self.u)
            self.assertEqual(self.client.get(URL).status_code, 404)

    def test_filter(self):
        p = Part("secret", "fault")
        p.counts["关联故障"] = 86
        p.touch(1, start(2026))
        b = Batch(edition=self.e)
        with patch("netbox_annual_report.presentation.allowed", return_value=False):
            resp = present(self.u, self.e, b, {"x.a": p.dump()})
            self.assertNotIn("secret", str(resp))
            self.assertFalse(resp["days"])

    def test_cutoff_recovery(self):
        captured = Batch.objects.create(
            edition=self.e, slot="final", state="captured", total=1, done=1, created=cutoff(2026)
        )
        Snapshot.objects.create(batch=captured, owner=self.u, data={})
        with (
            patch("django.utils.timezone.now", return_value=cutoff(2026) + timedelta(hours=1)),
            patch("netbox_annual_report.publish.scan") as scan,
        ):
            generate(self.e.pk)
            generate(self.e.pk, True)
            scan.assert_not_called()
            self.e.refresh_from_db()
            self.assertTrue(self.e.sealed)
            self.assertEqual(self.e.active_id, captured.pk)

    def test_activity_same_day(self):
        log = Part("设备", "log")
        log.touch(1)
        log.touch(2)
        oa = Part("审批", "oa")
        oa.touch(3, start(2026))
        src = {
            "auth.User": dict(
                log.dump(), requests=[["a", "2026-01-01 10:00"], ["a", "2026-01-01 10:00"]]
            ),
            "other.approval": oa.dump(),
        }
        with patch("netbox_annual_report.presentation.allowed", return_value=True):
            report = present(self.u, self.e, Batch(edition=self.e), src)
        self.assertEqual(report["stats"]["有记录的活跃日"], 1)
        self.assertEqual(report["stats"]["变更请求"], 1)
        self.assertEqual(report["stats"]["涉及对象"], 2)

    def test_superuser_isolation(self):
        other = get_user_model().objects.create_user("staff", date_joined=start(2025), is_superuser=True)
        with patch("django.utils.timezone.now", return_value=R):
            generate(self.e.pk)
            self.client.force_login(other)
            self.assertContains(self.client.get(URL + "?owner=" + str(self.u.pk)), '"name": "staff"')
            self.assertFalse(Reading.objects.filter(owner=self.u).exists())

    def test_cutover_across_year(self):
        p = Part("割接", "cut")
        obj = Obj(pk=12, registered_at=R - timedelta(hours=1), started_at=R + timedelta(hours=1))
        cutover(p, obj, True, False, R, True)
        self.assertEqual(p.counts["登记任务"], 1)
        self.assertEqual(p.counts["主管关联实施"], 0)

    def test_failure(self):
        with patch("django.utils.timezone.now", return_value=R):
            generate(self.e.pk)
            with patch("netbox_annual_report.publish.scan", side_effect=RuntimeError):
                with self.assertRaises(RuntimeError):
                    generate(self.e.pk, True)
            self.e.refresh_from_db()
            self.assertEqual(self.e.active.state, "ready")
            self.assertEqual(Snapshot.objects.count(), 1)
        with patch("django.utils.timezone.now", return_value=cutoff(2026) + timedelta(hours=2)):
            generate(self.e.pk)
            self.e.refresh_from_db()
            self.assertFalse(self.e.sealed)
            self.assertTrue(self.e.problem)
            self.assertTrue(manual_seal(self.e.pk, self.e.active_id, self.u, "确认缺口"))
            self.assertFalse(manual_seal(self.e.pk, self.e.active_id, self.u, "重复"))

    def test_permission_and_deleted_object(self):
        from django.contrib.auth.models import Permission

        User = get_user_model()
        perm = Permission.objects.get(codename="view_user")
        self.u.user_permissions.add(perm)
        # Unconstrained standard Django permission should be allowed.
        self.assertTrue(allowed(self.u, "auth.User", [self.u.pk]))
        # Constrained permission fails closed if any historical object is missing or unpermitted.
        self.u._object_perm_cache = {"auth.view_user": [{"is_active": True}]}
        with patch.object(
            User.objects,
            "restrict",
            create=True,
            side_effect=lambda user, action: User.objects.filter(pk=self.u.pk),
        ):
            self.assertTrue(allowed(self.u, "auth.User", [self.u.pk]))
            self.assertFalse(allowed(self.u, "auth.User", [self.u.pk, 999999]))
            self.assertFalse(allowed(self.u, "auth.User", [999999]))
            other = User.objects.create_user("hidden_user", date_joined=start(2025))
            self.assertFalse(allowed(self.u, "auth.User", [self.u.pk, other.pk]))

    def test_manage_config_and_create(self):
        self.u.is_superuser = True
        self.u.save()
        with patch("django.utils.timezone.now", return_value=start(2026)):
            resp = self.client.post(
                BASE + "manage/",
                {"action": "save", "year": "2026", "revision": "0", "theme": "新光同行"},
            )
            self.assertEqual(resp.status_code, 302)
            self.e.refresh_from_db()
            self.assertEqual(self.e.theme, "新光同行")
            self.assertEqual(self.e.revision, 1)
            # Stale revision must be rejected.
            self.client.post(
                BASE + "manage/",
                {"action": "save", "year": "2026", "revision": "0", "theme": "过期主题"},
            )
            self.e.refresh_from_db()
            self.assertEqual(self.e.theme, "新光同行")
            # Far-future jump year must be rejected.
            self.client.post(BASE + "manage/", {"action": "create", "year": "2099"})
            self.assertFalse(Edition.objects.filter(year=2099).exists())
            # Create next year edition.
            self.client.post(BASE + "manage/", {"action": "create", "year": "2027"})
            self.assertTrue(Edition.objects.filter(year=2027).exists())
        # Backfilling an earlier missing year is allowed within current+1.
        Edition.objects.create(year=2029)
        with patch("django.utils.timezone.now", return_value=start(2028)):
            self.client.post(BASE + "manage/", {"action": "create", "year": "2028"})
            self.assertTrue(Edition.objects.filter(year=2028).exists())

    def test_final_cutoff_generate(self):
        end = cutoff(2026)
        with (
            patch("django.utils.timezone.now", return_value=end - timedelta(seconds=10)),
            patch("netbox_annual_report.publish.arm", return_value=True),
            patch("netbox_annual_report.publish.db_clock", return_value=end + timedelta(milliseconds=5)),
        ):
            generate(self.e.pk)
        self.e.refresh_from_db()
        self.assertTrue(self.e.sealed)
        self.assertEqual(self.e.active.slot, "final")
        self.assertEqual(self.e.active.state, "ready")
        self.assertIn("captured_at", self.e.active.summary)

    def test_final_cutoff_drift_rejected(self):
        end = cutoff(2026)
        with (
            patch("django.utils.timezone.now", return_value=end - timedelta(seconds=10)),
            patch("netbox_annual_report.publish.arm", return_value=True),
            patch("netbox_annual_report.publish.db_clock", return_value=end + timedelta(minutes=5)),
        ):
            with self.assertRaises(ValueError):
                generate(self.e.pk)
        self.e.refresh_from_db()
        self.assertFalse(self.e.sealed)
        self.assertTrue(self.e.problem)
        self.assertEqual(self.e.batches.first().note, "截止时点延迟超限")

    def test_final_wait_window_not_expired_and_stale_cannot_revive(self):
        end = cutoff(2026)
        # Even with 1-minute timeout, a final batch created 80s before cutoff must not expire during arming.
        waiting = Batch.objects.create(
            edition=self.e, slot="final", state="running", created=end - timedelta(seconds=80)
        )
        with patch("netbox_annual_report.publish.batch_timeout", return_value=timedelta(minutes=1)):
            self.assertEqual(expire_stale(self.e, end - timedelta(seconds=5)), 0)
            self.assertEqual(expire_stale(self.e, end + timedelta(seconds=30)), 0)
            self.assertEqual(expire_stale(self.e, end + timedelta(seconds=65)), 1)
        waiting.refresh_from_db()
        self.assertEqual(waiting.state, "failed")

        # In-transaction staleness rolls back snapshots and outer handler records controlled note.
        # Cross-connection concurrent timeout requires PostgreSQL TransactionTestCase validation.
        def fail_mid_scan(*args, **kwargs):
            Batch.objects.filter(edition=self.e, slot="final", state="running").update(
                state="failed", note="执行超时"
            )
            return {self.u.pk: {}}, {"platform": {}, "checks": []}

        with (
            patch("django.utils.timezone.now", return_value=end - timedelta(seconds=10)),
            patch("netbox_annual_report.publish.arm", return_value=True),
            patch("netbox_annual_report.publish.db_clock", return_value=end + timedelta(milliseconds=5)),
            patch("netbox_annual_report.publish.scan", side_effect=fail_mid_scan),
        ):
            with self.assertRaises(ValueError):
                generate(self.e.pk)
        self.e.refresh_from_db()
        self.assertFalse(self.e.sealed)
        latest = self.e.batches.first()
        self.assertEqual(latest.state, "failed")
        self.assertEqual(latest.note, "批次已失效")
        self.assertFalse(Snapshot.objects.filter(batch=latest).exists())

    def test_final_recovery_idempotent_when_already_sealed_by_peer(self):
        end = cutoff(2026)
        from netbox_annual_report.publish import recover as real_recover

        orig_sfu = Edition.objects.select_for_update
        calls = 0

        def peer_seals_before_recover(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                # Simulate a peer worker recovering the captured batch before this worker enters recovery.
                captured = self.e.batches.filter(slot="final", state="captured").first()
                if captured:
                    real_recover(Edition.objects.get(pk=self.e.pk), captured)
            return orig_sfu(*args, **kwargs)

        with (
            patch("django.utils.timezone.now", return_value=end - timedelta(seconds=10)),
            patch("netbox_annual_report.publish.arm", return_value=True),
            patch("netbox_annual_report.publish.db_clock", return_value=end + timedelta(milliseconds=5)),
            patch.object(Edition.objects, "select_for_update", side_effect=peer_seals_before_recover),
        ):
            generate(self.e.pk)
        self.e.refresh_from_db()
        self.assertTrue(self.e.sealed)
        self.assertEqual(self.e.active.state, "ready")

    def test_exception_note_sanitized(self):
        with (
            patch("django.utils.timezone.now", return_value=R),
            patch("netbox_annual_report.publish.scan", side_effect=RuntimeError("sensitive_sql_value=42")),
        ):
            with self.assertRaises(RuntimeError):
                generate(self.e.pk, True)
        note = self.e.batches.first().note
        self.assertEqual(note, "执行异常")
        self.assertNotIn("sensitive_sql_value", note)

    def test_manual_seal_blocked_while_final_running(self):
        end = cutoff(2026)
        with patch("django.utils.timezone.now", return_value=R):
            generate(self.e.pk)
        self.e.refresh_from_db()
        self.e.problem = "测试异常"
        self.e.save(update_fields=["problem"])
        running = Batch.objects.create(
            edition=self.e, slot="final", state="running", created=end + timedelta(minutes=1)
        )
        with patch("django.utils.timezone.now", return_value=end + timedelta(minutes=5)):
            self.assertFalse(manual_seal(self.e.pk, self.e.active_id, self.u, "并发确认"))
        # Once stale running batch exceeds timeout, it is marked failed and manual seal succeeds.
        with patch("django.utils.timezone.now", return_value=end + timedelta(minutes=40)):
            self.assertTrue(manual_seal(self.e.pk, self.e.active_id, self.u, "超时后确认"))
        running.refresh_from_db()
        self.assertEqual(running.state, "failed")

    def test_seal_requires_server_confirmed_flag_and_create_disabled_when_full(self):
        end = cutoff(2026)
        self.u.is_superuser = True
        self.u.save()
        with patch("django.utils.timezone.now", return_value=R):
            generate(self.e.pk)
        self.e.refresh_from_db()
        self.e.problem = "测试异常"
        self.e.save(update_fields=["problem"])
        with patch("django.utils.timezone.now", return_value=end + timedelta(hours=1)):
            # Missing confirmed=1 must be rejected.
            self.client.post(
                BASE + "manage/",
                {"action": "seal", "year": "2026", "batch": str(self.e.active_id), "reason": "未确认"},
            )
            self.e.refresh_from_db()
            self.assertFalse(self.e.sealed)
            # Explicit confirmed=1 succeeds.
            self.client.post(
                BASE + "manage/",
                {
                    "action": "seal",
                    "year": "2026",
                    "batch": str(self.e.active_id),
                    "reason": "已确认",
                    "confirmed": "1",
                },
            )
            self.e.refresh_from_db()
            self.assertTrue(self.e.sealed)
        # When all allowed years up to current+1 exist, create fieldset is disabled.
        Edition.objects.get_or_create(year=2027)
        with patch("django.utils.timezone.now", return_value=start(2026)):
            resp = self.client.get(BASE + "manage/")
            self.assertContains(resp, '<fieldset disabled><input type="hidden" name="action" value="create">')


if __name__ == "__main__":
    call_command("migrate", verbosity=0, skip_checks=True)
    unittest.main()
