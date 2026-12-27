from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class TasksConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.tasks"
    label = "tasks"
    verbose_name = _("Tasks")

    def ready(self):
        # Import signal handlers here once added, e.g.:
        # import apps.tasks.signals  # noqa: F401
        pass