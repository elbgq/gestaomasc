# comercial/csp.py
#
# CSP da venda: um CSPItem por item de serviço, com o cálculo congelado na finalização
# (horas, custos-hora do mês, mão de obra, ferramentas, insumos). Refeito a cada nova finalização,
# apagado no estorno. A contabilização (D CSP / C custos apropriados) fica em contabil/automatico.py.
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from cadastros.custos_servico import calcular_csp
from cadastros.models import CustoHoraServico
from comercial.models import CSPItem


def registrar_csp(venda):
    with transaction.atomic():
        CSPItem.objects.filter(venda=venda).delete()
        data = timezone.localdate(venda.data_emissao) if venda.data_emissao else None
        custo_hora = CustoHoraServico.vigente(data)
        total = Decimal("0.00")
        for item in venda.itens.select_related("servico"):
            if not item.servico_id:
                continue
            r = calcular_csp(item.servico, item.quantidade, custo_hora=custo_hora)
            CSPItem.objects.create(
                venda=venda, item=item, servico=item.servico, quantidade=item.quantidade, horas=r.horas,
                custo_hora_mod=r.custo_hora_mod, custo_hora_ferramentas=r.custo_hora_ferramentas,
                custo_mod=r.custo_mod, custo_ferramentas=r.custo_ferramentas, custo_insumos=r.custo_insumos,
                total_csp=r.total, incompleto=bool(r.avisos), data=venda.data_emissao,
            )
            total += r.total
        venda.csp = total
        type(venda).objects.filter(pk=venda.pk).update(csp=total)
    return total


def apagar_csp(venda):
    CSPItem.objects.filter(venda=venda).delete()
    venda.csp = Decimal("0")
    type(venda).objects.filter(pk=venda.pk).update(csp=0)


def avisos_csp(venda):
    # Serviços da venda cujo custo ficou incompleto (sem tempo padrão ou sem custo-hora no mês)
    itens = CSPItem.objects.filter(venda=venda, incompleto=True).select_related("servico")
    return [i.servico for i in itens]
