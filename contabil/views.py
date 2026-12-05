# contabil/views.py
#
# Etapa 1: plano de contas (criar, editar, ativar/inativar, excluir),
# vínculo das categorias financeiras com as contas e configuração (data de início).
# Etapa 2: lançamento manual, estorno, Livro Diário, Razão e Balancete.
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, ProtectedError, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST

from contabil import relatorios
from contabil.forms import (ConfiguracaoContabilForm, ContaContabilForm, LancamentoForm, PartidaFormSet,
                            contas_para_lancamento)
from contabil import automatico, periodos
from contabil.models import (ConfiguracaoContabil, ContaContabil, LancamentoContabil, PendenciaContabil,
                             RegraContabil)
from contabil.plano_padrao import codigo_sugerido
from contabil.services import Partida, estornar_lancamento, registrar_lancamento
from financeiro.models import Caixa, FinanceiroCategoria


#====================================
# PLANO DE CONTAS
#====================================

def plano_contas(request):
    situacao = request.GET.get("situacao", "ativas")
    natureza = request.GET.get("natureza", "")
    q = request.GET.get("q", "").strip()

    contas = ContaContabil.objects.annotate(
        qtd_categorias=Count("categorias_financeiras", distinct=True),
        qtd_filhas=Count("filhas", distinct=True),
    )
    if situacao == "ativas":
        contas = contas.filter(ativa=True)
    elif situacao == "inativas":
        contas = contas.filter(ativa=False)
    if natureza:
        contas = contas.filter(natureza=natureza)
    if q:
        contas = contas.filter(Q(nome__icontains=q) | Q(codigo__startswith=q))
    contas = sorted(contas, key=ContaContabil.ordem_codigo)

    return render(request, "contabil/plano_contas.html", {
        "contas": contas,
        "situacao": situacao,
        "natureza": natureza,
        "q": q,
        "naturezas": ContaContabil.NATUREZA_CHOICES,
        "config": ConfiguracaoContabil.atual(),
        "categorias_sem_conta": FinanceiroCategoria.objects.filter(conta_contabil__isnull=True).count(),
        "total_analiticas": ContaContabil.objects.filter(tipo="A", ativa=True).count(),
    })


def _salvar_conta(request, conta=None):
    inicial = {}
    if conta is None:
        mae = ContaContabil.objects.filter(pk=request.GET.get("mae"), tipo="S").first() if request.GET.get("mae") else None
        inicial = {"conta_mae": mae, "codigo": ContaContabil.proximo_codigo(mae), "tipo": "A"}
        if mae:
            inicial["natureza"] = mae.natureza

    form = ContaContabilForm(request.POST or None, instance=conta, initial=inicial)
    if request.method == "POST" and form.is_valid():
        salva = form.save()
        messages.success(request, f"Conta {salva} salva.")
        return redirect(f"{_url_plano()}#conta-{salva.pk}")

    # Para a sugestão de código ao trocar a conta mãe na tela
    sugestoes = {}
    if conta is None:
        sugestoes = {str(m.pk): ContaContabil.proximo_codigo(m)
                     for m in form.fields["conta_mae"].queryset}
        sugestoes[""] = ContaContabil.proximo_codigo(None)
    return render(request, "contabil/conta_form.html", {
        "form": form, "objeto": conta, "sugestoes": sugestoes,
    })


def _url_plano():
    return reverse("contabil:plano_contas")


def conta_criar(request):
    return _salvar_conta(request)


def conta_editar(request, pk):
    return _salvar_conta(request, get_object_or_404(ContaContabil, pk=pk))


