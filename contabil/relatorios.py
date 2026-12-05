# contabil/relatorios.py
#
# Livro Diário, Razão e Balancete de Verificação, calculados a partir das partidas.
# Saldo de uma conta = débitos - créditos. Positivo é saldo devedor (D); negativo, credor (C).
from collections import defaultdict
from decimal import Decimal

from django.db.models import Q, Sum

from contabil.models import ConfiguracaoContabil, ContaContabil, LancamentoContabil, PartidaContabil

ZERO = Decimal("0")


def saldo_dc(valor):
    # (valor absoluto, "D" ou "C"); zero fica sem letra
    if not valor:
        return ZERO, ""
    return abs(valor), ("D" if valor > 0 else "C")


# ---------------------------------------------------------------------------
# Livro Diário
# ---------------------------------------------------------------------------
def diario(inicio, fim, origem=""):
    qs = (LancamentoContabil.objects.filter(data__gte=inicio, data__lte=fim)
          .select_related("usuario", "estorno_de", "estorno")
          .prefetch_related("partidas__conta")
          .order_by("data", "numero"))
    if origem:
        qs = qs.filter(origem=origem)
    lancamentos = list(qs)
    total = sum((p.valor for l in lancamentos for p in l.partidas.all() if p.tipo == "D"), ZERO)
    return {"lancamentos": lancamentos, "total": total}


# ---------------------------------------------------------------------------
# Razão
# ---------------------------------------------------------------------------
def _filtro_conta(conta):
    # Conta sintética: soma as analíticas abaixo dela
    if conta.tipo == "S":
        return Q(conta__codigo__startswith=conta.codigo + ".")
    return Q(conta=conta)


def razao(conta, inicio, fim):
    base = PartidaContabil.objects.filter(_filtro_conta(conta))
    anterior = base.filter(lancamento__data__lt=inicio).aggregate(
        d=Sum("valor", filter=Q(tipo="D")), c=Sum("valor", filter=Q(tipo="C")))
    saldo = (anterior["d"] or ZERO) - (anterior["c"] or ZERO)
    saldo_anterior = saldo

    partidas = list(base.filter(lancamento__data__gte=inicio, lancamento__data__lte=fim)
                    .select_related("lancamento", "conta")
                    .prefetch_related("lancamento__partidas__conta")
                    .order_by("lancamento__data", "lancamento__numero", "id"))
    linhas = []
    debitos = creditos = ZERO
    for p in partidas:
        if p.tipo == "D":
            saldo += p.valor
            debitos += p.valor
        else:
            saldo -= p.valor
            creditos += p.valor
        # Contrapartida: as contas do outro lado do lançamento
        outro_lado = [o.conta for o in p.lancamento.partidas.all() if o.tipo != p.tipo]
        if len(outro_lado) == 1:
            contrapartida = str(outro_lado[0])
        else:
            contrapartida = "Diversas" if outro_lado else ""
        valor_saldo, dc = saldo_dc(saldo)
        linhas.append({"partida": p, "lancamento": p.lancamento, "contrapartida": contrapartida,
                       "debito": p.valor if p.tipo == "D" else None,
                       "credito": p.valor if p.tipo == "C" else None,
                       "saldo": valor_saldo, "saldo_dc": dc})
    ant_valor, ant_dc = saldo_dc(saldo_anterior)
    fin_valor, fin_dc = saldo_dc(saldo)
    return {"linhas": linhas, "saldo_anterior": ant_valor, "saldo_anterior_dc": ant_dc,
            "debitos": debitos, "creditos": creditos, "saldo_final": fin_valor, "saldo_final_dc": fin_dc}


