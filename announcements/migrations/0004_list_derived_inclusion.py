from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("announcements", "0003_announcement_portal_fields")]

    operations = [
        migrations.AddField(
            model_name="announcement", name="list_file",
            field=models.FileField(blank=True, upload_to="beneficiary_lists/%Y/%m/"),
        ),
        migrations.RemoveConstraint(
            model_name="inclusionrecord", name="valid_inclusion_status",
        ),
        migrations.RemoveField(
            model_name="inclusionrecord", name="status",
        ),
    ]