@require_POST
def conta_inativar(request, pk):
    conta = get_object_or_404(ContaContabil, pk=pk)
    if conta.ativa:
        # Inativar uma conta também inativa todas as contas abaixo dela
        with transaction.atomic():
            abaixo = conta.descendentes().filter(ativa=True).update(ativa=False)
            conta.ativa = False
            conta.save(update_fields=["ativa", "atualizada_em"])
        texto = f"Conta {conta} inativada."
        if abaixo:
            texto += f" {abaixo} conta(s) abaixo dela também foram inativadas."
        messages.success(request, texto)
        ligadas = FinanceiroCategoria.objects.filter(
            Q(conta_contabil=conta) | Q(conta_contabil__codigo__startswith=conta.codigo + "."))
        if ligadas.exists():
            nomes = ", ".join(c.nome for c in ligadas[:5])
            messages.warning(request, f"Categorias ainda ligadas a conta inativa: {nomes}. "
                                      "Ligue-as a outra conta em Contabilidade > Categorias.")
        regras = RegraContabil.objects.filter(
            Q(conta=conta) | Q(conta__codigo__startswith=conta.codigo + "."))
        if regras.exists():
            nomes = ", ".join(r.get_papel_display() for r in regras[:5])
            messages.warning(request, f"Regras de contabilização usando conta inativa: {nomes}. Compras e vendas "
                                      "ficarão pendentes até trocar a conta em Contabilidade > Regras de contabilização.")
    else:
        if conta.conta_mae_id and not conta.conta_mae.ativa:
            messages.error(request, f"A conta mãe {conta.conta_mae} está inativa. Reative a conta mãe primeiro.")
        else:
            conta.ativa = True
            conta.save(update_fields=["ativa", "atualizada_em"])
            messages.success(request, f"Conta {conta} reativada.")
    return redirect(f"{_url_plano()}?situacao=todas#conta-{conta.pk}")


def motivos_para_manter(conta):
    # O que impede a exclusão (o banco também recusa, porque os vínculos são protegidos)
    motivos = []
    if conta.partidas.exists():
        motivos.append("já tem lançamentos")
    filhas = conta.filhas.count()
    if filhas:
        motivos.append(f"tem {filhas} conta(s) abaixo dela")
    categorias = conta.categorias_financeiras.count()
    if categorias:
        motivos.append(f"está ligada a {categorias} categoria(s) financeira(s)")
    regras = conta.regras.count()
    if regras:
        motivos.append(f"é usada em {regras} regra(s) de contabilização automática")
    caixas = conta.caixas_financeiros.count()
    if caixas:
        motivos.append(f"está ligada a {caixas} caixa(s) ou banco(s) do Financeiro")
    return motivos


def conta_excluir(request, pk):
    conta = get_object_or_404(ContaContabil, pk=pk)
    motivos = motivos_para_manter(conta)
    if request.method == "POST" and not motivos:
        try:
            conta.delete()
        except ProtectedError:
            motivos = ["já tem movimento"]
        else:
            messages.success(request, f"Conta {conta} excluída.")
            return redirect("contabil:plano_contas")
    return render(request, "contabil/conta_excluir.html", {"conta": conta, "motivos": motivos})


#====================================
# CATEGORIAS FINANCEIRAS -> CONTAS
#====================================

def vinculo_categorias(request):
    categorias = list(FinanceiroCategoria.objects.select_related("conta_contabil").order_by("tipo", "nome"))
    analiticas = list(ContaContabil.objects.filter(tipo="A", ativa=True))
    analiticas.sort(key=ContaContabil.ordem_codigo)
    por_id = {c.pk: c for c in analiticas}
    por_codigo = {c.codigo: c for c in analiticas}

    if request.method == "POST":
        alteradas = 0
        for cat in categorias:
            valor = request.POST.get(f"conta_{cat.pk}", "")
            nova = por_id.get(int(valor)) if valor.isdigit() else None
            if valor and nova is None and str(cat.conta_contabil_id) == valor:
                continue  # conta inativa que já estava ligada: fica como está
            if (nova.pk if nova else None) != cat.conta_contabil_id:
                cat.conta_contabil = nova
                cat.save(update_fields=["conta_contabil"])
                alteradas += 1
        messages.success(request, f"{alteradas} categoria(s) atualizada(s).")
        return redirect("contabil:vinculo_categorias")

    linhas = []
    for cat in categorias:
        sugerida = por_codigo.get(codigo_sugerido(cat.nome, cat.tipo, cat.grupo_dre))
        linhas.append({"categoria": cat, "sugerida": sugerida})
    return render(request, "contabil/vinculo_categorias.html", {
        "linhas": linhas,
        "analiticas": analiticas,
        "sem_conta": sum(1 for c in categorias if c.conta_contabil_id is None),
    })


