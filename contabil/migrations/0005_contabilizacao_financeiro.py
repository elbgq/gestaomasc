# Etapa 4: novos papéis das regras (financeiro e devoluções), novas origens de lançamento e a conta
# 1.1.01.004 Valores em trânsito. A parte de dados só cria o que falta (mesma rotina da 0004).

from django.db import migrations, models

from contabil.migrations._dados import criar_contas_e_regras


class Migration(migrations.Migration):

    dependencies = [
        ("contabil", "0004_contabilizacao_automatica"),
    ]

    operations = [
        migrations.AlterField(
            model_name="lancamentocontabil",
            name="origem",
            field=models.CharField(
                choices=[
                    ("MANUAL", "Manual"),
                    ("ABERTURA", "Saldos de abertura"),
                    ("ESTORNO", "Estorno"),
                    ("COMPRA", "Compra"),
                    ("VENDA", "Venda"),
                    ("QUITACAO", "Quitação"),
                    ("DEVOLUCAO", "Devolução"),
                    ("TITULO", "Conta a pagar/receber"),
                    ("CAIXA", "Movimento de caixa"),
                ],
                default="MANUAL",
                max_length=20,
                verbose_name="Origem",
            ),
        ),
        migrations.AlterField(
            model_name="regracontabil",
            name="papel",
            field=models.CharField(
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
                    ("CONTAS_PAGAR", "Contas a pagar de lançamentos e contas manuais"),
                    (
                        "CONTAS_RECEBER",
                        "Contas a receber de lançamentos e contas manuais",
                    ),
                    (
                        "CAIXA",
                        "Caixa (movimento sem caixa ou caixa sem conta contábil)",
                    ),
                    (
                        "AJUSTE_CAIXA",
                        "Contrapartida de sangria, reforço e movimento manual de caixa",
                    ),
                    ("JUROS_PAGOS", "Juros e multas pagos"),
                    ("JUROS_RECEBIDOS", "Juros e multas recebidos"),
                    ("DESCONTOS_OBTIDOS", "Desconto obtido ao pagar título"),
                    ("DESCONTOS_CONCEDIDOS", "Desconto concedido ao receber título"),
                    ("DEVOLUCAO_VENDA", "Devoluções de vendas"),
                    ("CREDITO_CLIENTES", "Crédito de cliente gerado por devolução"),
                    (
                        "CREDITO_FORNECEDORES",
                        "Crédito com fornecedor gerado por devolução",
                    ),
                ],
                max_length=30,
                unique=True,
                verbose_name="Papel",
            ),
        ),
        migrations.RunPython(criar_contas_e_regras, migrations.RunPython.noop),
    ]
