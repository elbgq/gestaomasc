from django.apps import AppConfig


class ContabilConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "contabil"
    verbose_name = "Contabilidade"

    def ready(self):
        from contabil import signals  # noqa: F401  (contabilização do Financeiro, Etapa 4)