#====================================
# CONFIGURAÇÃO
#====================================

def configuracao(request):
    config = ConfiguracaoContabil.atual()
    form = ConfiguracaoContabilForm(request.POST or None, instance=config)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Configuração contábil salva.")
        return redirect("contabil:plano_contas")
    return render(request, "contabil/configuracao.html", {"form": form, "config": config})


#====================================
# CONTABILIZAÇÃO AUTOMÁTICA (ETAPA 3)
#====================================

def regras(request):
    # Qual conta cada papel usa nos lançamentos automáticos de compra e venda
    existentes = {r.papel: r for r in RegraContabil.objects.select_related("conta")}
    analiticas = list(ContaContabil.objects.filter(tipo="A", ativa=True))
    analiticas.sort(key=ContaContabil.ordem_codigo)
    por_id = {c.pk: c for c in analiticas}
    por_codigo = {c.codigo: c for c in ContaContabil.objects.filter(tipo="A")}
    caixas = list(Caixa.objects.select_related("conta_contabil").order_by("nome"))

    if request.method == "POST":
        alteradas = 0
        erros = []
        for papel, nome in RegraContabil.PAPEL_CHOICES:
            valor = request.POST.get(f"conta_{papel}", "")
            regra = existentes.get(papel)
            if regra and str(regra.conta_id) == valor:
                continue  # sem mudança (inclusive conta inativa que já estava escolhida)
            nova = por_id.get(int(valor)) if valor.isdigit() else None
            if nova is None:
                if regra or valor:
                    erros.append(f"Escolha uma conta para \"{nome}\".")
                continue
            if regra:
                regra.conta = nova
                regra.save(update_fields=["conta"])
            else:
                RegraContabil.objects.create(papel=papel, conta=nova)
            alteradas += 1
        # Conta de cada caixa e banco do Financeiro
        for caixa in caixas:
            valor = request.POST.get(f"caixa_{caixa.pk}")
            if valor is None or valor == str(caixa.conta_contabil_id or ""):
                continue
            nova = por_id.get(int(valor)) if valor.isdigit() else None
            if valor and nova is None:
                continue
            caixa.conta_contabil = nova
            caixa.save(update_fields=["conta_contabil"])
            alteradas += 1
        for erro in erros:
            messages.error(request, erro)
        messages.success(request, f"{alteradas} conta(s) alterada(s). Vale para os próximos lançamentos; "
                                  "os já gravados não mudam.")
        return redirect("contabil:regras")

    nomes = dict(RegraContabil.PAPEL_CHOICES)
    grupos = []
    for titulo, papeis in RegraContabil.GRUPOS:
        linhas = []
        for papel in papeis:
            linhas.append({
                "papel": papel, "nome": nomes[papel], "regra": existentes.get(papel),
                "padrao": por_codigo.get(RegraContabil.CONTA_PADRAO[papel]),
            })
        grupos.append({"titulo": titulo, "linhas": linhas})
    return render(request, "contabil/regras.html", {
        "grupos": grupos, "analiticas": analiticas, "caixas": caixas, "config": ConfiguracaoContabil.atual(),
        "sem_conta": sum(1 for papel, _ in RegraContabil.PAPEL_CHOICES if papel not in existentes),
    })


def pendencias(request):
    itens = []
    for p in PendenciaContabil.objects.select_related("content_type").order_by("criada_em"):
        itens.append({
            "pendencia": p,
            "nome": automatico.documento_nome(p.content_type, p.object_id),
            "url": automatico.documento_url(p.content_type, p.object_id),
        })
    return render(request, "contabil/pendencias.html", {"itens": itens})


