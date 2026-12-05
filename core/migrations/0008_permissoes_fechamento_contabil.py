from django.contrib.auth.management import create_permissions
from django.db import migrations


def dar_permissoes_periodos(apps, schema_editor):
    from core.grupos import GRUPOS_PADRAO, permissoes_do_grupo

    # As permissões dos modelos novos só seriam criadas no fim do migrate; aqui precisamos delas antes
    app_config = apps.get_app_config("contabil")
    app_config.models_module = True
    create_permissions(app_config, apps=apps, verbosity=0)
    app_config.models_module = None

    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    # Administrador: consultar, fechar e reabrir meses; Financeiro: consultar quais meses estão fechados
    for nome, regras in GRUPOS_PADRAO.items():
        grupo = Group.objects.filter(name=nome).first()
        if not grupo:
            continue
        novas = [p for p in permissoes_do_grupo(Permission, regras)
                 if p.content_type.app_label == "contabil" and p.content_type.model == "periodocontabil"]
        grupo.permissions.add(*novas)


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0007_permissoes_regras_contabeis"),
        ("contabil", "0006_fechamento_mensal"),
    ]

    operations = [
        migrations.RunPython(dar_permissoes_periodos, migrations.RunPython.noop),
    ]
