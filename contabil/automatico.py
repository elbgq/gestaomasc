# contabil/automatico.py
#
# Lançamentos automáticos. Etapa 3: compra, venda e CMV. Etapa 4: contas a pagar e a receber criadas no
# Financeiro (lançamentos e contas manuais), movimentos de caixa (quitações com juros, multa e desconto,
# estornos, entrada de venda, reembolsos, sangria, reforço e ajustes) e devoluções de venda e de compra.
#
# Cada documento tem no máximo um lançamento ativo da sua origem. Ao finalizar de novo,
# cancelar ou estornar o documento, sincronizar() compara o que o documento pede hoje com o lançamento
# ativo: se for igual, nada muda; se mudou, o lançamento antigo é estornado (na data dele) e um novo é
# gravado. Rodar de novo nunca duplica.
#
# A contabilização nunca bloqueia a operação comercial: se algo impedir o lançamento (regra sem conta,
# conta inativa...), o documento vai para Contabilidade > Pendências e pode ser reprocessado depois.
import logging
import re
from collections import OrderedDict
from decimal import Decimal

from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.urls import NoReverseMatch, reverse
from django.utils import timezone

from contabil import periodos
from contabil.models import ConfiguracaoContabil, LancamentoContabil, PendenciaContabil, RegraContabil
from contabil.services import CENTAVO, Partida, estornar_lancamento, registrar_lancamento

logger = logging.getLogger(__name__)

# Resultado de sincronizar()
CRIADO = "criado"
REFEITO = "refeito"
ESTORNADO = "estornado"
SEM_MUDANCA = "sem mudança"
NADA = "nada a contabilizar"
DESLIGADO = "contabilização automática desligada"
PENDENTE = "pendente"


ZERO = Decimal("0")


def _q(valor):
    return Decimal(valor or 0).quantize(CENTAVO)


def conta_do_papel(papel):
    regra = RegraContabil.objects.select_related("conta").filter(papel=papel).first()
    if regra is None:
        nome = dict(RegraContabil.PAPEL_CHOICES).get(papel, papel)
        raise ValidationError(f'Falta a conta da regra "{nome}". Configure em Contabilidade > Regras de contabilização.')
    return regra.conta


class Montagem:
    # Junta as linhas do lançamento: valores zerados são ignorados e a mesma conta no mesmo lado vira uma linha só
    def __init__(self):
        self.linhas = OrderedDict()

    def add(self, papel, tipo, valor, complemento=""):
        if _q(valor) == 0:
            return
        self.add_conta(conta_do_papel(papel), tipo, valor, complemento)

    def add_conta(self, conta, tipo, valor, complemento=""):
        valor = _q(valor)
        if valor == 0:
            return
        chave = (conta.pk, tipo)
        if chave in self.linhas:
            atual = self.linhas[chave]
            atual.valor += valor
            if complemento and complemento not in atual.historico:
                atual.historico = f"{atual.historico} + {complemento}" if atual.historico else complemento
        else:
            self.linhas[chave] = Partida(conta, tipo, valor, complemento)

    @property
    def partidas(self):
        return [p for p in self.linhas.values() if p.valor != 0]


#====================================
# COMPRA
#====================================

PAPEIS_CREDITO = ("ICMS_RECUPERAR", "PIS_COFINS_RECUPERAR", "IPI_RECUPERAR")


def _creditos_item(item, proporcao=Decimal("1")):
    # Tributos do item da compra que a empresa recupera (settings.COMPRA_CREDITOS), por papel
    ativos = getattr(settings, "COMPRA_CREDITOS", set())
    creditos = {papel: ZERO for papel in PAPEIS_CREDITO}
    if "ICMS" in ativos:
        creditos["ICMS_RECUPERAR"] += item.valor_icms * proporcao
    if "PIS" in ativos:
        creditos["PIS_COFINS_RECUPERAR"] += item.valor_pis * proporcao
    if "COFINS" in ativos:
        creditos["PIS_COFINS_RECUPERAR"] += item.valor_cofins * proporcao
    if "IPI" in ativos:
        creditos["IPI_RECUPERAR"] += item.valor_ipi * proporcao
    return creditos


