from django.contrib.admin.apps import AdminConfig


class PadasigAdminConfig(AdminConfig):
    default_site = "config.admin_site.PadasigAdminSite"
