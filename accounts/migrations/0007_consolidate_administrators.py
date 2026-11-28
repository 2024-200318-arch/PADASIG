from django.db import migrations


def consolidate(apps, schema_editor):
    Group = apps.get_model('auth', 'Group')
    User = apps.get_model('accounts', 'User')
    group, _ = Group.objects.using(schema_editor.connection.alias).get_or_create(name='Administrator')
    legacy = Group.objects.using(schema_editor.connection.alias).filter(name__in=['OSCA Editor','OSCA Publisher','System Administrator'])
    for user in User.objects.using(schema_editor.connection.alias).filter(is_staff=True, groups__in=legacy).distinct():
        user.groups.add(group)
        user.groups.remove(*legacy)
    # Keep empty legacy group records and all authored/audit records intact.


class Migration(migrations.Migration):
    dependencies = [('accounts','0006_administrator_account_workflows')]
    operations = [migrations.RunPython(consolidate, migrations.RunPython.noop)]
