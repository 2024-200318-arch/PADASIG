from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("announcements", "0010_sms_simulation_batch")]

    operations = [
        migrations.AlterField(
            model_name="announcementsmsbatch",
            name="mode",
            field=models.CharField(
                choices=[("simulation", "Simulation Mode"), ("live", "Live Mode")],
                default="simulation", editable=False, max_length=12,
            ),
        ),
        migrations.AddField(
            model_name="announcementnotificationdispatch", name="mode",
            field=models.CharField(
                choices=[("simulation", "Simulation Mode"), ("live", "Live Mode")],
                default="simulation", max_length=12,
            ),
        ),
        migrations.AddField(
            model_name="announcementnotificationdispatch", name="status",
            field=models.CharField(
                choices=[
                    ("simulated", "Simulated"), ("queued", "Queued"),
                    ("submitting", "Submitting"), ("submitted", "Submitted to provider"),
                    ("completed", "Completed"), ("partial_success", "Partially successful"),
                    ("failed", "Failed"), ("unknown", "Unknown"),
                    ("cancelled", "Cancelled"),
                ],
                db_index=True, default="simulated", max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="announcementnotificationdispatch", name="provider",
            field=models.CharField(default="textbee", max_length=30),
        ),
        migrations.AddField(
            model_name="announcementnotificationdispatch", name="provider_batch_id",
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.AddField(
            model_name="announcementnotificationdispatch", name="message",
            field=models.TextField(blank=True, max_length=1000),
        ),
        migrations.AddField(
            model_name="announcementnotificationdispatch", name="recipient_count",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="announcementnotificationdispatch", name="invalid_recipient_count",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="announcementnotificationdispatch", name="segment_count",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="announcementnotificationdispatch", name="status_counts",
            field=models.JSONField(blank=True, default=dict),
        ),
        migrations.AddField(
            model_name="announcementnotificationdispatch", name="error_code",
            field=models.CharField(blank=True, max_length=40),
        ),
        migrations.AddField(
            model_name="announcementnotificationdispatch", name="error_message",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="announcementnotificationdispatch", name="submitted_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="announcementnotificationdispatch", name="completed_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="announcementnotificationdispatch", name="updated_at",
            field=models.DateTimeField(auto_now=True),
        ),
    ]
