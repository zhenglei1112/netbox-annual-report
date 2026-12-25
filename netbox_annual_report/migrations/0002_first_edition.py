from django.db import migrations


def seed(apps, schema_editor):
    apps.get_model("netbox_annual_report", "Edition").objects.get_or_create(year=2026)


class Migration(migrations.Migration):
    dependencies = [("netbox_annual_report", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
