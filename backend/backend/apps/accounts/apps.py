from django.apps import AppConfig

class AccountsConfig(AppConfig):
    name = "apps.accounts"
    label = "accounts"

    def ready(self):
        from django.db.models.signals import post_migrate
        from .roles import ensure_roles
        post_migrate.connect(ensure_roles, sender=self, dispatch_uid="fixpro.accounts.roles")
