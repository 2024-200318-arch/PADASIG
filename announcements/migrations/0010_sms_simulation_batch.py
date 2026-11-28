from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("announcements", "0009_grant_remove_announcement"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="AnnouncementSMSBatch",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("enabled", models.BooleanField(default=False)),
                ("message", models.TextField(blank=True, max_length=1000)),
                ("mode", models.CharField(choices=[("simulation", "Simulation Mode")], default="simulation", editable=False, max_length=12)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("announcement", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="sms_batch", to="announcements.announcement")),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="created_sms_simulation_batches", to=settings.AUTH_USER_MODEL)),
                ("updated_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="updated_sms_simulation_batches", to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name="AnnouncementSMSRecipient",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("senior_id_snapshot", models.CharField(max_length=5)),
                ("full_name", models.CharField(max_length=200)),
                ("contact_number", models.CharField(blank=True, max_length=30)),
                ("normalized_number", models.CharField(blank=True, max_length=13)),
                ("status", models.CharField(choices=[("ready", "Ready"), ("missing", "Missing"), ("invalid", "Invalid"), ("duplicate", "Duplicate")], max_length=10)),
                ("batch", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="recipients", to="announcements.announcementsmsbatch")),
                ("senior", models.ForeignKey(db_column="senior_record_id", on_delete=django.db.models.deletion.PROTECT, related_name="sms_simulation_recipients", to="accounts.senior")),
            ],
            options={"ordering": ["senior_id_snapshot"]},
        ),
        migrations.AddConstraint(
            model_name="announcementsmsrecipient",
            constraint=models.UniqueConstraint(fields=("batch", "senior"), name="unique_sms_simulation_recipient"),
        ),
        migrations.AddIndex(
            model_name="announcementsmsrecipient",
            index=models.Index(fields=["batch", "status"], name="sms_batch_status_idx"),
        ),
    ]
