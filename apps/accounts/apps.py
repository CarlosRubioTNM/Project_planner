from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class AccountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.accounts"
    label = "accounts"
    verbose_name = _("Accounts & Users")

    def ready(self):
        # Import signal handlers here once added, e.g.:
        # import apps.accounts.signals  # noqa: F401
        pass