"""One pass over each enabled source per batch. No imports of optional plugins."""

from collections import defaultdict
from datetime import date, timedelta

from django.apps import apps
from django.core.exceptions import FieldDoesNotExist
from django.db.models import Q

from .metrics import Part, cutover, day, fault, finish_cutover, finish_fault, inyear
from .timing import BJ, release, start

OTN = "netbox_otnfaults."
SOURCE = {
    "core.ObjectChange": (
        "操作记录",
        "log",
        "time user request_id changed_object_type changed_object_id",
    ),
    OTN + "OtnFault": (
        "网络守护",
        "fault",
        "fault_occurrence_time fault_recovery_time fault_category duty_officer line_manager operations_manager is_suspended fault_status interruption_reason interruption_reason_detail",
    ),
    OTN + "CutoverTask": (
        "光路割接",
        "cut",
        "registrant registered_at line_supervisor started_at completed_at cutover_result is_timeout",
    ),
    "netbox_weeklyreport.WeeklyReport": ("工作周报", "weekly", "user start_date"),
    "netbox_oa.WorkflowTask": ("流程审批", "oa", "decided_by decided_at instance"),
    "netbox_oa.MaintenanceTask": ("维护工单", "oa", "decided_by completed_at order"),
    "netbox_rms.TaskDetail": ("资源配置", "rms", "assignee execution_status feedback_data"),
    "netbox_contract.Contract": ("合同管理", "contract", "compliance_manager start_date end_date"),
}
COUNTS = {
    "dcim.Site": ("新增站点", "created"),
    "dcim.Device": ("新增设备", "created"),
    "dcim.Rack": ("新增机架", "created"),
    "dcim.Cable": ("新增线缆", "created"),
    "ipam.IPAddress": ("新增 IP 地址", "created"),
    "circuits.Circuit": ("新增电路", "created"),
    "netbox_osp.OSPCable": ("新增光缆", "created"),
    "netbox_osp.FiberStrand": ("新增纤芯", "created"),
    "netbox_attachments.NetBoxAttachment": ("新增附件", "created"),
    "netbox_cad.SiteCadMap": ("新增图纸", "created"),
    "netbox_changelog.Changelog": ("平台更新", "date"),
    "netbox_rms.ServiceOrder": ("新增资源订单", "created"),
    "netbox_rms.ResourceLedger": ("新增台账", "created"),
    OTN + "HeavyDuty": ("重保任务", "start_time"),
    OTN + "OtnPath": ("新增路径", "created"),
    OTN + "CircuitService": ("电路业务起租", "billing_start_time"),
    OTN + "BareFiberService": ("裸纤业务起租", "billing_start_time"),
    "netbox_contract.RevenueContract": ("收入合同签订", "sign_date"),
    "netbox_contract.Invoice": ("支出发票", "date"),
    "netbox_contract.RevenueInvoice": ("收入发票", "invoice_date"),
    "netbox_contract.RevenueOrder": ("收入订单生效", "start_date"),
    "netbox_contract.RevenueReceipt": ("收款记录", "receipt_date"),
    "netbox_contract.RevenueReceivableBill": ("应收账单", "receivable_date"),
    "netbox_inventory.Asset": ("新增库存资产", "created"),
    "dcim.InventoryItem": ("新增库存项", "created"),
    "ipam.Prefix": ("新增前缀", "created"),
    "dcim.Interface": ("新增接口", "created"),
    "netbox_topology_views.Coordinate": ("拓扑坐标", "created"),
}
SOURCE.update({k: (v[0], "count", v[1]) for k, v in COUNTS.items()})
SOURCE["netbox_weeklyreport.WeeklyReportItem"] = ("周报条目", "items", "report task_source status")
for type_name in ("CircuitService", "BareFiberService"):
    label_name = OTN + type_name
    SOURCE[label_name] = (COUNTS[label_name][0], "count", "billing_start_time business_manager")


