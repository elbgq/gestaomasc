from django.contrib import admin

from contabil.models import ConfiguracaoContabil, ContaContabil, LancamentoContabil, PartidaContabil, RegraContabil


@admin.register(ContaContabil)
class ContaContabilAdmin(admin.ModelAdmin):
    list_display = ("codigo", "nome", "natureza", "tipo", "redutora", "ativa")
    list_filter = ("natureza", "tipo", "ativa")
    search_fields = ("codigo", "nome")
    ordering = ("codigo",)


@admin.register(ConfiguracaoContabil)
class ConfiguracaoContabilAdmin(admin.ModelAdmin):
    list_display = ("data_inicio", "atualizada_em")


class PartidaInline(admin.TabularInline):
    model = PartidaContabil
    extra = 0
    can_delete = False
    readonly_fields = ("conta", "tipo", "valor", "historico")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(LancamentoContabil)
class LancamentoContabilAdmin(admin.ModelAdmin):
    # Só consulta: lançamentos são gravados pelas telas da Contabilidade e corrigidos por estorno
    list_display = ("numero", "data", "historico", "origem", "usuario")
    list_filter = ("origem",)
    search_fields = ("historico", "numero")
    inlines = [PartidaInline]
    readonly_fields = ("numero", "data", "historico", "origem", "content_type", "object_id", "estorno_de", "usuario", "criado_em")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(RegraContabil)
class RegraContabilAdmin(admin.ModelAdmin):
    # A tela principal é Contabilidade > Regras de contabilização
    list_display = ("papel", "conta")
    list_select_related = ("conta",)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
