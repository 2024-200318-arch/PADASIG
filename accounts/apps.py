from django.apps import AppConfig
from django.db.models.signals import post_migrate


def configure_administrator(sender, **kwargs):
    from .administration import ensure_administrator
    ensure_administrator()


class AccountsConfig(AppConfig):
    name = 'accounts'
    default_auto_field = 'django.db.models.BigAutoField'

    def ready(self):
        post_migrate.connect(configure_administrator, dispatch_uid='accounts.administrator_permissions')