@require_POST
def pendencia_reprocessar(request):
    # Tenta contabilizar de novo uma pendência (campo "pendencia") ou todas
    qs = PendenciaContabil.objects.all()
    if request.POST.get("pendencia"):
        qs = qs.filter(pk=request.POST["pendencia"])
    resolvidas = falharam = 0
    for p in list(qs):
        if automatico.reprocessar(p, usuario=request.user) == automatico.PENDENTE:
            falharam += 1
        else:
            resolvidas += 1
    if resolvidas:
        messages.success(request, f"{resolvidas} pendência(s) resolvida(s).")
    if falharam:
        messages.error(request, f"{falharam} pendência(s) continuam sem contabilizar. Veja o motivo na lista.")
    return redirect("contabil:pendencias")


#====================================
# LANÇAMENTOS
#====================================

def lancamento_criar(request):
    contas = contas_para_lancamento()
    config = ConfiguracaoContabil.atual()
    hoje = timezone.localdate()
    form = LancamentoForm(request.POST or None, initial={"data": max(hoje, config.data_inicio)})
    formset = PartidaFormSet(request.POST or None, prefix="partidas", form_kwargs={"contas": contas})

    erros = []
    if request.method == "POST" and form.is_valid() and formset.is_valid():
        partidas = []
        for f in formset:
            d = f.cleaned_data
            if not d or not d.get("conta"):
                continue
            tipo = "D" if d.get("debito") else "C"
            partidas.append(Partida(d["conta"], tipo, d.get("debito") or d.get("credito"), d.get("historico", "")))
        try:
            lanc = registrar_lancamento(form.cleaned_data["data"], form.cleaned_data["historico"], partidas,
                                        origem=form.cleaned_data["origem"], usuario=request.user)
        except ValidationError as e:
            erros = e.messages
        else:
            messages.success(request, f"Lançamento {lanc.numero} gravado.")
            return redirect("contabil:lancamento_detalhe", pk=lanc.pk)

    return render(request, "contabil/lancamento_form.html", {
        "form": form, "formset": formset, "erros": erros, "config": config,
    })


def lancamento_detalhe(request, pk):
    lanc = get_object_or_404(LancamentoContabil.objects.select_related("usuario", "estorno_de"), pk=pk)
    partidas = list(lanc.partidas.select_related("conta"))
    return render(request, "contabil/lancamento_detalhe.html", {
        "lanc": lanc,
        "documento_nome": automatico.documento_nome(lanc.content_type, lanc.object_id),
        "documento_url": automatico.documento_url(lanc.content_type, lanc.object_id),
        "partidas": partidas,
        "total_debitos": sum(p.valor for p in partidas if p.tipo == "D"),
        "total_creditos": sum(p.valor for p in partidas if p.tipo == "C"),
        "estorno": getattr(lanc, "estorno", None),
    })


def lancamento_estornar(request, pk):
    lanc = get_object_or_404(LancamentoContabil, pk=pk)
    hoje = timezone.localdate()
    data_estorno = max(hoje, lanc.data)
    erros = []
    if request.method == "POST":
        data_estorno = parse_date(request.POST.get("data", "")) or data_estorno
        try:
            novo = estornar_lancamento(lanc, data=data_estorno, usuario=request.user,
                                       motivo=request.POST.get("motivo", ""))
        except ValidationError as e:
            erros = e.messages
        else:
            messages.success(request, f"Lançamento {lanc.numero} estornado pelo lançamento {novo.numero}.")
            return redirect("contabil:lancamento_detalhe", pk=novo.pk)
    return render(request, "contabil/lancamento_estornar.html", {
        "lanc": lanc, "data_estorno": data_estorno, "erros": erros,
    })


#====================================
# RELATÓRIOS
#====================================

