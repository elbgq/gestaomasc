# contabil/plano_padrao.py
#
# Plano de contas inicial, pensado para uma pequena empresa de comércio e serviços.
# É carregado uma única vez pela migração contabil 0002. Depois disso o plano é editado pela tela
# (Contabilidade > Plano de contas): este arquivo não é lido de novo.
#
# Cada linha: (código, nome, tipo, redutora)
#   tipo: "S" = sintética (só agrupa) | "A" = analítica (recebe lançamentos)
#   redutora: True quando o saldo é ao contrário da natureza do grupo (ex.: depreciação acumulada)
# A natureza (Ativo, Passivo...) vem do primeiro dígito do código.
import re
import unicodedata

NATUREZA_POR_RAIZ = {
    "1": "ATIVO",
    "2": "PASSIVO",
    "3": "PL",
    "4": "RECEITA",
    "5": "CUSTO",
    "6": "DESPESA",
}

PLANO_PADRAO = [
    ("1", "ATIVO", "S", False),
    ("1.1", "Ativo circulante", "S", False),
    ("1.1.01", "Disponível", "S", False),
    ("1.1.01.001", "Caixa", "A", False),
    ("1.1.01.002", "Bancos conta movimento", "A", False),
    ("1.1.01.003", "Aplicações financeiras de liquidez imediata", "A", False),
    ("1.1.01.004", "Valores em trânsito (sangria, reforço e ajustes de caixa)", "A", False),
    ("1.1.02", "Créditos", "S", False),
    ("1.1.02.001", "Clientes a receber", "A", False),
    ("1.1.02.002", "(-) Perdas estimadas com clientes", "A", True),
    ("1.1.02.003", "Adiantamentos a fornecedores", "A", False),
    ("1.1.03", "Estoques", "S", False),
    ("1.1.03.001", "Estoque de mercadorias", "A", False),
    ("1.1.04", "Tributos a recuperar", "S", False),
    ("1.1.04.001", "ICMS a recuperar", "A", False),
    ("1.1.04.002", "PIS e COFINS a recuperar", "A", False),
    ("1.1.04.003", "IPI a recuperar", "A", False),
    ("1.2", "Ativo não circulante", "S", False),
    ("1.2.01", "Imobilizado", "S", False),
    ("1.2.01.001", "Imóveis", "A", False),
    ("1.2.01.002", "Móveis e utensílios", "A", False),
    ("1.2.01.003", "Máquinas e equipamentos", "A", False),
    ("1.2.01.004", "Computadores e periféricos", "A", False),
    ("1.2.01.005", "Veículos", "A", False),
    ("1.2.01.090", "(-) Depreciação acumulada", "A", True),

    ("2", "PASSIVO", "S", False),
    ("2.1", "Passivo circulante", "S", False),
    ("2.1.01", "Fornecedores", "S", False),
    ("2.1.01.001", "Fornecedores a pagar", "A", False),
    ("2.1.02", "Obrigações trabalhistas", "S", False),
    ("2.1.02.001", "Salários a pagar", "A", False),
    ("2.1.02.002", "INSS a recolher", "A", False),
    ("2.1.02.003", "FGTS a recolher", "A", False),
    ("2.1.03", "Obrigações tributárias", "S", False),
    ("2.1.03.001", "ICMS a recolher", "A", False),
    ("2.1.03.002", "PIS e COFINS a recolher", "A", False),
    ("2.1.03.003", "IRPJ e CSLL a recolher", "A", False),
    ("2.1.03.004", "ISS a recolher", "A", False),
    ("2.1.03.005", "Simples Nacional a recolher", "A", False),
    ("2.1.04", "Outras obrigações", "S", False),
    ("2.1.04.001", "Adiantamentos de clientes", "A", False),
    ("2.1.04.002", "Empréstimos e financiamentos", "A", False),
    ("2.1.04.003", "Contas a pagar diversas", "A", False),
    ("2.2", "Passivo não circulante", "S", False),
    ("2.2.01", "Exigível a longo prazo", "S", False),
    ("2.2.01.001", "Empréstimos e financiamentos a longo prazo", "A", False),

    ("3", "PATRIMÔNIO LÍQUIDO", "S", False),
    ("3.1", "Capital social", "S", False),
    ("3.1.01", "Capital social", "S", False),
    ("3.1.01.001", "Capital social integralizado", "A", False),
    ("3.2", "Lucros ou prejuízos acumulados", "S", False),
    ("3.2.01", "Lucros ou prejuízos acumulados", "S", False),
    ("3.2.01.001", "Lucros acumulados", "A", False),
    ("3.2.01.002", "(-) Prejuízos acumulados", "A", True),
    ("3.2.01.003", "Resultado do exercício", "A", False),

    ("4", "RECEITAS", "S", False),
    ("4.1", "Receita operacional bruta", "S", False),
    ("4.1.01", "Vendas e serviços", "S", False),
    ("4.1.01.001", "Venda de mercadorias", "A", False),
    ("4.1.01.002", "Prestação de serviços", "A", False),
    ("4.2", "(-) Deduções da receita", "S", True),
    ("4.2.01", "(-) Deduções da receita", "S", True),
    ("4.2.01.001", "(-) Devoluções de vendas", "A", True),
    ("4.2.01.002", "(-) Descontos incondicionais concedidos", "A", True),
    ("4.2.01.003", "(-) ICMS sobre vendas", "A", True),
    ("4.2.01.004", "(-) PIS e COFINS sobre vendas", "A", True),
    ("4.2.01.005", "(-) ISS sobre serviços", "A", True),
    ("4.2.01.006", "(-) Simples Nacional", "A", True),
    ("4.3", "Outras receitas", "S", False),
    ("4.3.01", "Receitas financeiras", "S", False),
    ("4.3.01.001", "Juros e multas recebidos", "A", False),
    ("4.3.01.002", "Descontos obtidos", "A", False),
    ("4.3.01.003", "Rendimentos de aplicações financeiras", "A", False),
    ("4.3.02", "Outras receitas operacionais", "S", False),
    ("4.3.02.001", "Receitas de aluguéis", "A", False),
    ("4.3.02.002", "Outras receitas", "A", False),

    ("5", "CUSTOS", "S", False),
    ("5.1", "Custos das vendas", "S", False),
    ("5.1.01", "Custos das vendas e serviços", "S", False),
    ("5.1.01.001", "CMV - Custo das mercadorias vendidas", "A", False),
    ("5.1.01.002", "CSP - Custo dos serviços prestados", "A", False),
    # Custos reais da produção dos serviços. A cada venda o CSP padrão é apropriado a crédito da
    # redutora 5.1.02.900; o saldo do grupo mostra a ociosidade (custo real - custo apropriado).
    ("5.1.02", "Custos de produção dos serviços", "S", False),
    ("5.1.02.001", "Mão de obra direta (salários e encargos dos técnicos)", "A", False),
    ("5.1.02.002", "Depreciação e manutenção de ferramentas e equipamentos", "A", False),
    ("5.1.02.003", "Insumos aplicados nos serviços", "A", False),
    ("5.1.02.900", "(-) Custos apropriados aos serviços prestados", "A", True),

    ("6", "DESPESAS", "S", False),
    ("6.1", "Despesas operacionais", "S", False),
    ("6.1.01", "Despesas administrativas", "S", False),
    ("6.1.01.001", "Salários e ordenados", "A", False),
    ("6.1.01.002", "Encargos sociais (INSS e FGTS)", "A", False),
    ("6.1.01.003", "Pró-labore", "A", False),
    ("6.1.01.004", "Aluguel", "A", False),
    ("6.1.01.005", "Energia elétrica", "A", False),
    ("6.1.01.006", "Água e esgoto", "A", False),
    ("6.1.01.007", "Telefone e internet", "A", False),
    ("6.1.01.008", "Material de expediente", "A", False),
    ("6.1.01.009", "Limpeza e higienização", "A", False),
    ("6.1.01.010", "Honorários contábeis", "A", False),
    ("6.1.01.011", "Depreciação", "A", False),
    ("6.1.01.099", "Outras despesas administrativas", "A", False),
    ("6.1.02", "Despesas com vendas", "S", False),
    ("6.1.02.001", "Comissões sobre vendas", "A", False),
    ("6.1.02.002", "Propaganda e publicidade", "A", False),
    ("6.1.02.003", "Fretes sobre vendas", "A", False),
    ("6.1.02.004", "Perdas com clientes", "A", False),
    ("6.1.03", "Despesas tributárias", "S", False),
    ("6.1.03.001", "Impostos e taxas diversas", "A", False),
    ("6.2", "Despesas financeiras", "S", False),
    ("6.2.01", "Despesas financeiras", "S", False),
    ("6.2.01.001", "Juros e multas pagos", "A", False),
    ("6.2.01.002", "Tarifas bancárias", "A", False),
    ("6.2.01.003", "Descontos financeiros concedidos", "A", False),
    ("6.3", "Tributos sobre o lucro", "S", False),
    ("6.3.01", "IRPJ e CSLL", "S", False),
    ("6.3.01.001", "IRPJ e CSLL", "A", False),
]


