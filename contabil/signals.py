# contabil/signals.py
#
# Etapa 4: contas a pagar e a receber do Financeiro e movimentos de caixa são contabilizados ao serem
# gravados, alterados ou apagados, venham de qualquer tela (lançamento, conta manual, quitação, estorno,
# sangria, reforço...). Compras, vendas e devoluções chamam a contabilização direto no seu fluxo.
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from contabil import automatico
from financeiro.models import Caixa, CaixaMovimento, FinanceiroCategoria, FinanceiroPagar, FinanceiroReceber


def _titulo_proprio(titulo):
    return titulo.origem in automatico.ORIGENS_TITULO_PROPRIAS


@receiver(post_save, sender=FinanceiroPagar)
@receiver(post_save, sender=FinanceiroReceber)
def titulo_gravado(sender, instance, raw=False, **kwargs):
    if raw or not _titulo_proprio(instance):
        return
    automatico.contabilizar(instance)


@receiver(post_delete, sender=FinanceiroPagar)
@receiver(post_delete, sender=FinanceiroReceber)
def titulo_apagado(sender, instance, **kwargs):
    if _titulo_proprio(instance):
        automatico.estornar_documento(instance, "TITULO")


@receiver(post_save, sender=CaixaMovimento)
def movimento_gravado(sender, instance, raw=False, **kwargs):
    if raw:
        return
    automatico.contabilizar(instance)


@receiver(post_delete, sender=CaixaMovimento)
def movimento_apagado(sender, instance, **kwargs):
    automatico.estornar_documento(instance, automatico.origem_do_movimento(instance))


# Caixa e categoria criados sem conta contábil (pela tela ou pelo sistema) recebem a conta sugerida.
# Só na criação: se depois alguém tirar a conta pela tela, a escolha é respeitada.
@receiver(post_save, sender=Caixa)
def caixa_gravado(sender, instance, created=False, raw=False, **kwargs):
    if raw or not created or instance.conta_contabil_id:
        return
    from contabil.models import ContaContabil
    from contabil.plano_padrao import codigo_para_caixa
    conta = ContaContabil.objects.filter(codigo=codigo_para_caixa(instance.nome), tipo="A", ativa=True).first()
    if conta:
        Caixa.objects.filter(pk=instance.pk).update(conta_contabil=conta)
        instance.conta_contabil = conta


@receiver(post_save, sender=FinanceiroCategoria)
def categoria_gravada(sender, instance, created=False, raw=False, **kwargs):
    if raw or not created or instance.conta_contabil_id:
        return
    from contabil.services import conta_sugerida
    conta = conta_sugerida(instance)
    if conta:
        FinanceiroCategoria.objects.filter(pk=instance.pk).update(conta_contabil=conta)
        instance.conta_contabil = conta
