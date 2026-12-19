from django.apps import AppConfig


class WorkflowsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "workflows"
    verbose_name = "Quy trình"

    def ready(self):
        try:  # optional: readable rows in the software's activity log
            from activity_log.catalog import register
        except ImportError:
            return
        from .activity import ACTIVITY

        register(**ACTIVITY)
