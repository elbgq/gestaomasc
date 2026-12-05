# Liga cada caixa do Financeiro a uma conta do plano de contas pelo nome:
# bancos e maquininhas em 1.1.01.002, aplicações em 1.1.01.003, os demais em 1.1.01.001 (Caixa).
# Pode ser trocado em Contabilidade > Regras de contabilização.

import django.db.models.deletion
from django.db import migrations, models


def ligar_caixas(apps, schema_editor):
    from contabil.plano_padrao import codigo_para_caixa

    Caixa = apps.get_model("financeiro", "Caixa")
    ContaContabil = apps.get_model("contabil", "ContaContabil")
    contas = {c.codigo: c for c in ContaContabil.objects.filter(tipo="A", ativa=True)}
    for caixa in Caixa.objects.filter(conta_contabil__isnull=True):
        conta = contas.get(codigo_para_caixa(caixa.nome))
        if conta:
            caixa.conta_contabil = conta
            caixa.save(update_fields=["conta_contabil"])


class Migration(migrations.Migration):

    dependencies = [
        ("contabil", "0005_contabilizacao_financeiro"),
        ("financeiro", "0025_conta_contabil"),
    ]

    operations = [
        migrations.AddField(
            model_name="caixa",
            name="conta_contabil",
            field=models.ForeignKey(
                blank=True,
                limit_choices_to={"tipo": "A"},
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="caixas_financeiros",
                to="contabil.contacontabil",
                verbose_name="Conta contábil",
            ),
        ),
        migrations.RunPython(ligar_caixas, migrations.RunPython.noop),
    ]