def montar_compra(compra):
    # D Estoque (custo) + D tributos a recuperar / C Fornecedores (total da nota)
    if not compra.confirmada:
        return None
    creditos = {papel: ZERO for papel in PAPEIS_CREDITO}
    for item in compra.itens.all():
        for papel, valor in _creditos_item(item).items():
            creditos[papel] += valor
    creditos = {papel: _q(v) for papel, v in creditos.items()}
    total = _q(compra.valor_total)
    estoque = total - sum(creditos.values())

    m = Montagem()
    m.add("ESTOQUE", "D", estoque, "Mercadorias")
    m.add("ICMS_RECUPERAR", "D", creditos["ICMS_RECUPERAR"], "Crédito de ICMS")
    m.add("PIS_COFINS_RECUPERAR", "D", creditos["PIS_COFINS_RECUPERAR"], "Crédito de PIS e COFINS")
    m.add("IPI_RECUPERAR", "D", creditos["IPI_RECUPERAR"], "Crédito de IPI")
    m.add("FORNECEDORES", "C", total, compra.fornecedor.nome[:120])
    if not m.partidas:
        return None
    nota = compra.numero_formatado
    historico = f"Compra #{compra.pk}" + (f" NF {nota}" if nota != "—" else "") + f" de {compra.fornecedor.nome}"
    return compra.data, historico[:250], m.partidas


#====================================
# VENDA (RECEITA + CMV + CSP)
#====================================

def montar_venda(venda):
    # D Clientes / C Receita (mercadorias e serviços) / D Desconto / C Acréscimo  +  D CMV / C Estoque
    #   +  D CSP / C Custos apropriados aos serviços
    from comercial.models import CMVItem, CSPItem

    if venda.status != "finalizada":
        return None
    mercadorias = servicos = Decimal("0")
    for item in venda.itens.all():
        if item.servico_id:
            servicos += item.total
        else:
            mercadorias += item.total
    mercadorias, servicos = _q(mercadorias), _q(servicos)
    desconto, acrescimo, total = _q(venda.desconto), _q(venda.acrescimo), _q(venda.total)
    # Diferença de arredondamento (centavos) entre o total gravado e a soma dos itens vai para a receita maior
    diferenca = total - (mercadorias + servicos - desconto + acrescimo)
    if servicos > mercadorias:
        servicos += diferenca
    else:
        mercadorias += diferenca
    cmv = _q(CMVItem.objects.filter(venda=venda).aggregate(t=Sum("total_cmv"))["t"])

    m = Montagem()
    m.add("CLIENTES", "D", total, venda.cliente.nome[:120])
    m.add("DESCONTO_VENDA", "D", desconto, "Desconto da venda")
    m.add("RECEITA_MERCADORIAS", "C", mercadorias, "Mercadorias")
    m.add("RECEITA_SERVICOS", "C", servicos, "Serviços")
    m.add("ACRESCIMO_VENDA", "C", acrescimo, "Acréscimo da venda")
    m.add("CMV", "D", cmv, "Custo das mercadorias vendidas")
    m.add("ESTOQUE", "C", cmv, "Baixa do estoque")
    # CSP padrão dos serviços (comercial/csp.py) contra a redutora dos custos de produção dos serviços
    csp = _q(CSPItem.objects.filter(venda=venda).aggregate(t=Sum("total_csp"))["t"])
    m.add("CSP", "D", csp, "Custo dos serviços prestados")
    m.add("CSP_APROPRIADO", "C", csp, "Mão de obra, ferramentas e insumos apropriados")
    if not m.partidas:
        return None
    historico = f"Venda {venda.numero_formatado} para {venda.cliente.nome}"
    return timezone.localdate(venda.data_emissao), historico[:250], m.partidas


#====================================
# CONTAS A PAGAR E A RECEBER DO FINANCEIRO (ETAPA 4)
#====================================
# Só os títulos criados no próprio Financeiro (lançamentos e contas manuais). Os de compra, venda e
# devolução já estão no lançamento do documento de origem.
ORIGENS_TITULO_PROPRIAS = ("LANCAMENTO", "MANUAL", "RECEITA")


def e_conta_pagar(titulo):
    return titulo._meta.model_name == "financeiropagar"


