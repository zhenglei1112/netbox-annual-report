"""Isolated Django harness. No NetBox database, Redis or production settings."""

import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import django
from django.apps import AppConfig
from django.conf import settings


class PluginConfig(AppConfig):
    def _load_resource(self, *args):
        pass


class JobRunner:
    pass


class Dummy:
    def __init__(self, *args, **kwargs):
        pass


for name in ("netbox", "netbox.plugins", "netbox.jobs"):
    sys.modules[name] = types.ModuleType(name)
sys.modules["netbox.plugins"].PluginConfig = PluginConfig
sys.modules["netbox.plugins"].PluginTemplateExtension = Dummy
sys.modules["netbox.jobs"].JobRunner = JobRunner
sys.modules["netbox.jobs"].system_job = lambda interval: lambda cls: cls
settings.configure(
    SECRET_KEY="tests-only",
    INSTALLED_APPS=[
        "django.contrib.auth",
        "django.contrib.contenttypes",
        "django.contrib.sessions",
        "django.contrib.messages",
        "netbox_annual_report.apps.TestConfig",
    ],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
    USE_TZ=True,
    TIME_ZONE="UTC",
    DEFAULT_AUTO_FIELD="django.db.models.BigAutoField",
    STATIC_URL="/static/",
    ROOT_URLCONF="routes",
    ALLOWED_HOSTS=["testserver", "localhost", "127.0.0.1"],
    MIDDLEWARE=[
        "django.contrib.sessions.middleware.SessionMiddleware",
        "django.contrib.auth.middleware.AuthenticationMiddleware",
        "django.contrib.messages.middleware.MessageMiddleware",
    ],
    TEMPLATES=[
        {
            "BACKEND": "django.template.backends.django.DjangoTemplates",
            "APP_DIRS": True,
            "DIRS": [Path(__file__).parent / "templates"],
            "OPTIONS": {
                "context_processors": [
                    "django.template.context_processors.request",
                    "django.contrib.messages.context_processors.messages",
                ]
            },
        }
    ],
)


class TestConfig(AppConfig):
    name = "netbox_annual_report"


sys.modules["netbox_annual_report.apps"] = types.ModuleType("netbox_annual_report.apps")
sys.modules["netbox_annual_report.apps"].TestConfig = TestConfig
django.setup()
if __name__ == "__main__":
    from django.core.management import call_command

    call_command("makemigrations", "netbox_annual_report", skip_checks=True)
