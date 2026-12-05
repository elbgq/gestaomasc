# Gera (ou acerta) os lançamentos automáticos das operações já registradas: compras, vendas,
# devoluções, contas a pagar e a receber do Financeiro e movimentos de caixa.
# Cada documento fica com um único lançamento ativo: rodar de novo não duplica.
from collections import Counter

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.dateparse import parse_date

from comercial.models import Compra, Devolucao, Venda
from contabil.automatico import ORIGENS_TITULO_PROPRIAS, PENDENTE, contabilizar, documento_nome
from contabil.models import ConfiguracaoContabil, LancamentoContabil
from django.contrib.contenttypes.models import ContentType
from financeiro.models import CaixaMovimento, FinanceiroPagar, FinanceiroReceber


class Command(BaseCommand):
    help = (
        "Contabiliza as operações registradas a partir de uma data (padrão: início da contabilidade): "
        "compras e vendas finalizadas, devoluções, contas a pagar e a receber do Financeiro e movimentos de "
        "caixa. Documentos já contabilizados e sem mudança ficam como estão. "
        "Sem --aplicar, só mostra o que seria feito."
    )

    def add_arguments(self, parser):
        parser.add_argument("--desde", help="Data inicial no formato AAAA-MM-DD (padrão: início da contabilidade).")
        parser.add_argument("--aplicar", action="store_true", help="Grava os lançamentos.")

    def handle(self, desde=None, aplicar=False, **options):
        inicio = ConfiguracaoContabil.atual().data_inicio
        if desde:
            desde = parse_date(desde)
            if desde is None:
                raise CommandError("Use a data no formato AAAA-MM-DD, por exemplo 2026-04-01.")
        if desde and desde < inicio:
            self.stdout.write(self.style.WARNING(
                f"A contabilidade começa em {inicio:%d/%m/%Y}; documentos anteriores não são contabilizados."))
        desde = max(desde or inicio, inicio)

        grupos = (
            ("Compras", lambda: Compra.objects.filter(data__gte=desde).order_by("data", "pk"),
             lambda c: c.confirmada),
            ("Vendas", lambda: Venda.objects.filter(data_emissao__date__gte=desde).order_by("data_emissao", "pk"),
             lambda v: v.status == "finalizada"),
            ("Devoluções", lambda: Devolucao.objects.filter(data__gte=desde).order_by("data", "pk"),
             lambda d: d.status == "confirmada"),
            ("Contas a pagar", lambda: FinanceiroPagar.objects.filter(
                data_lancamento__gte=desde, origem__in=ORIGENS_TITULO_PROPRIAS).order_by("data_lancamento", "pk"),
             lambda t: t.status != "cancelado"),
            ("Contas a receber", lambda: FinanceiroReceber.objects.filter(
                data_lancamento__gte=desde, origem__in=ORIGENS_TITULO_PROPRIAS).order_by("data_lancamento", "pk"),
             lambda t: t.status != "cancelado"),
            ("Movimentos de caixa", lambda: CaixaMovimento.objects.filter(data__gte=desde).order_by("data", "pk"),
             lambda m: True),
        )

        resultados = {nome: Counter() for nome, _, _ in grupos}
        pendentes = []
        with transaction.atomic():
            # Documentos com lançamento ativo entram mesmo cancelados, para o lançamento ser estornado
            com_lancamento = set(LancamentoContabil.objects.filter(
                estorno__isnull=True, object_id__isnull=False,
            ).values_list("content_type_id", "object_id"))

            for nome, consulta, ativo in grupos:
                for doc in consulta():
                    ct = ContentType.objects.get_for_model(doc)
                    if not ativo(doc) and (ct.id, doc.pk) not in com_lancamento:
                        continue
                    r = contabilizar(doc, forcar=True)
                    resultados[nome][r] += 1
                    if r == PENDENTE:
                        pendentes.append(documento_nome(ct, doc.pk))

            if not aplicar:
                transaction.set_rollback(True)

        self.stdout.write(f"Documentos a partir de {desde:%d/%m/%Y}:")
        for nome, _, _ in grupos:
            contagem = resultados[nome]
            if not contagem:
                self.stdout.write(f"  {nome}: nenhum.")
                continue
            partes = ", ".join(f"{qtd} {resultado}" for resultado, qtd in sorted(contagem.items()))
            self.stdout.write(f"  {nome}: {partes}.")
        if pendentes:
            self.stdout.write(self.style.WARNING(
                f"{len(pendentes)} documento(s) com pendência (ver Contabilidade > Pendências): "
                + ", ".join(pendentes[:20]) + ("..." if len(pendentes) > 20 else "")))
        if aplicar:
            self.stdout.write(self.style.SUCCESS("Lançamentos gravados."))
        else:
            self.stdout.write(self.style.WARNING("Nada foi gravado. Rode de novo com --aplicar para gravar."))