# ---------------------------------------------------------------------------
# Conta sugerida para cada categoria financeira
# ---------------------------------------------------------------------------
# Usado na migração que liga as categorias existentes ao plano e quando uma categoria nova
# é salva sem conta. A regra olha primeiro o nome da categoria, depois o Grupo DRE e por fim o tipo.

# (palavras que precisam aparecer no nome, código da conta). A primeira que casar vale.
SUGESTAO_POR_NOME = [
    (("devoluc",), "4.2.01.001"),
    (("mao", "obra"), "5.1.02.001"),
    (("salari", "tecnic"), "5.1.02.001"),
    (("encargo", "tecnic"), "5.1.02.001"),
    (("ferrament",), "5.1.02.002"),
    (("insumo",), "5.1.02.003"),
    (("cmv",), "5.1.01.001"),
    (("custo", "mercador"), "5.1.01.001"),
    (("csp",), "5.1.01.002"),
    (("custo", "servic"), "5.1.01.002"),
    (("compra",), "1.1.03.001"),
    (("alugue", "patrimon"), "4.3.02.001"),
    (("aluguel", "terceir"), "6.1.01.004"),
    (("alugue", "terceir"), "6.1.01.004"),
    (("aluguel",), "6.1.01.004"),
    (("venda", "servic"), "4.1.01.002"),
    (("prestac", "servic"), "4.1.01.002"),
    (("servico",), "4.1.01.002"),
    (("venda",), "4.1.01.001"),
    (("icms",), "4.2.01.003"),
    (("pis",), "4.2.01.004"),
    (("cofins",), "4.2.01.004"),
    (("iss",), "4.2.01.005"),
    (("simples",), "4.2.01.006"),
    (("irpj",), "6.3.01.001"),
    (("csll",), "6.3.01.001"),
    (("cssl",), "6.3.01.001"),
    (("labore",), "6.1.01.003"),
    (("salari",), "6.1.01.001"),
    (("encargo",), "6.1.01.002"),
    (("inss",), "6.1.01.002"),
    (("fgts",), "6.1.01.002"),
    (("energia",), "6.1.01.005"),
    (("agua",), "6.1.01.006"),
    (("telefon",), "6.1.01.007"),
    (("internet",), "6.1.01.007"),
    (("expediente",), "6.1.01.008"),
    (("limpeza",), "6.1.01.009"),
    (("contab",), "6.1.01.010"),
    (("depreciac",), "6.1.01.011"),
    (("comiss",), "6.1.02.001"),
    (("propaganda",), "6.1.02.002"),
    (("publicidade",), "6.1.02.002"),
    (("frete",), "6.1.02.003"),
    (("tarifa",), "6.2.01.002"),
    (("rendimento",), "4.3.01.003"),
    (("juros", "receb"), "4.3.01.001"),
    (("multa", "receb"), "4.3.01.001"),
    (("juros", "pag"), "6.2.01.001"),
    (("multa", "pag"), "6.2.01.001"),
    (("desconto", "obtido"), "4.3.01.002"),
    (("desconto", "concedido"), "6.2.01.003"),
]

