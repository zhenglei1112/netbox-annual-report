from netbox.plugins import PluginConfig

from .version import VERSION


class AnnualConfig(PluginConfig):
    name = "netbox_annual_report"
    verbose_name = "年度报告"
    version = VERSION
    base_url = "annual-report"
    min_version = "4.4.2"
    max_version = "4.7.99"
    default_settings = {
        "batch_timeout_minutes": 30,
        "cutoff_drift_seconds": 60,
    }

    def ready(self):
        super().ready()
        from . import jobs  # noqa: F401


config = AnnualConfig
