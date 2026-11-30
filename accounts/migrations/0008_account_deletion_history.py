from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0007_consolidate_administrators"),
    ]

    operations = [
        migrations.AlterField(
            model_name="pendingcontactchange",
            name="reviewed_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="contact_reviews",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterField(
            model_name="changelog",
            name="senior",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="change_logs",
                to="accounts.senior",
            ),
        ),
        migrations.AddField(
            model_name="changelog",
            name="subject_reference",
            field=models.UUIDField(blank=True, db_index=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="changelog",
            constraint=models.CheckConstraint(
                condition=models.Q(("senior__isnull", False), ("subject_reference__isnull", False), _connector="OR"),
                name="changelog_current_or_anonymized",
            ),
        ),
        migrations.AlterField(
            model_name="administrativeaudit",
            name="actor",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="administrative_actions",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterField(
            model_name="administrativeaudit",
            name="target",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="administrative_history",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="administrativeaudit",
            name="actor_label",
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.AddField(
            model_name="administrativeaudit",
            name="target_label",
            field=models.CharField(blank=True, max_length=100),
        ),
    ]