SUGESTAO_POR_GRUPO_DRE = {
    "RECEITA_BRUTA": "4.1.01.001",
    "CUSTOS": "5.1.01.001",
    "DESPESA_VENDAS": "6.1.02.001",
    "DESPESA_ADM": "6.1.01.099",
    "DESPESA_GERAIS": "6.1.01.099",
    "RECEITA_PATRIMONIAL": "4.3.02.001",
    "RECEITAS_FINANCEIRAS": "4.3.01.001",
    "DESPESAS_FINANCEIRAS": "6.2.01.001",
    "ICMS": "4.2.01.003",
    "ISS": "4.2.01.005",
    "PIS": "4.2.01.004",
    "COFINS": "4.2.01.004",
    "PIS_COFINS": "4.2.01.004",
    "IRPJ": "6.3.01.001",
    "CSLL": "6.3.01.001",
    "IRPJ_CSLL": "6.3.01.001",
}

SUGESTAO_POR_TIPO = {"R": "4.3.02.002", "D": "6.1.01.099"}


def _palavras(texto):
    # "Salários_Administrativos" -> ["salarios", "administrativos"]
    sem_acento = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()
    return re.findall(r"[a-z0-9]+", sem_acento.lower())


def codigo_sugerido(nome, tipo, grupo_dre):
    # Código da conta contábil mais provável para uma categoria financeira.
    # Cada termo da regra precisa ser o começo de alguma palavra do nome ("iss" não casa com "comissão").
    palavras = _palavras(nome)
    for termos, codigo in SUGESTAO_POR_NOME:
        if all(any(p.startswith(t) for p in palavras) for t in termos):
            return codigo
    if grupo_dre in SUGESTAO_POR_GRUPO_DRE:
        return SUGESTAO_POR_GRUPO_DRE[grupo_dre]
    return SUGESTAO_POR_TIPO.get(tipo, "6.1.01.099")


# Conta sugerida para um caixa do Financeiro, pelo nome: banco, aplicação ou caixa físico
PALAVRAS_BANCO = ("banco", "bank", "conta corrente", "c/c", "itau", "itaú", "bradesco", "santander", "caixa econ",
                  "sicoob", "sicredi", "nubank", "inter", "bb ", "brasil", "c6", "mercado pago", "pagbank", "pagseguro",
                  "stone", "cielo", "pix")


def codigo_para_caixa(nome):
    texto = f" {(nome or '').lower()} "
    if "aplica" in texto or "investimento" in texto:
        return "1.1.01.003"
    if any(p in texto for p in PALAVRAS_BANCO):
        return "1.1.01.002"
    return "1.1.01.001"