# ---------------------------------------------------------------------------
# Balancete de Verificação
# ---------------------------------------------------------------------------
def balancete(inicio, fim, mostrar_zeradas=False):
    # Uma linha por conta: saldo anterior, débitos e créditos do período, saldo atual.
    # As sintéticas somam as analíticas abaixo delas.
    por_conta = defaultdict(lambda: {"anterior": ZERO, "debitos": ZERO, "creditos": ZERO})
    antes = (PartidaContabil.objects.filter(lancamento__data__lt=inicio)
             .values("conta_id").annotate(d=Sum("valor", filter=Q(tipo="D")), c=Sum("valor", filter=Q(tipo="C"))))
    for r in antes:
        por_conta[r["conta_id"]]["anterior"] = (r["d"] or ZERO) - (r["c"] or ZERO)
    periodo = (PartidaContabil.objects.filter(lancamento__data__gte=inicio, lancamento__data__lte=fim)
               .values("conta_id").annotate(d=Sum("valor", filter=Q(tipo="D")), c=Sum("valor", filter=Q(tipo="C"))))
    for r in periodo:
        por_conta[r["conta_id"]]["debitos"] = r["d"] or ZERO
        por_conta[r["conta_id"]]["creditos"] = r["c"] or ZERO

    contas = sorted(ContaContabil.objects.all(), key=ContaContabil.ordem_codigo)
    soma = {c.codigo: {"anterior": ZERO, "debitos": ZERO, "creditos": ZERO} for c in contas}
    for c in contas:
        valores = por_conta.get(c.pk)
        if not valores:
            continue
        # Soma na própria conta e em todas as contas acima dela
        partes = c.codigo.split(".")
        for i in range(1, len(partes) + 1):
            codigo = ".".join(partes[:i])
            if codigo in soma:
                for k in ("anterior", "debitos", "creditos"):
                    soma[codigo][k] += valores[k]

    linhas = []
    for c in contas:
        v = soma[c.codigo]
        atual = v["anterior"] + v["debitos"] - v["creditos"]
        tem_valor = v["anterior"] or v["debitos"] or v["creditos"]
        if not tem_valor and not mostrar_zeradas:
            continue
        ant, ant_dc = saldo_dc(v["anterior"])
        at, at_dc = saldo_dc(atual)
        linhas.append({"conta": c, "anterior": ant, "anterior_dc": ant_dc,
                       "debitos": v["debitos"], "creditos": v["creditos"],
                       "atual": at, "atual_dc": at_dc})

    # Totais pelas contas de 1º nível: débitos = créditos, e a soma dos saldos fecha em zero
    raizes = [c for c in contas if c.conta_mae_id is None]
    total_debitos = sum((soma[c.codigo]["debitos"] for c in raizes), ZERO)
    total_creditos = sum((soma[c.codigo]["creditos"] for c in raizes), ZERO)
    devedores = credores = ZERO
    for c in contas:
        if c.tipo != "A":
            continue
        v = soma[c.codigo]
        atual = v["anterior"] + v["debitos"] - v["creditos"]
        if atual > 0:
            devedores += atual
        else:
            credores -= atual
    return {"linhas": linhas, "total_debitos": total_debitos, "total_creditos": total_creditos,
            "saldos_devedores": devedores, "saldos_credores": credores,
            "fechado": total_debitos == total_creditos and devedores == credores}


# ---------------------------------------------------------------------------
# Etapa 5: saldos por conta, Balanço Patrimonial e DRE contábil
# ---------------------------------------------------------------------------
def _saldos(inicio=None, fim=None):
    # {conta_id: débitos - créditos} das partidas no intervalo (datas inclusivas; None = sem limite)
    qs = PartidaContabil.objects.all()
    if inicio:
        qs = qs.filter(lancamento__data__gte=inicio)
    if fim:
        qs = qs.filter(lancamento__data__lte=fim)
    return {r["conta_id"]: (r["d"] or ZERO) - (r["c"] or ZERO)
            for r in qs.values("conta_id").annotate(d=Sum("valor", filter=Q(tipo="D")),
                                                    c=Sum("valor", filter=Q(tipo="C")))}


def _arvore(contas, saldos, raiz, sinal):
    # Linhas da raiz para baixo com o saldo de cada conta (sintéticas somam as de baixo), só as com saldo.
    # sinal: 1 mostra D - C (ativo), -1 mostra C - D (passivo, PL, receitas)
    por_codigo = {}
    for c in contas:
        if c.codigo != raiz and not c.codigo.startswith(raiz + "."):
            continue
        por_codigo[c.codigo] = ZERO
    for c in contas:
        if c.codigo in por_codigo and c.tipo == "A":
            valor = saldos.get(c.pk, ZERO)
            partes = c.codigo.split(".")
            for i in range(1, len(partes) + 1):
                codigo = ".".join(partes[:i])
                if codigo in por_codigo:
                    por_codigo[codigo] += valor
    linhas = []
    for c in contas:
        if c.codigo in por_codigo and por_codigo[c.codigo]:
            linhas.append({"conta": c, "valor": sinal * por_codigo[c.codigo]})
    return linhas, sinal * por_codigo.get(raiz, ZERO)


