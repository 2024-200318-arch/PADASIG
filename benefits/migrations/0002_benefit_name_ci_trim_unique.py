from django.db import migrations, models
from django.db.models.functions import Lower, Trim


def normalize_and_merge_programs(apps, schema_editor):
    Benefit = apps.get_model("benefits", "Benefit")
    Announcement = apps.get_model("announcements", "Announcement")
    groups = {}
    for benefit in Benefit.objects.order_by("pk"):
        normalized = " ".join((benefit.name or "").split())
        groups.setdefault(normalized.casefold(), []).append((benefit, normalized))
    for rows in groups.values():
        keep, normalized = next(
            ((benefit, clean) for benefit, clean in rows if benefit.name == clean),
            rows[0],
        )
        for benefit, _ in rows:
            if benefit.pk == keep.pk:
                continue
            Announcement.objects.filter(benefit_id=benefit.pk).update(benefit_id=keep.pk)
            benefit.delete()
        if keep.name != normalized:
            keep.name = normalized
            keep.save(update_fields=["name"])


class Migration(migrations.Migration):
    dependencies = [
        ("benefits", "0001_initial"),
        ("announcements", "0012_account_deletion_history"),
    ]

    operations = [
        migrations.RunPython(normalize_and_merge_programs, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="benefit",
            constraint=models.UniqueConstraint(
                Lower(Trim("name")),
                name="benefit_name_ci_trim_unique",
            ),
        ),
    ]