def _periodo(request):
    # Período do filtro. Padrão: do dia 1º do mês até hoje (nunca antes do início da contabilidade)
    hoje = timezone.localdate()
    inicio_contab = ConfiguracaoContabil.atual().data_inicio
    inicio = parse_date(request.GET.get("inicio", "") or "") or max(hoje.replace(day=1), inicio_contab)
    fim = parse_date(request.GET.get("fim", "") or "") or hoje
    if fim < inicio:
        messages.warning(request, "A data final era anterior à inicial; as datas foram trocadas.")
        inicio, fim = fim, inicio
    return inicio, fim


def diario(request):
    inicio, fim = _periodo(request)
    origem = request.GET.get("origem", "")
    dados = relatorios.diario(inicio, fim, origem)
    return render(request, "contabil/diario.html", {
        **dados, "inicio": inicio, "fim": fim, "origem": origem,
        "origens": LancamentoContabil.ORIGEM_CHOICES,
    })


def razao(request):
    inicio, fim = _periodo(request)
    contas = sorted(ContaContabil.objects.all(), key=ContaContabil.ordem_codigo)
    conta = ContaContabil.objects.filter(pk=request.GET.get("conta") or None).first()
    dados = relatorios.razao(conta, inicio, fim) if conta else None
    return render(request, "contabil/razao.html", {
        "contas": contas, "conta": conta, "dados": dados, "inicio": inicio, "fim": fim,
    })


def balancete(request):
    inicio, fim = _periodo(request)
    zeradas = request.GET.get("zeradas") == "1"
    dados = relatorios.balancete(inicio, fim, mostrar_zeradas=zeradas)
    return render(request, "contabil/balancete.html", {
        **dados, "inicio": inicio, "fim": fim, "zeradas": zeradas,
    })


#====================================
# ETAPA 5: FECHAMENTO MENSAL, BALANÇO E DRE
#====================================

def fechamento(request):
    linhas = periodos.meses()
    return render(request, "contabil/fechamento.html", {
        "linhas": list(reversed(linhas)), "fechado_ate": periodos.fechado_ate(),
        "pendencias": PendenciaContabil.objects.count(),
    })


def periodo_fechar(request, ano, mes):
    linha = next((l for l in periodos.meses() if (l["ano"], l["mes"]) == (ano, mes)), None)
    if linha is None:
        messages.error(request, "Mês fora do período da contabilidade.")
        return redirect("contabil:fechamento")
    if request.method == "POST":
        try:
            periodos.fechar(ano, mes, usuario=request.user)
        except ValidationError as e:
            for m in e.messages:
                messages.error(request, m)
        else:
            messages.success(request, f"{linha['nome']} fechado. Lançamentos com data até "
                                      f"{linha['fim']:%d/%m/%Y} não entram mais.")
        return redirect("contabil:fechamento")
    # Conferência antes de fechar: balancete do mês e pendências
    dados = relatorios.balancete(linha["inicio"], linha["fim"])
    return render(request, "contabil/periodo_fechar.html", {
        **dados, "linha": linha, "inicio": linha["inicio"], "fim": linha["fim"],
        "pendencias": PendenciaContabil.objects.count(),
        "resultado": relatorios.dre(linha["inicio"], linha["fim"])["resultado"],
    })


@require_POST
def periodo_reabrir(request, ano, mes):
    try:
        reg = periodos.reabrir(ano, mes, usuario=request.user, motivo=request.POST.get("motivo", ""))
    except ValidationError as e:
        for m in e.messages:
            messages.error(request, m)
    else:
        messages.success(request, f"Mês {reg} reaberto.")
    return redirect("contabil:fechamento")


def balanco(request):
    data = parse_date(request.GET.get("data", "") or "") or timezone.localdate()
    return render(request, "contabil/balanco.html", relatorios.balanco(data))


def dre(request):
    inicio, fim = _periodo(request)
    return render(request, "contabil/dre.html", relatorios.dre(inicio, fim))
