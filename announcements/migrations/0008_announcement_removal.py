from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("announcements", "0007_osca_administrative_roles"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="announcement",
            name="removed_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="announcement",
            name="removed_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="removed_announcements",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterModelOptions(
            name="announcement",
            options={
                "ordering": ["-publish_date", "-pk"],
                "permissions": [
                    ("publish_announcement", "Can publish announcements"),
                    ("archive_announcement", "Can archive announcements"),
                    ("create_announcement_revision", "Can create announcement revisions"),
                    ("send_announcement_sms", "Can record an SMS notification dispatch"),
                    ("remove_announcement", "Can remove announcements"),
                ],
            },
        ),
    ]