def balanco(data):
    # Balanço Patrimonial na data: Ativo = Passivo + PL. Enquanto o resultado não é encerrado por
    # lançamento, as contas de receita, custo e despesa entram no PL como "Resultado do período".
    contas = sorted(ContaContabil.objects.all(), key=ContaContabil.ordem_codigo)
    saldos = _saldos(fim=data)
    raizes = {c.natureza: c.codigo for c in contas if c.conta_mae_id is None}
    ativo, total_ativo = _arvore(contas, saldos, raizes.get("ATIVO", "1"), 1)
    passivo, total_passivo = _arvore(contas, saldos, raizes.get("PASSIVO", "2"), -1)
    pl, total_pl = _arvore(contas, saldos, raizes.get("PL", "3"), -1)
    resultado = -sum((saldos.get(c.pk, ZERO) for c in contas
                      if c.tipo == "A" and c.natureza in ("RECEITA", "CUSTO", "DESPESA")), ZERO)
    total_passivo_pl = total_passivo + total_pl + resultado
    return {
        "data": data, "ativo": ativo, "passivo": passivo, "pl": pl,
        "total_ativo": total_ativo, "total_passivo": total_passivo, "total_pl": total_pl,
        "resultado": resultado, "total_passivo_pl": total_passivo_pl, "total_pl_resultado": total_pl + resultado,
        "inicio_contabil": ConfiguracaoContabil.atual().data_inicio,
        "fechado": total_ativo == total_passivo_pl,
    }


# Grupos da DRE pelo código das contas do plano padrão. Conta criada fora deles cai em "Outras"
# pela natureza (receita ou despesa/custo).
GRUPOS_DRE = (
    ("receita_bruta", "Receita operacional bruta", ("4.1",)),
    ("deducoes", "(-) Deduções da receita", ("4.2",)),
    ("custos", "(-) Custos das vendas e serviços", ("5",)),
    ("despesas_operacionais", "(-) Despesas operacionais", ("6.1",)),
    ("receitas_financeiras", "Receitas financeiras", ("4.3.01",)),
    ("despesas_financeiras", "(-) Despesas financeiras", ("6.2",)),
    ("outras_receitas", "Outras receitas", ("4.3",)),
    ("tributos_lucro", "(-) IRPJ e CSLL", ("6.3",)),
)


def _grupo_dre(conta):
    for chave, _, prefixos in GRUPOS_DRE:
        if any(conta.codigo == p or conta.codigo.startswith(p + ".") for p in prefixos):
            return chave
    return "outras_receitas" if conta.natureza == "RECEITA" else "despesas_operacionais"


def dre(inicio, fim):
    # Resultado do período: cada conta entra com créditos - débitos (receita soma, custo e despesa subtraem)
    saldos = _saldos(inicio, fim)
    contas = sorted(ContaContabil.objects.filter(tipo="A", natureza__in=("RECEITA", "CUSTO", "DESPESA")),
                    key=ContaContabil.ordem_codigo)
    grupos = {chave: {"chave": chave, "titulo": titulo, "contas": [], "total": ZERO}
              for chave, titulo, _ in GRUPOS_DRE}
    for c in contas:
        valor = -saldos.get(c.pk, ZERO)
        if not valor:
            continue
        g = grupos[_grupo_dre(c)]
        g["contas"].append({"conta": c, "valor": valor})
        g["total"] += valor
    t = {k: g["total"] for k, g in grupos.items()}
    receita_liquida = t["receita_bruta"] + t["deducoes"]
    lucro_bruto = receita_liquida + t["custos"]
    operacional = lucro_bruto + t["despesas_operacionais"]
    antes_ir = operacional + t["receitas_financeiras"] + t["despesas_financeiras"] + t["outras_receitas"]
    liquido = antes_ir + t["tributos_lucro"]
    g = grupos
    estrutura = [
        {"grupo": g["receita_bruta"]}, {"grupo": g["deducoes"]},
        {"subtotal": "Receita líquida", "valor": receita_liquida},
        {"grupo": g["custos"]},
        {"subtotal": "Lucro bruto", "valor": lucro_bruto},
        {"grupo": g["despesas_operacionais"]},
        {"subtotal": "Resultado operacional", "valor": operacional},
        {"grupo": g["receitas_financeiras"]}, {"grupo": g["despesas_financeiras"]}, {"grupo": g["outras_receitas"]},
        {"subtotal": "Resultado antes do IRPJ e da CSLL", "valor": antes_ir},
        {"grupo": g["tributos_lucro"]},
        {"subtotal": "Resultado líquido do período", "valor": liquido, "final": True},
    ]
    base = receita_liquida or None
    for linha in estrutura:
        valor = linha["grupo"]["total"] if "grupo" in linha else linha["valor"]
        linha["percentual"] = (valor / base * 100) if base else None
    return {"inicio": inicio, "fim": fim, "estrutura": estrutura, "receita_liquida": receita_liquida,
            "resultado": liquido}
