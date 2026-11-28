from django.db import migrations


def grant_remove_announcement(apps, schema_editor):
    ContentType = apps.get_model("contenttypes", "ContentType")
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    content_type = ContentType.objects.get(
        app_label="announcements",
        model="announcement",
    )
    permission, _ = Permission.objects.get_or_create(
        content_type=content_type,
        codename="remove_announcement",
        defaults={"name": "Can remove announcements"},
    )
    administrator = Group.objects.filter(name="Administrator").first()
    if administrator:
        administrator.permissions.add(permission)


class Migration(migrations.Migration):
    dependencies = [
        ("announcements", "0008_announcement_removal"),
    ]

    operations = [
        migrations.RunPython(
            grant_remove_announcement,
            migrations.RunPython.noop,
        ),
    ]