def montar_titulo(titulo):
    # Despesa: D conta da categoria / C Contas a pagar. Receita: D Contas a receber / C conta da categoria.
    if titulo.origem not in ORIGENS_TITULO_PROPRIAS or titulo.status == "cancelado":
        return None
    categoria = titulo.categoria
    if categoria is None:
        raise ValidationError(f'O título "{titulo.descricao}" não tem categoria financeira.')
    if categoria.conta_contabil is None:
        raise ValidationError(f'A categoria "{categoria.nome}" não está ligada a uma conta contábil. '
                              "Ligue em Contabilidade > Categorias e contas.")
    pagar = e_conta_pagar(titulo)
    contato = titulo.contato if pagar else titulo.cliente
    nome = contato.nome[:120] if contato else ""
    m = Montagem()
    if pagar:
        m.add_conta(categoria.conta_contabil, "D", titulo.valor, categoria.nome)
        m.add("CONTAS_PAGAR", "C", titulo.valor, nome)
    else:
        m.add("CONTAS_RECEBER", "D", titulo.valor, nome)
        m.add_conta(categoria.conta_contabil, "C", titulo.valor, categoria.nome)
    if not m.partidas:
        return None
    historico = f"{'Conta a pagar' if pagar else 'Conta a receber'}: {titulo.descricao}"
    return titulo.data_lancamento, historico[:250], m.partidas


def papel_do_titulo(titulo):
    # Conta de passivo (a pagar) ou de ativo (a receber) em que o título foi registrado
    if e_conta_pagar(titulo):
        return {"COMPRA": "FORNECEDORES", "DEVOLUCAO": "CREDITO_CLIENTES"}.get(titulo.origem, "CONTAS_PAGAR")
    return {"VENDA": "CLIENTES", "DEVOLUCAO": "CREDITO_FORNECEDORES"}.get(titulo.origem, "CONTAS_RECEBER")


#====================================
# MOVIMENTOS DE CAIXA (ETAPA 4)
#====================================

def conta_do_caixa(caixa):
    if caixa is not None and caixa.conta_contabil_id:
        return caixa.conta_contabil
    return conta_do_papel("CAIXA")


def origem_do_movimento(mov):
    if mov.origem in ("PAGAMENTO", "RECEITA") or (mov.origem == "ESTORNO" and mov.referencia_tipo in ("D", "R")):
        return "QUITACAO"
    return "CAIXA"


# Observação gravada pela quitação (financeiro.services.detalhe_acrescimos):
# "Título R$ 100.00, juros R$ 2.00, multa R$ 1.00, desconto R$ 0.50"
ACRESCIMOS = re.compile(r"(Título|juros|multa|desconto) R\$ (\d+(?:\.\d+)?)")


def partes_da_quitacao(mov):
    # (principal, juros + multa, desconto) de um movimento de quitação
    valores = {nome.lower(): Decimal(v) for nome, v in ACRESCIMOS.findall(mov.observacao or "")}
    encargos = valores.get("juros", ZERO) + valores.get("multa", ZERO)
    desconto = valores.get("desconto", ZERO)
    return mov.valor - encargos + desconto, encargos, desconto


def _titulo_do_movimento(mov):
    from financeiro.models import FinanceiroPagar, FinanceiroReceber
    modelo = FinanceiroPagar if mov.referencia_tipo == "D" else FinanceiroReceber
    titulo = modelo.objects.filter(pk=mov.referencia_id).first()
    if titulo is None:
        raise ValidationError(f"O título #{mov.referencia_id} deste movimento não existe mais.")
    return titulo


def _quitacao_estornada(mov):
    # Movimento de quitação que este estorno desfaz (o estorno repete o valor do original)
    from financeiro.models import CaixaMovimento
    original = (CaixaMovimento.objects
                .filter(origem="PAGAMENTO" if mov.referencia_tipo == "D" else "RECEITA",
                        referencia_tipo=mov.referencia_tipo, referencia_id=mov.referencia_id,
                        id__lt=mov.id, valor=mov.valor)
                .order_by("-id").first())
    if original is None:
        raise ValidationError("Não foi encontrada a quitação desfeita por este estorno.")
    return original


