from django.urls import path

from contabil import views

app_name = "contabil"

urlpatterns = [
    path("plano-de-contas/", views.plano_contas, name="plano_contas"),
    path("plano-de-contas/nova/", views.conta_criar, name="conta_criar"),
    path("plano-de-contas/<int:pk>/editar/", views.conta_editar, name="conta_editar"),
    path("plano-de-contas/<int:pk>/ativar-inativar/", views.conta_inativar, name="conta_inativar"),
    path("plano-de-contas/<int:pk>/excluir/", views.conta_excluir, name="conta_excluir"),
    path("categorias/", views.vinculo_categorias, name="vinculo_categorias"),
    path("configuracao/", views.configuracao, name="configuracao"),
    path("lancamentos/novo/", views.lancamento_criar, name="lancamento_criar"),
    path("lancamentos/<int:pk>/", views.lancamento_detalhe, name="lancamento_detalhe"),
    path("lancamentos/<int:pk>/estornar/", views.lancamento_estornar, name="lancamento_estornar"),
    path("regras/", views.regras, name="regras"),
    path("pendencias/", views.pendencias, name="pendencias"),
    path("pendencias/reprocessar/", views.pendencia_reprocessar, name="pendencia_reprocessar"),
    path("diario/", views.diario, name="diario"),
    path("razao/", views.razao, name="razao"),
    path("balancete/", views.balancete, name="balancete"),
    path("balanco/", views.balanco, name="balanco"),
    path("dre/", views.dre, name="dre"),
    path("fechamento/", views.fechamento, name="fechamento"),
    path("fechamento/<int:ano>/<int:mes>/fechar/", views.periodo_fechar, name="periodo_fechar"),
    path("fechamento/<int:ano>/<int:mes>/reabrir/", views.periodo_reabrir, name="periodo_reabrir"),
]
