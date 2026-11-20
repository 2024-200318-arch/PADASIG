from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import migrations, models


def copy_legacy_sizes(apps, schema_editor):
    Senior = apps.get_model("accounts", "Senior")
    for old, value in (("normal", 100), ("large", 115), ("xlarge", 130)):
        Senior.objects.filter(text_size=old).update(text_size_percent=value)


class Migration(migrations.Migration):
    dependencies = [("accounts", "0002_loginthrottle")]

    operations = [
        migrations.AddField(
            model_name="senior", name="text_size_percent",
            field=models.DecimalField(max_digits=5, decimal_places=2, default=100, validators=[MinValueValidator(90), MaxValueValidator(130)]),
        ),
        migrations.RunPython(copy_legacy_sizes, migrations.RunPython.noop),
        migrations.RemoveField(model_name="senior", name="text_size"),
        migrations.RenameField(model_name="senior", old_name="text_size_percent", new_name="text_size"),
    ]