def inspect_sources():
    for label, (title, kind, fields) in SOURCE.items():
        status = "可用"
        version = ""
        try:
            model = apps.get_model(label)
            version = getattr(model._meta.app_config, "version", "")
            for field in fields.split():
                model._meta.get_field(field)
        except LookupError:
            status = "缺少模型" if apps.is_installed(label.split(".")[0]) else "未启用"
        except FieldDoesNotExist:
            status = "字段不全"
        yield {"label": label, "title": title, "kind": kind, "status": status, "version": str(version)}


def scan(year, asof, users):
    people = {pk: {} for pk in users}
    platform = {}
    checks = list(inspect_sources())

    def get(uid):
        return people[uid].setdefault(label, Part(title, kind))

    for check in checks:
        if check["status"] != "可用":
            continue
        label, title, kind = (check[k] for k in ("label", "title", "kind"))
        model = apps.get_model(label)
        qs = model.objects.all().order_by()
        left, right = start(year), min(release(year), asof)

        def period(field, model=model, left=left, right=right):
            import django.db.models as m

            dt = isinstance(model._meta.get_field(field), m.DateTimeField)
            return Q(
                **{
                    field + "__gte": left if dt else left.date(),
                    field + "__lt": right
                    if dt
                    else min(release(year).date(), day(asof) + timedelta(days=1)),
                }
            )

        whole = Part(title, kind)
        if kind == "log":
            # Tokens are kept internally for deduplication, never sent to the browser.
            dates = set()
            rows = qs.filter(period("time"), user_id__in=users).values_list(
                "user_id",
                "time",
                "request_id",
                "changed_object_type__app_label",
                "changed_object_type__model",
                "changed_object_id",
            )
            for uid, t, r, app, name, pk in rows.iterator(chunk_size=4000):
                if app == "netbox_annual_report":
                    continue
                key = app + "." + name
                if key not in people[uid]:
                    people[uid][key] = Part(app, "log")
                p = people[uid][key]
                t = t.astimezone(BJ)
                dates.add(t.date().isoformat())
                p.touch(pk, t)
                rid = str(r)
                stamp = t.strftime("%Y-%m-%d %H:%M")
                req_map = p.misc.setdefault("req_map", {})
                if rid not in req_map or stamp < req_map[rid]:
                    req_map[rid] = stamp
            check["coverage"] = (
                f"{min(dates)} — {max(dates)} · {len(dates)} 个有记录日期" if dates else "无可核实记录"
            )
            check["bounds"] = [min(dates), max(dates)] if dates else []
            continue
        if kind == "count":
            f = COUNTS[label][1]
            rows = qs.filter(period(f))
            from django.db.models import Count, Max, Min

            result = rows.aggregate(n=Count("pk"), first=Min(f), last=Max(f))
            whole.counts[title] = result["n"]
            whole.observe(result["first"], result["last"])
            if label in (OTN + "CircuitService", OTN + "BareFiberService"):
                for pk, uid, d in rows.values_list("pk", "business_manager_id", f).iterator():
                    if uid in people:
                        p = get(uid)
                        p.touch(pk)
                        p.observe(d)
                        p.counts[title + "（主管）"] += 1
        elif kind == "fault":
            for obj in (
                qs.filter(period("fault_occurrence_time"))
                .prefetch_related("operations_manager")
                .iterator(chunk_size=512)
            ):
                roles = defaultdict(list)
                if obj.duty_officer_id:
                    roles[obj.duty_officer_id].append("值守人员")
                if obj.line_manager_id:
                    roles[obj.line_manager_id].append("线路主管")
                for u in obj.operations_manager.all():
                    roles[u.pk].append("运维主管")
                fault(whole, obj, [], asof)
                for uid, role in roles.items():
                    if uid in people:
                        fault(get(uid), obj, role, asof)
        elif kind == "cut":
            for obj in qs.filter(period("registered_at") | period("started_at")).iterator():
                reg = inyear(obj.registered_at, year, asof)
                ran = inyear(obj.started_at, year, asof)
                cutover(whole, obj, reg, ran, asof, False)
                for uid in {obj.registrant_id, obj.line_supervisor_id} & people.keys():
                    a, b = reg and uid == obj.registrant_id, ran and uid == obj.line_supervisor_id
                    if a or b:
                        cutover(get(uid), obj, a, b, asof, True)
        elif kind == "weekly":
            for pk, uid, d in (
                qs.filter(period("start_date")).values_list("pk", "user_id", "start_date").iterator()
            ):
                whole.observe(d)
                whole.counts["周报份数"] += 1
                if uid in people:
                    p = get(uid)
                    p.touch(pk)
                    p.observe(d)
                    p.misc["weeks"].add(d)
                    p.counts["周报周数"] = len(p.misc["weeks"])
        elif kind == "items":
            rows = qs.filter(
                report__start_date__gte=left.date(),
                report__start_date__lte=min(day(asof), date(year, 12, 31)),
            )
            for pk, uid, source, status, d in rows.values_list(
                "pk", "report__user_id", "task_source", "status", "report__start_date"
            ).iterator():
                for p in [whole] + ([get(uid)] if uid in people else []):
                    p.touch(pk)
                    p.observe(d)
                    p.counts["记录条目"] += 1
                    p.counts["日常工作" if source == "daily" else "专项工作"] += 1
                    if status == "completed":
                        p.counts["标为完成"] += 1
        elif kind == "oa":
            dt, parent = (
                ("decided_at", "instance_id") if "Workflow" in label else ("completed_at", "order_id")
            )
            for pk, uid, t, ref in (
                qs.filter(period(dt), decided_by__isnull=False)
                .values_list("pk", "decided_by_id", dt, parent)
                .iterator()
            ):
                for p in [whole] + ([get(uid)] if uid in people else []):
                    p.touch(pk, t)
                    p.misc["parents"].add(ref)
                    p.counts["办理节点"] += 1
                    p.counts["关联流程" if dt == "decided_at" else "关联工单"] = len(p.misc["parents"])
        elif kind == "rms":
            rows = qs.filter(
                execution_status__in=["completed", "confirmed"],
                feedback_data__config_date__startswith=f"{year}-",
            )
            for pk, uid, feedback in rows.values_list("pk", "assignee_id", "feedback_data").iterator():
                try:
                    d = date.fromisoformat(str(feedback.get("config_date", ""))[:10])
                except (ValueError, AttributeError):
                    continue
                if inyear(d, year, asof):
                    whole.observe(d)
                    whole.counts["完成任务"] += 1
                    if uid in people:
                        p = get(uid)
                        p.touch(pk, d)
                        p.counts["完成任务"] += 1
        elif kind == "contract":
            active = qs.filter(
                Q(end_date__gte=left.date()) | Q(end_date__isnull=True),
                start_date__lte=min(day(asof), date(year, 12, 31)),
            )
            for pk, uid, a, z in active.values_list(
                "pk", "compliance_manager_id", "start_date", "end_date"
            ).iterator():
                ceiling = min(day(asof), date(year, 12, 31))
                span = (max(a, left.date()), min(z or ceiling, ceiling))
                whole.observe(*span)
                whole.counts["合同期覆盖本年"] += 1
                if uid in people:
                    p = get(uid)
                    p.touch(pk)
                    p.observe(*span)
                    p.counts["合规管理合同"] += 1
        if kind == "fault":
            finish_fault(whole)
        if kind == "cut":
            finish_cutover(whole)
        check["coverage"] = "已统计" if whole.counts else "未检出符合条件的记录"
        if whole.counts:
            data = whole.dump()
            if data["bounds"]:
                check["coverage"] = " — ".join(data["bounds"])
            data.update(ids=[], days=[])
            platform[label] = data
    for uid, parts in people.items():
        cleaned = {}
        for key, p in parts.items():
            if p.kind == "fault":
                finish_fault(p)
            if p.kind == "cut":
                finish_cutover(p)
            dumped = p.dump()
            if p.kind == "log":
                dumped["requests"] = sorted(p.misc.get("req_map", {}).items())
                if not dumped["requests"] and not dumped["ids"]:
                    continue
            elif not dumped["metrics"]:
                continue
            cleaned[key] = dumped
        people[uid] = cleaned
    return people, {"platform": platform, "checks": checks}
