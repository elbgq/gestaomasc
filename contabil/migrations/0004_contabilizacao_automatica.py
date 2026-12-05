# Etapa 3: regras de contabilização automática, pendências e a conta "IPI a recuperar".
# A parte de dados só cria o que falta: não altera contas nem regras já editadas pela tela.

import django.db.models.deletion
from django.db import migrations, models


def criar_regras(apps, schema_editor):
    from contabil.plano_padrao import NATUREZA_POR_RAIZ, PLANO_PADRAO

    ContaContabil = apps.get_model("contabil", "ContaContabil")
    RegraContabil = apps.get_model("contabil", "RegraContabil")

    # Contas novas do plano padrão (bancos já migrados antes da etapa 3 não têm 1.1.04.003)
    por_codigo = {c.codigo: c for c in ContaContabil.objects.all()}
    for codigo, nome, tipo, redutora in PLANO_PADRAO:
        if codigo in por_codigo or "." not in codigo:
            continue
        mae = por_codigo.get(codigo.rsplit(".", 1)[0])
        if mae is None or mae.tipo != "S":
            continue
        por_codigo[codigo] = ContaContabil.objects.create(
            codigo=codigo, nome=nome, tipo=tipo, redutora=redutora,
            natureza=NATUREZA_POR_RAIZ[codigo.split(".")[0]], conta_mae=mae, ativa=True,
        )

    # Papéis da contabilização automática apontando para as contas padrão
    from contabil.models import RegraContabil as RegraAtual
    for papel, codigo in RegraAtual.CONTA_PADRAO.items():
        conta = por_codigo.get(codigo)
        if conta is None or conta.tipo != "A":
            continue  # fica sem regra; a tela de regras mostra e a contabilização gera pendência
        RegraContabil.objects.get_or_create(papel=papel, defaults={"conta": conta})


class Migration(migrations.Migration):

    dependencies = [
        ("contabil", "0003_lancamentos"),
        ("contenttypes", "0002_remove_content_type_name"),
    ]

    operations = [
        migrations.AddField(
            model_name="configuracaocontabil",
            name="contabilizar_automatico",
            field=models.BooleanField(
                default=True,
                help_text="Desmarcado, compras e vendas finalizadas não geram lançamentos (dá para gerar depois pelo comando contabilizar_historico).",
                verbose_name="Contabilizar compras e vendas automaticamente",
            ),
        ),
        migrations.CreateModel(
            name="RegraContabil",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "papel",
                    models.CharField(
                        choices=[
                            ("CLIENTES", "Clientes a receber"),
                            ("RECEITA_MERCADORIAS", "Receita de venda de mercadorias"),
                            ("RECEITA_SERVICOS", "Receita de prestação de serviços"),
                            ("DESCONTO_VENDA", "Desconto dado no total da venda"),
                            ("ACRESCIMO_VENDA", "Acréscimo cobrado no total da venda"),
                            ("CMV", "Custo das mercadorias vendidas (CMV)"),
                            ("ESTOQUE", "Estoque de mercadorias"),
                            ("FORNECEDORES", "Fornecedores a pagar"),
                            ("ICMS_RECUPERAR", "ICMS a recuperar (crédito na compra)"),
                            (
                                "PIS_COFINS_RECUPERAR",
                                "PIS e COFINS a recuperar (crédito na compra)",
                            ),
                            ("IPI_RECUPERAR", "IPI a recuperar (crédito na compra)"),
                        ],
                        max_length=30,
                        unique=True,
                        verbose_name="Papel",
                    ),
                ),
                (
                    "conta",
                    models.ForeignKey(
                        limit_choices_to={"tipo": "A"},
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="regras",
                        to="contabil.contacontabil",
                        verbose_name="Conta",
                    ),
                ),
            ],
            options={
                "verbose_name": "Regra de contabilização",
                "verbose_name_plural": "Regras de contabilização",
                "default_permissions": ("view", "change"),
            },
        ),
        migrations.CreateModel(
            name="PendenciaContabil",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("object_id", models.PositiveIntegerField()),
                ("evento", models.CharField(max_length=20)),
                ("mensagem", models.TextField()),
                ("criada_em", models.DateTimeField(auto_now=True)),
                (
                    "content_type",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        to="contenttypes.contenttype",
                    ),
                ),
            ],
            options={
                "verbose_name": "Pendência contábil",
                "verbose_name_plural": "Pendências contábeis",
                "default_permissions": (),
                "constraints": [
                    models.UniqueConstraint(
                        fields=("content_type", "object_id", "evento"),
                        name="pendencia_contabil_unica",
                    )
                ],
            },
        ),
        migrations.RunPython(criar_regras, migrations.RunPython.noop),
    ]
