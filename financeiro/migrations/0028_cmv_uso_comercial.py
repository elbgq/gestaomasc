import unicodedata

from django.db import migrations

# O CMV é calculado nas vendas (custo médio dos produtos vendidos) e o DRE já soma esse valor;
# um CMV lançado à mão no Financeiro contaria o custo duas vezes. O CSP continua livre,
# porque o custo dos serviços não é calculado pelo sistema.
NOMES_CMV = {"cmv", "cpv", "custo das mercadorias vendidas"}


def _normalizar(nome):
    sem_acento = unicodedata.normalize("NFKD", nome or "").encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().split())


def marcar_cmv(apps, schema_editor):
    Categoria = apps.get_model("financeiro", "FinanceiroCategoria")
    ids = [c.pk for c in Categoria.objects.all() if _normalizar(c.nome) in NOMES_CMV]
    Categoria.objects.filter(pk__in=ids).update(uso_comercial=True)


class Migration(migrations.Migration):

    dependencies = [
        ("financeiro", "0027_categoria_uso_comercial"),
    ]

    operations = [
        migrations.RunPython(marcar_cmv, migrations.RunPython.noop),
    ]
