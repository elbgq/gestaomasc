import unicodedata

from django.db import migrations, models

# Categorias que o código do Comercial cria e usa (Compras, Receita de Vendas, devoluções)
# e os nomes de venda/compra cadastrados à mão. Comparação sem acento e sem maiúsculas.
NOMES_COMERCIAL = {
    "compras",
    "receita de vendas",
    "devolucoes de vendas",
    "devolucoes de compras",
    "venda de produtos",
    "vendas de produtos",
    "venda de servicos",
    "vendas de servicos",
}
ORIGENS_COMERCIAL = ("VENDA", "COMPRA", "DEVOLUCAO")


def _normalizar(nome):
    sem_acento = unicodedata.normalize("NFKD", nome or "").encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().split())


def marcar(apps, schema_editor):
    Categoria = apps.get_model("financeiro", "FinanceiroCategoria")
    Pagar = apps.get_model("financeiro", "FinanceiroPagar")
    Receber = apps.get_model("financeiro", "FinanceiroReceber")

    ids = {c.pk for c in Categoria.objects.all() if _normalizar(c.nome) in NOMES_COMERCIAL}
    # Categorias que já aparecem em títulos gerados por vendas, compras e devoluções
    for modelo in (Pagar, Receber):
        ids.update(
            modelo.objects.filter(origem__in=ORIGENS_COMERCIAL, categoria__isnull=False)
            .values_list("categoria_id", flat=True)
        )
    Categoria.objects.filter(pk__in=ids).update(uso_comercial=True)


class Migration(migrations.Migration):

    dependencies = [
        ("financeiro", "0026_caixa_conta_contabil"),
    ]

    operations = [
        migrations.AddField(
            model_name="financeirocategoria",
            name="uso_comercial",
            field=models.BooleanField(
                default=False,
                help_text="Marcada: a categoria some do Novo lançamento e das contas manuais do Financeiro; "
                          "continua nos títulos gerados pelo Comercial e nos relatórios.",
                verbose_name="Uso exclusivo do Comercial",
            ),
        ),
        migrations.RunPython(marcar, migrations.RunPython.noop),
    ]
