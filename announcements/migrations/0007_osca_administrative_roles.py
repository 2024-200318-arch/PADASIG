from django.db import migrations


def create_osca_groups(apps, schema_editor):
    from announcements.roles import ensure_osca_groups
    ensure_osca_groups()


class Migration(migrations.Migration):
    dependencies = [
        ("announcements", "0006_alter_announcement_options_announcement_archived_at_and_more"),
    ]

    operations = [
        migrations.RunPython(create_osca_groups, migrations.RunPython.noop),
    ]