def _partidas_quitacao(m, quitacao, inverter=False):
    # Lado do título e dos encargos/descontos (o lado do caixa é posto por montar_movimento)
    def lado(tipo):
        return ("C" if tipo == "D" else "D") if inverter else tipo

    titulo = _titulo_do_movimento(quitacao)
    principal, encargos, desconto = partes_da_quitacao(quitacao)
    nome = titulo.descricao[:120]
    if quitacao.referencia_tipo == "D":
        m.add(papel_do_titulo(titulo), lado("D"), principal, nome)
        m.add("JUROS_PAGOS", lado("D"), encargos, "Juros e multa")
        m.add("DESCONTOS_OBTIDOS", lado("C"), desconto, "Desconto obtido")
    else:
        m.add(papel_do_titulo(titulo), lado("C"), principal, nome)
        m.add("JUROS_RECEBIDOS", lado("C"), encargos, "Juros e multa")
        m.add("DESCONTOS_CONCEDIDOS", lado("D"), desconto, "Desconto concedido")


def montar_movimento(mov):
    # Entrada: D caixa/banco. Saída: C caixa/banco. A contrapartida depende da origem do movimento.
    m = Montagem()
    lado_caixa = "D" if mov.tipo == "E" else "C"
    outro = "C" if lado_caixa == "D" else "D"
    descricao = mov.descricao or ""
    m.add_conta(conta_do_caixa(mov.caixa), lado_caixa, mov.valor, mov.caixa.nome if mov.caixa else "")

    if mov.origem in ("PAGAMENTO", "RECEITA"):
        _partidas_quitacao(m, mov)
    elif mov.origem == "ESTORNO" and mov.referencia_tipo in ("D", "R"):
        _partidas_quitacao(m, _quitacao_estornada(mov), inverter=True)
    elif mov.origem == "VENDA":
        m.add("CLIENTES", outro, mov.valor, "Entrada da venda")
    elif mov.origem == "DEVOLUCAO":
        # Saída: reembolso ao cliente (devolução de venda). Entrada: reembolso do fornecedor (de compra)
        m.add("CLIENTES" if mov.tipo == "S" else "FORNECEDORES", outro, mov.valor, "Reembolso da devolução")
    elif mov.origem == "ESTORNO" and descricao.startswith("Estorno do reembolso"):
        m.add("CLIENTES" if mov.tipo == "E" else "FORNECEDORES", outro, mov.valor, "Estorno do reembolso")
    elif mov.origem == "ESTORNO" and descricao.startswith("Estorno da venda"):
        m.add("CLIENTES", outro, mov.valor, "Devolução da entrada")
    elif mov.origem == "MANUAL":
        m.add("AJUSTE_CAIXA", outro, mov.valor, descricao[:120])
    else:
        raise ValidationError(f'Movimento de caixa de origem "{mov.get_origem_display()}" não tem regra de '
                              "contabilização automática. Faça o lançamento manual em Contabilidade > Novo lançamento.")
    if not m.partidas:
        return None
    historico = descricao + (f" ({mov.caixa.nome})" if mov.caixa else "")
    return mov.data, historico[:250], m.partidas


#====================================
# DEVOLUÇÕES (ETAPA 4)
#====================================

def montar_devolucao(dev):
    if dev.status != "confirmada":
        return None
    nome = dev.contato.nome[:120]
    m = Montagem()
    if dev.tipo == "VENDA":
        # D Devoluções de vendas / C Clientes (abatido e reembolsado) e C Crédito do cliente;
        # o que volta para a prateleira sai do CMV e volta ao Estoque
        m.add("DEVOLUCAO_VENDA", "D", dev.valor_total, "Valor devolvido")
        m.add("CLIENTES", "C", dev.valor_abatido + dev.valor_reembolso, nome)
        m.add("CREDITO_CLIENTES", "C", dev.valor_credito, nome)
        custo = sum((i.custo_total for i in dev.itens.filter(produto__isnull=False, volta_estoque=True)), ZERO)
        m.add("ESTOQUE", "D", custo, "Mercadoria de volta ao estoque")
        m.add("CMV", "C", custo, "Custo da mercadoria devolvida")
        historico = f"Devolução #{dev.pk} da venda {dev.venda.numero_formatado} ({dev.contato.nome})"
    else:
        # D Fornecedores (abatido e reembolsado) e D Crédito com fornecedor / C Estoque e créditos de tributos
        creditos = {papel: ZERO for papel in PAPEIS_CREDITO}
        for item in dev.itens.select_related("compra_item"):
            base = item.compra_item.quantidade_estoque if item.compra_item_id else ZERO
            if base:
                for papel, valor in _creditos_item(item.compra_item, item.quantidade / base).items():
                    creditos[papel] += valor
        creditos = {papel: _q(v) for papel, v in creditos.items()}
        m.add("FORNECEDORES", "D", dev.valor_abatido + dev.valor_reembolso, nome)
        m.add("CREDITO_FORNECEDORES", "D", dev.valor_credito, nome)
        for papel in PAPEIS_CREDITO:
            m.add(papel, "C", creditos[papel], "Estorno do crédito de tributo")
        m.add("ESTOQUE", "C", _q(dev.valor_total) - sum(creditos.values()), "Mercadoria devolvida")
        historico = f"Devolução #{dev.pk} da compra #{dev.compra_id} ({dev.contato.nome})"
    if not m.partidas:
        return None
    return dev.data, historico[:250], m.partidas


