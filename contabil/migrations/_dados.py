# Rotina de dados usada pelas migrações 0004 e 0005: cria as contas do plano padrão que faltam
# (abaixo de uma mãe sintética que exista) e as regras de contabilização que faltam.
# Não altera contas nem regras já editadas pela tela.


def criar_contas_e_regras(apps, schema_editor):
    from contabil.plano_padrao import NATUREZA_POR_RAIZ, PLANO_PADRAO

    ContaContabil = apps.get_model("contabil", "ContaContabil")
    RegraContabil = apps.get_model("contabil", "RegraContabil")

    # Contas novas do plano padrão (ex.: 1.1.04.003 na etapa 3, 1.1.01.004 na etapa 4)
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

