# Carrega o plano de contas inicial (contabil/plano_padrao.py) e a data de início da contabilidade.
# Só cria o que ainda não existe: rodar de novo não duplica nem altera contas editadas pela tela.
from datetime import date

from django.db import migrations


def carregar_plano(apps, schema_editor):
    from contabil.plano_padrao import NATUREZA_POR_RAIZ, PLANO_PADRAO

    ContaContabil = apps.get_model("contabil", "ContaContabil")
    ConfiguracaoContabil = apps.get_model("contabil", "ConfiguracaoContabil")

    por_codigo = {c.codigo: c for c in ContaContabil.objects.all()}
    for codigo, nome, tipo, redutora in PLANO_PADRAO:
        if codigo in por_codigo:
            continue
        mae = por_codigo.get(codigo.rsplit(".", 1)[0]) if "." in codigo else None
        por_codigo[codigo] = ContaContabil.objects.create(
            codigo=codigo, nome=nome, tipo=tipo, redutora=redutora,
            natureza=NATUREZA_POR_RAIZ[codigo.split(".")[0]], conta_mae=mae, ativa=True,
        )

    ConfiguracaoContabil.objects.get_or_create(pk=1, defaults={"data_inicio": date(2026, 4, 1)})


class Migration(migrations.Migration):

    dependencies = [
        ("contabil", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(carregar_plano, migrations.RunPython.noop),
    ]
