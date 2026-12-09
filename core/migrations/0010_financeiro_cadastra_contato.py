from django.db import migrations


def dar_add_contato_ao_financeiro(apps, schema_editor):
    # O grupo Financeiro passa a poder cadastrar contatos (modal "Novo contato" do Novo lançamento)
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    grupo = Group.objects.filter(name="Financeiro").first()
    perm = Permission.objects.filter(content_type__app_label="cadastros", codename="add_contato").first()
    if grupo and perm:
        grupo.permissions.add(perm)


def tirar_add_contato_do_financeiro(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    grupo = Group.objects.filter(name="Financeiro").first()
    perm = Permission.objects.filter(content_type__app_label="cadastros", codename="add_contato").first()
    if grupo and perm:
        grupo.permissions.remove(perm)


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0009_contabil_so_administrador"),
    ]

    operations = [
        migrations.RunPython(dar_add_contato_ao_financeiro, tirar_add_contato_do_financeiro),
    ]
