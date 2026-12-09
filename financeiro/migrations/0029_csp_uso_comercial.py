import unicodedata

from django.db import migrations

# Desde o CSP automático, cada venda de serviço já lança o custo padrão dos serviços (comercial/csp.py,
# contabilizado em 5.1.01.002). Um CSP lançado à mão no Financeiro contaria o custo duas vezes.
# A folha dos técnicos, a depreciação das ferramentas e os insumos continuam livres: vão para as
# categorias ligadas às contas 5.1.02 (custo real), que o CSP apropriado abate pela redutora 5.1.02.900.
NOMES_CSP = {"csp", "custo dos servicos prestados", "custo dos servicos", "cmv/csp"}


def _normalizar(nome):
    sem_acento = unicodedata.normalize("NFKD", nome or "").encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().split())


def marcar_csp(apps, schema_editor):
    Categoria = apps.get_model("financeiro", "FinanceiroCategoria")
    ids = [c.pk for c in Categoria.objects.all() if _normalizar(c.nome) in NOMES_CSP]
    Categoria.objects.filter(pk__in=ids).update(uso_comercial=True)


class Migration(migrations.Migration):

    dependencies = [
        ("financeiro", "0028_cmv_uso_comercial"),
    ]

    operations = [
        migrations.RunPython(marcar_csp, migrations.RunPython.noop),
    ]
