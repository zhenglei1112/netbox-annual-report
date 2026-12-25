from netbox.jobs import JobRunner, system_job

from .publish import generate, tick


@system_job(interval=1)
class Schedule(JobRunner):
    class Meta:
        name = "年度报告 · 检查发布计划"

    def run(self, *args, **kwargs):
        tick()


class Rebuild(JobRunner):
    class Meta:
        name = "年度报告 · 手动生成"

    def run(self, edition_id, actor_id, **kwargs):
        try:
            generate(edition_id, True, actor_id)
        except Exception:
            raise RuntimeError("年度报告生成异常，请检查管理中心") from None
