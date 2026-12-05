# contabil/services.py
#
# Todo lançamento contábil passa por registrar_lancamento(): ele confere as partidas dobradas
# (débitos = créditos), as contas e a data, e grava tudo de uma vez (ou nada).
from dataclasses import dataclass
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from contabil import periodos
from contabil.models import ConfiguracaoContabil, ContaContabil, LancamentoContabil, PartidaContabil
from contabil.plano_padrao import codigo_sugerido

CENTAVO = Decimal("0.01")


def conta_sugerida(categoria):
    # Conta analítica ativa mais provável para uma categoria financeira (ou None se não existir)
    codigo = codigo_sugerido(categoria.nome, categoria.tipo, categoria.grupo_dre)
    return ContaContabil.objects.filter(codigo=codigo, tipo="A", ativa=True).first()


def brl(valor):
    # 1234.5 -> "R$ 1.234,50"
    texto = f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto}"


@dataclass
class Partida:
    conta: ContaContabil
    tipo: str  # "D" ou "C"
    valor: Decimal
    historico: str = ""


def _conferir(data, historico, partidas, aceitar_inativas=False):
    erros = []
    inicio = ConfiguracaoContabil.atual().data_inicio
    if data is None:
        erros.append("Informe a data do lançamento.")
    elif data < inicio:
        erros.append(f"A contabilidade começa em {inicio:%d/%m/%Y}. Use uma data a partir dela.")
    else:
        fechado = periodos.conferir_data(data)
        if fechado:
            erros.append(fechado)
    if not (historico or "").strip():
        erros.append("Informe o histórico do lançamento.")
    if len(partidas) < 2:
        erros.append("O lançamento precisa de pelo menos duas linhas (um débito e um crédito).")

    debitos = creditos = Decimal("0")
    for p in partidas:
        nome = p.conta.codigo if p.conta else "?"
        if p.conta is None:
            erros.append("Há uma linha sem conta.")
            continue
        if p.conta.tipo != "A":
            erros.append(f"A conta {p.conta} é sintética. Use uma conta analítica.")
        if not p.conta.ativa and not aceitar_inativas:
            erros.append(f"A conta {p.conta} está inativa.")
        if p.tipo not in ("D", "C"):
            erros.append(f"Linha da conta {nome}: informe se é débito ou crédito.")
        if p.valor is None or p.valor <= 0:
            erros.append(f"Linha da conta {nome}: o valor precisa ser maior que zero.")
            continue
        if p.valor != p.valor.quantize(CENTAVO):
            erros.append(f"Linha da conta {nome}: use no máximo 2 casas decimais.")
        if p.tipo == "D":
            debitos += p.valor
        elif p.tipo == "C":
            creditos += p.valor

    if partidas and not any(p.tipo == "D" for p in partidas):
        erros.append("O lançamento precisa ter ao menos um débito.")
    if partidas and not any(p.tipo == "C" for p in partidas):
        erros.append("O lançamento precisa ter ao menos um crédito.")
    if debitos != creditos:
        erros.append(f"Débitos ({brl(debitos)}) e créditos ({brl(creditos)}) não batem. "
                     f"Diferença: {brl(abs(debitos - creditos))}.")
    if erros:
        raise ValidationError(erros)


@transaction.atomic
def registrar_lancamento(data, historico, partidas, origem="MANUAL", usuario=None, documento=None,
                         estorno_de=None, aceitar_inativas=False):
    # Grava o lançamento e as partidas. Lança ValidationError (lista de mensagens) se algo não bater.
    _conferir(data, historico, partidas, aceitar_inativas)
    # Número sequencial. Duas gravações ao mesmo tempo com o mesmo número são barradas pelo banco (número único)
    ultimo = LancamentoContabil.objects.aggregate(m=Max("numero"))["m"] or 0
    lanc = LancamentoContabil(
        numero=ultimo + 1, data=data, historico=historico.strip(), origem=origem,
        usuario=usuario if (usuario and usuario.is_authenticated) else None, estorno_de=estorno_de,
    )
    if documento is not None:
        lanc.documento = documento
    lanc.save()
    PartidaContabil.objects.bulk_create([
        PartidaContabil(lancamento=lanc, conta=p.conta, tipo=p.tipo, valor=p.valor, historico=(p.historico or "").strip())
        for p in partidas
    ])
    return lanc


@transaction.atomic
def estornar_lancamento(lancamento, data=None, usuario=None, motivo=""):
    # Cria o lançamento inverso (débito vira crédito). O original fica guardado, marcado como estornado.
    lancamento = LancamentoContabil.objects.select_for_update().get(pk=lancamento.pk)
    if lancamento.estorno_de_id:
        raise ValidationError("Este lançamento já é um estorno. Para refazer, faça um lançamento novo.")
    if lancamento.foi_estornado:
        raise ValidationError(f"Este lançamento já foi estornado pelo lançamento {lancamento.estorno.numero}.")
    data = data or timezone.localdate()
    if data < lancamento.data:
        raise ValidationError("A data do estorno não pode ser anterior à data do lançamento original.")

    inversas = []
    for p in lancamento.partidas.select_related("conta"):
        inversas.append(Partida(p.conta, "C" if p.tipo == "D" else "D", p.valor, p.historico))
    historico = f"Estorno do lançamento {lancamento.numero}: {lancamento.historico}"
    if motivo.strip():
        historico += f" (motivo: {motivo.strip()})"
    # A conta pode ter sido inativada depois do lançamento; o estorno precisa passar mesmo assim
    return registrar_lancamento(data, historico[:250], inversas, origem="ESTORNO", usuario=usuario,
                                documento=lancamento.documento, estorno_de=lancamento, aceitar_inativas=True)
