from django.db import migrations


def remove_targeted_orphan_activity(apps, schema_editor):
    """Irreversibly remove only ordinary activity previously anonymized on deletion.

    A non-null UUIDField is structurally a valid, non-empty anonymized reference.
    Re-running this queryset is safe because already-deleted rows no longer match.
    AdministrativeAudit and all announcement history models are intentionally out
    of scope.
    """
    ChangeLog = apps.get_model("accounts", "ChangeLog")
    ChangeLog.objects.filter(
        senior__isnull=True,
        details__account_anonymized=True,
        subject_reference__isnull=False,
    ).delete()


class Migration(migrations.Migration):
    atomic = True

    dependencies = [
        ("accounts", "0008_account_deletion_history"),
    ]

    operations = [
        migrations.RunPython(
            remove_targeted_orphan_activity,
            reverse_code=migrations.RunPython.noop,
        ),
    ]
