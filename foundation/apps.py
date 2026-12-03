from django.apps import AppConfig
from django.utils.module_loading import autodiscover_modules


class FoundationConfig(AppConfig):
    name = "foundation"
    verbose_name = "Nền tảng dùng chung"

    def ready(self):
        # Each installed app may describe itself in a ``module.py``.
        autodiscover_modules("module")