#====================================
# SINCRONIZAÇÃO
#====================================

def lancamento_ativo(documento, origem):
    ct = ContentType.objects.get_for_model(documento)
    return (LancamentoContabil.objects
            .filter(content_type=ct, object_id=documento.pk, origem=origem, estorno__isnull=True)
            .order_by("-numero").first())


def _igual(lanc, data, partidas):
    if lanc.data != data:
        return False
    atuais = sorted((p.conta_id, p.tipo, p.valor) for p in lanc.partidas.all())
    novas = sorted((p.conta.pk, p.tipo, p.valor) for p in partidas)
    return atuais == novas


def _registrar_pendencia(documento, origem, erro):
    mensagem = "; ".join(erro.messages) if isinstance(erro, ValidationError) else f"Erro inesperado: {erro}"
    PendenciaContabil.objects.update_or_create(
        content_type=ContentType.objects.get_for_model(documento), object_id=documento.pk, evento=origem,
        defaults={"mensagem": mensagem},
    )


def _limpar_pendencia(documento, origem):
    PendenciaContabil.objects.filter(
        content_type=ContentType.objects.get_for_model(documento), object_id=documento.pk, evento=origem,
    ).delete()


def sincronizar(documento, origem, montar, usuario=None, imutavel=False):
    # Deixa a contabilidade igual ao documento. Devolve CRIADO, REFEITO, ESTORNADO, SEM_MUDANCA, NADA ou PENDENTE.
    # imutavel: documento que não muda depois de gravado (movimento de caixa automático); se já tem
    # lançamento, fica como está.
    try:
        with transaction.atomic():
            if imutavel and lancamento_ativo(documento, origem) is not None:
                _limpar_pendencia(documento, origem)
                return SEM_MUDANCA
            novo = montar(documento)
            if novo is not None and novo[0] < ConfiguracaoContabil.atual().data_inicio:
                novo = None  # documento anterior ao início da contabilidade
            ativo = lancamento_ativo(documento, origem)

            # Mês fechado (Etapa 5): o lançamento vai para o primeiro dia aberto
            if novo is not None:
                data_doc = novo[0]
                data = periodos.data_aberta(data_doc)
                historico = novo[1]
                if data != data_doc:
                    historico = f"{historico} (documento de {data_doc:%d/%m/%Y}, mês fechado)"[:250]
                novo = (data, historico, novo[2], data_doc)

            if ativo is not None and novo is not None and (
                    _igual(ativo, novo[3], novo[2]) or _igual(ativo, novo[0], novo[2])):
                resultado = SEM_MUDANCA
            else:
                if ativo is not None:
                    motivo = "documento alterado" if novo is not None else "documento cancelado"
                    estornar_lancamento(ativo, data=periodos.data_aberta(ativo.data), usuario=usuario, motivo=motivo)
                if novo is not None:
                    data, historico, partidas, _ = novo
                    registrar_lancamento(data, historico, partidas, origem=origem, usuario=usuario,
                                         documento=documento)
                if novo is None:
                    resultado = ESTORNADO if ativo is not None else NADA
                else:
                    resultado = REFEITO if ativo is not None else CRIADO
            _limpar_pendencia(documento, origem)
            return resultado
    except Exception as erro:  # a venda/compra não pode falhar por causa da contabilidade
        if not isinstance(erro, ValidationError):
            logger.exception("Falha ao contabilizar %s #%s", origem, documento.pk)
        _registrar_pendencia(documento, origem, erro)
        return PENDENTE


