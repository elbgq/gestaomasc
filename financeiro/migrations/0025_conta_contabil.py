# Liga cada categoria financeira a uma conta do plano de contas (contabil).
# As categorias existentes recebem a conta sugerida pelo nome, pelo grupo DRE e pelo tipo
# (contabil/plano_padrao.py). O vínculo pode ser revisto em Contabilidade > Categorias e contas.

import django.db.models.deletion
from django.db import migrations, models


def ligar_categorias(apps, schema_editor):
    from contabil.plano_padrao import codigo_sugerido

    FinanceiroCategoria = apps.get_model("financeiro", "FinanceiroCategoria")
    ContaContabil = apps.get_model("contabil", "ContaContabil")
    contas = {c.codigo: c for c in ContaContabil.objects.filter(tipo="A", ativa=True)}
    for cat in FinanceiroCategoria.objects.filter(conta_contabil__isnull=True):
        conta = contas.get(codigo_sugerido(cat.nome, cat.tipo, cat.grupo_dre))
        if conta:
            cat.conta_contabil = conta
            cat.save(update_fields=["conta_contabil"])


class Migration(migrations.Migration):

    dependencies = [
        ("contabil", "0002_plano_padrao"),
        ("financeiro", "0024_origem_devolucao"),
    ]

    operations = [
        migrations.AddField(
            model_name="financeirocategoria",
            name="conta_contabil",
            field=models.ForeignKey(
                blank=True,
                help_text="Conta do plano de contas onde a contabilidade lança esta categoria",
                limit_choices_to={"tipo": "A"},
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="categorias_financeiras",
                to="contabil.contacontabil",
                verbose_name="Conta contábil",
            ),
        ),
        migrations.RunPython(ligar_categorias, migrations.RunPython.noop),
    ]
