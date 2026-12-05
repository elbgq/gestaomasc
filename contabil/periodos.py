# contabil/periodos.py
#
# Etapa 5: fechamento mensal. Os meses fecham em ordem, desde o mês de início da contabilidade, e
# reabrem do último fechado para trás. Assim a contabilidade fica fechada "até" uma data: nenhum
# lançamento (novo ou estorno) entra com data até ela. Correções vão para o mês aberto.
import calendar
from datetime import date, timedelta

from django.core.exceptions import ValidationError
from django.utils import timezone

from contabil.models import ConfiguracaoContabil, PeriodoContabil

NOMES_MES = ("", "janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
             "outubro", "novembro", "dezembro")


def ultimo_dia(ano, mes):
    return date(ano, mes, calendar.monthrange(ano, mes)[1])


def mes_seguinte(ano, mes):
    return (ano + 1, 1) if mes == 12 else (ano, mes + 1)


def mes_anterior(ano, mes):
    return (ano - 1, 12) if mes == 1 else (ano, mes - 1)


def fechado_ate():
    # Último dia do último mês fechado, ou None se nenhum mês está fechado
    ultimo = PeriodoContabil.objects.filter(fechado=True).order_by("-ano", "-mes").first()
    return ultimo_dia(ultimo.ano, ultimo.mes) if ultimo else None


def esta_fechada(data):
    limite = fechado_ate()
    return limite is not None and data <= limite


def data_aberta(data):
    # A própria data, ou o primeiro dia aberto se ela cair num mês fechado
    limite = fechado_ate()
    if limite is not None and data <= limite:
        return limite + timedelta(days=1)
    return data


def conferir_data(data):
    # Usado por registrar_lancamento: recusa data em mês fechado
    limite = fechado_ate()
    if data is not None and limite is not None and data <= limite:
        return (f"O mês {data:%m/%Y} está fechado. Use uma data a partir de "
                f"{limite + timedelta(days=1):%d/%m/%Y} ou reabra o mês em Contabilidade > Fechamento mensal.")
    return None


def meses():
    # Meses do início da contabilidade até o mês atual, com a situação de cada um
    inicio = ConfiguracaoContabil.atual().data_inicio
    hoje = timezone.localdate()
    registros = {(p.ano, p.mes): p for p in PeriodoContabil.objects.select_related("fechado_por", "reaberto_por")}
    linhas = []
    ano, mes = inicio.year, inicio.month
    ultimo_fechado = None
    while (ano, mes) <= (hoje.year, hoje.month):
        reg = registros.get((ano, mes))
        fechado = bool(reg and reg.fechado)
        if fechado:
            ultimo_fechado = (ano, mes)
        linhas.append({
            "ano": ano, "mes": mes, "nome": f"{NOMES_MES[mes].capitalize()} de {ano}",
            "inicio": max(date(ano, mes, 1), inicio), "fim": ultimo_dia(ano, mes),
            "fechado": fechado, "registro": reg,
        })
        ano, mes = mes_seguinte(ano, mes)
    # Pode fechar: o primeiro mês aberto, se já terminou. Pode reabrir: o último fechado.
    for l in linhas:
        l["pode_fechar"] = not l["fechado"] and l["fim"] < hoje and (
            ultimo_fechado is None and (l["ano"], l["mes"]) == (inicio.year, inicio.month)
            or ultimo_fechado is not None and (l["ano"], l["mes"]) == mes_seguinte(*ultimo_fechado))
        l["pode_reabrir"] = l["fechado"] and (l["ano"], l["mes"]) == ultimo_fechado
    return linhas


def _nota(texto, usuario):
    nome = (usuario.get_full_name() or usuario.username) if getattr(usuario, "pk", None) else "sistema"
    return f"{timezone.localtime():%d/%m/%Y %H:%M} {nome}: {texto}"


def fechar(ano, mes, usuario=None):
    linha = next((l for l in meses() if (l["ano"], l["mes"]) == (ano, mes)), None)
    if linha is None:
        raise ValidationError("Mês fora do período da contabilidade.")
    if linha["fechado"]:
        raise ValidationError(f"{linha['nome']} já está fechado.")
    if not linha["pode_fechar"]:
        if linha["fim"] >= timezone.localdate():
            raise ValidationError(f"{linha['nome']} ainda não terminou.")
        raise ValidationError("Feche antes os meses anteriores, em ordem.")
    reg, _ = PeriodoContabil.objects.get_or_create(ano=ano, mes=mes)
    reg.fechado = True
    reg.fechado_em = timezone.now()
    reg.fechado_por = usuario if getattr(usuario, "pk", None) else None
    reg.historico = f"{reg.historico}\n{_nota('fechou o mês', usuario)}".strip()
    reg.save()
    return reg


def reabrir(ano, mes, usuario=None, motivo=""):
    linha = next((l for l in meses() if (l["ano"], l["mes"]) == (ano, mes)), None)
    if linha is None or not linha["fechado"]:
        raise ValidationError("Este mês não está fechado.")
    if not linha["pode_reabrir"]:
        raise ValidationError("Reabra antes os meses seguintes, do último para trás.")
    reg = linha["registro"]
    reg.fechado = False
    reg.reaberto_em = timezone.now()
    reg.reaberto_por = usuario if getattr(usuario, "pk", None) else None
    texto = "reabriu o mês" + (f" (motivo: {motivo.strip()})" if motivo.strip() else "")
    reg.historico = f"{reg.historico}\n{_nota(texto, usuario)}".strip()
    reg.save()
    return reg
