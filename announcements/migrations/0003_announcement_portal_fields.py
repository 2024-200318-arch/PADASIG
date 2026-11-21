import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("announcements", "0002_record_guards")]

    operations = [
        migrations.AlterField(
            model_name="announcement",
            name="benefit",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name="announcements", to="benefits.benefit",
            ),
        ),
        migrations.AddField(
            model_name="announcement", name="photo",
            field=models.FileField(blank=True, upload_to="announcement_photos/%Y/%m/"),
        ),
        migrations.AddField(
            model_name="announcement", name="deadline",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="announcement", name="help_desk_note",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="announcement", name="show_list_to_seniors",
            field=models.BooleanField(default=False),
        ),
    ]
