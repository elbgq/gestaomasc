from django.contrib.auth.management import create_permissions
from django.db import migrations


def dar_permissoes_lancamentos(apps, schema_editor):
    from core.grupos import GRUPOS_PADRAO, permissoes_do_grupo

    # As permissões dos modelos novos só seriam criadas no fim do migrate; aqui precisamos delas antes
    app_config = apps.get_app_config("contabil")
    app_config.models_module = True
    create_permissions(app_config, apps=apps, verbosity=0)
    app_config.models_module = None

    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    # Administrador: lançar, consultar e estornar; Financeiro: consultar Diário, Razão e Balancete
    for nome, regras in GRUPOS_PADRAO.items():
        grupo = Group.objects.filter(name=nome).first()
        if not grupo:
            continue
        novas = [p for p in permissoes_do_grupo(Permission, regras)
                 if p.content_type.app_label == "contabil" and p.content_type.model == "lancamentocontabil"]
        grupo.permissions.add(*novas)


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0005_permissoes_contabil"),
        ("contabil", "0003_lancamentos"),
    ]

    operations = [
        migrations.RunPython(dar_permissoes_lancamentos, migrations.RunPython.noop),
    ]
