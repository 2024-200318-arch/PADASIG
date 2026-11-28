from django.apps import apps
from django.contrib.auth.management import create_permissions
from django.contrib.auth.models import Group, Permission


EDITOR_PERMISSIONS = {
    "announcements": {
        "add_announcement", "change_announcement", "view_announcement",
        "add_announcementrequirementimage",
        "change_announcementrequirementimage",
        "delete_announcementrequirementimage",
        "view_announcementrequirementimage",
        "view_inclusionrecord", "view_announcementauditlog",
        "view_announcementnotificationdispatch",
        "create_announcement_revision",
    },
    "benefits": {"view_benefit"},
    "accounts": {"view_senior"},
}

PUBLISHER_EXTRA = {
    "publish_announcement", "archive_announcement", "send_announcement_sms",
}


def ensure_osca_groups():
    """Legacy permission fixture retained for compatibility; production setup uses accounts.administration."""
    for app_label in ("accounts", "benefits", "announcements"):
        create_permissions(apps.get_app_config(app_label), verbosity=0)

    editor, _ = Group.objects.get_or_create(name="OSCA Editor")
    publisher, _ = Group.objects.get_or_create(name="OSCA Publisher")
    administrator, _ = Group.objects.get_or_create(name="System Administrator")

    editor_permissions = Permission.objects.none()
    for app_label, codenames in EDITOR_PERMISSIONS.items():
        editor_permissions = editor_permissions | Permission.objects.filter(
            content_type__app_label=app_label,
            codename__in=codenames,
        )
    editor.permissions.set(editor_permissions.distinct())

    publisher_permissions = Permission.objects.filter(
        pk__in=editor.permissions.values_list("pk", flat=True)
    ) | Permission.objects.filter(
        content_type__app_label="announcements",
        codename__in=PUBLISHER_EXTRA,
    )
    publisher.permissions.set(publisher_permissions.distinct())
    administrator.permissions.set(Permission.objects.all())
    return editor, publisher, administrator
