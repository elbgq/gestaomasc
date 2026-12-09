# O custo-hora e os tempos dos serviços (CSP) ficam só com o Administrador. Tira a permissão do Gerente
# (a versão anterior da 0009 a dava também ao Gerente).
from django.db import migrations


def tirar_do_gerente(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    perm = Permission.objects.filter(content_type__app_label="cadastros", codename="definir_custo_servicos").first()
    if perm:
        for grupo in Group.objects.exclude(name="Administrador"):
            grupo.permissions.remove(perm)


class Migration(migrations.Migration):

    dependencies = [
        ("cadastros", "0009_custo_servicos"),
    ]

    operations = [
        migrations.RunPython(tirar_do_gerente, migrations.RunPython.noop),
    ]