def _ligada(forcar):
    return forcar or ConfiguracaoContabil.atual().contabilizar_automatico


def regra_do_documento(documento):
    # (origem do lançamento, função que monta, imutável) para o tipo de documento
    modelo = documento._meta.label_lower
    if modelo == "comercial.compra":
        return "COMPRA", montar_compra, False
    if modelo == "comercial.venda":
        return "VENDA", montar_venda, False
    if modelo == "comercial.devolucao":
        return "DEVOLUCAO", montar_devolucao, False
    if modelo in ("financeiro.financeiropagar", "financeiro.financeiroreceber"):
        return "TITULO", montar_titulo, False
    if modelo == "financeiro.caixamovimento":
        return origem_do_movimento(documento), montar_movimento, documento.origem != "MANUAL"
    raise ValueError(f"Documento sem contabilização automática: {modelo}")


def contabilizar(documento, usuario=None, forcar=False):
    # Contabiliza (ou acerta) um documento lido de novo do banco
    if not _ligada(forcar):
        return DESLIGADO
    documento = type(documento).objects.get(pk=documento.pk)
    origem, montar, imutavel = regra_do_documento(documento)
    return sincronizar(documento, origem, montar, usuario, imutavel)


def contabilizar_compra(compra, usuario=None, forcar=False):
    return contabilizar(compra, usuario, forcar)


def contabilizar_venda(venda, usuario=None, forcar=False):
    return contabilizar(venda, usuario, forcar)


def estornar_documento(documento, origem=None, usuario=None, forcar=False):
    # Estorna o lançamento ativo do documento (compra excluída, título ou movimento apagado...)
    if not _ligada(forcar):
        return DESLIGADO
    origem = origem or regra_do_documento(documento)[0]
    return sincronizar(documento, origem, lambda doc: None, usuario)


#====================================
# PENDÊNCIAS E LIGAÇÃO COM OS DOCUMENTOS
#====================================

def documento_url(content_type, object_id):
    # Tela do documento de origem, ou None se não houver
    if content_type is None:
        return None
    rotas = {
        "venda": ("comercial:venda_detalhe", [object_id]),
        "compra": ("comercial:compra_detalhe", [object_id]),
        "devolucao": ("comercial:devolucao_detalhe", [object_id]),
        "financeiropagar": ("financeiro:titulo_detalhe", ["D", object_id]),
        "financeiroreceber": ("financeiro:titulo_detalhe", ["R", object_id]),
        "caixamovimento": ("financeiro:caixa_movimento_detalhe", [object_id]),
    }
    rota = rotas.get(content_type.model)
    if not rota or content_type.model_class() is None or not content_type.model_class().objects.filter(pk=object_id).exists():
        return None
    try:
        return reverse(rota[0], args=rota[1])
    except NoReverseMatch:
        return None


NOMES_DOCUMENTO = {
    "compra": "Compra", "devolucao": "Devolução", "financeiropagar": "Conta a pagar",
    "financeiroreceber": "Conta a receber", "caixamovimento": "Movimento de caixa",
}


def documento_nome(content_type, object_id):
    if content_type is None:
        return ""
    modelo = content_type.model_class()
    existe = modelo is not None and modelo.objects.filter(pk=object_id).exists()
    if content_type.model == "venda":
        venda = modelo.objects.filter(pk=object_id).first() if modelo else None
        return f"Venda {venda.numero_formatado}" if venda else f"Venda #{object_id} (excluída)"
    nome = NOMES_DOCUMENTO.get(content_type.model, content_type.name)
    return f"{nome} #{object_id}" + ("" if existe else " (excluído)")


def reprocessar(pendencia, usuario=None):
    documento = pendencia.documento
    if documento is None:  # documento apagado: não há mais o que contabilizar
        pendencia.delete()
        return NADA
    return contabilizar(documento, usuario=usuario, forcar=True)
