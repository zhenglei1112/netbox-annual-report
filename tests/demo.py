"""Render the same report code with fictional values into a portable demonstration."""

import bootstrap  # noqa
from django.template.loader import render_to_string
from pathlib import Path
from datetime import date, timedelta
import sys


def part(title, kind, **metrics):
    return dict(title=title, kind=kind, metrics=metrics)


days = {(date(2026, 4, 15) + timedelta(days=i)).isoformat(): 1 for i in range(252) if i % 3}
data = dict(
    year=2026,
    theme="微光成网",
    name="林晓",
    joined="2023-03-17",
    asof="2027-01-07 02:00",
    sealed=False,
    demo=True,
    back="#",
    badge="网络守护者",
    tags=["光路领航员", "时光记录官", "星夜守望者"],
    days=days,
    months=[sum(s.startswith(f"2026-{m:02}") for s in days) for m in range(1, 13)],
    stats={
        "有记录的活跃日": 168,
        "最长连续天数": 2,
        "变更请求": 1250,
        "涉及对象": 2016,
        "夜间变更日": 28,
    },
    parts=[
        part(
            "网络守护",
            "fault",
            关联故障=86,
            值守人员=51,
            线路主管=35,
            运维主管=24,
            光缆中断=56,
            供电故障=18,
            空调故障=4,
            设备故障=8,
            光缆劣化=23,
            光缆抖动=12,
            中断平均恢复历时="3 小时 20 分",
        ),
        part(
            "光路割接",
            "cut",
            关联任务=50,
            登记任务=27,
            主管关联实施=50,
            完成=42,
            未完成=2,
            不理想=3,
            效果未填=3,
            完成比例="89.36%",
            未超时=40,
            超时=6,
            待判定=4,
            超时率="13.04%",
        ),
        part("工作周报", "weekly", 周报周数=45),
        part("维护工单", "oa", 办理节点=63, 关联工单=51),
        part("资源配置", "rms", 完成任务=104),
    ],
    platform=[
        part("新增站点", "count", 新增站点=36),
        part("光路割接", "cut", 实际实施=320),
        part("工作周报", "weekly", 周报份数=2815),
    ],
    modules={"设备": 1740, "站点": 276},
)
html = render_to_string("netbox_annual_report/report.html", {"payload": data})
root = Path(__file__).resolve().parents[1] / "netbox_annual_report/static/netbox_annual_report"
html = html.replace(
    '<link rel="stylesheet" href="/static/netbox_annual_report/report.css">',
    "<style>" + (root / "report.css").read_text("utf8") + "</style>",
)
for name in ["scene.js", "report.js"]:
    html = html.replace(
        f'<script defer src="/static/netbox_annual_report/{name}"></script>',
        "<script>" + (root / name).read_text("utf8") + "</script>",
    )
html = html.replace("<head>", "<head><title>微光成网 · 2026 示例</title>").replace(
    "</body>",
    """<script>document.getElementById('close-ar').onclick=e=>{e.preventDefault();location.reload()};document.getElementById('close-ar').title='重置演示'</script></body>""",
)
Path(sys.argv[1]).write_text(html, encoding="utf8")
