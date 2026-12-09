# cadastros/custos_servico.py
#
# Custo padrão dos serviços (CSP). Regra única usada pelo cadastro, pela venda e pelos relatórios:
#
#   CSP = quantidade × [ tempo padrão × (custo-hora MOD + custo-hora ferramentas) + insumos padrão ]
#
# O custo-hora vem do registro mensal (CustoHoraServico) vigente na data da venda.
# Material que o cliente compra como produto entra no CMV, não aqui.
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from cadastros.models import CustoHoraServico

ZERO = Decimal("0")
CENTAVO = Decimal("0.01")


def _q(valor):
    return Decimal(valor or 0).quantize(CENTAVO, ROUND_HALF_UP)


@dataclass
class CustoServico:
    quantidade: Decimal = ZERO
    horas: Decimal = ZERO
    custo_hora_mod: Decimal = ZERO
    custo_hora_ferramentas: Decimal = ZERO
    custo_mod: Decimal = ZERO
    custo_ferramentas: Decimal = ZERO
    custo_insumos: Decimal = ZERO
    total: Decimal = ZERO
    competencia: object = None
    avisos: list = field(default_factory=list)


def calcular_csp(servico, quantidade=Decimal("1"), data=None, custo_hora=None):
    # custo_hora: CustoHoraServico já buscado (evita consulta por item); None busca o vigente na data
    quantidade = Decimal(quantidade or 0)
    if custo_hora is None:
        custo_hora = CustoHoraServico.vigente(data)
    r = CustoServico(quantidade=quantidade)
    tempo = servico.tempo_padrao
    if tempo is None:
        r.avisos.append(f"{servico.codsv or ''} {servico.descricao}: sem tempo padrão".strip())
        tempo = ZERO
    r.horas = (tempo * quantidade).quantize(Decimal("0.001"), ROUND_HALF_UP)
    if custo_hora is not None:
        r.competencia = custo_hora.competencia
        r.custo_hora_mod = custo_hora.custo_hora_mod
        r.custo_hora_ferramentas = custo_hora.custo_hora_ferramentas
    elif tempo:
        r.avisos.append("Custo-hora dos serviços não informado")
    r.custo_mod = _q(tempo * quantidade * r.custo_hora_mod)
    r.custo_ferramentas = _q(tempo * quantidade * r.custo_hora_ferramentas)
    r.custo_insumos = _q((servico.insumos_padrao or ZERO) * quantidade)
    r.total = r.custo_mod + r.custo_ferramentas + r.custo_insumos
    return r


def sugerir_tempo(preco, valor_hora):
    # Primeira estimativa: preço do serviço ÷ valor-hora de venda de referência, em quartos de hora
    if not preco or not valor_hora or valor_hora <= 0:
        return None
    horas = Decimal(preco) / Decimal(valor_hora)
    quartos = (horas * 4).quantize(Decimal("1"), ROUND_HALF_UP)
    return max(quartos, Decimal("1")) / 4
