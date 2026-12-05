from django.db import migrations


def tirar_contabil_dos_outros_grupos(apps, schema_editor):
    # A Contabilidade passa a ser só do Administrador: os demais grupos perdem as permissões do app contabil
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    perms = Permission.objects.filter(content_type__app_label="contabil")
    for grupo in Group.objects.exclude(name="Administrador"):
        grupo.permissions.remove(*perms)


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0008_permissoes_fechamento_contabil"),
    ]

    operations = [
        migrations.RunPython(tirar_contabil_dos_outros_grupos, migrations.RunPython.noop),
    ]
