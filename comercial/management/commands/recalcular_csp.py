# Recalcula o CSP (custo padrão dos serviços) das vendas finalizadas a partir de uma data, com os tempos,
# insumos e custos-hora cadastrados hoje, e refaz o lançamento contábil da venda (D CSP / C custos
# apropriados). Use depois de preencher os tempos dos serviços ou de corrigir o custo-hora de um mês.
# Sem --aplicar, só mostra o que mudaria.
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.dateparse import parse_date

from comercial.csp import registrar_csp
from comercial.models import Venda
from contabil.automatico import contabilizar_venda


class _Simulacao(Exception):
    pass


class Command(BaseCommand):
    help = ("Recalcula o CSP das vendas finalizadas desde uma data e refaz o lançamento contábil delas. "
            "Sem --aplicar, só mostra o que mudaria.")

    def add_arguments(self, parser):
        parser.add_argument("--desde", help="Data inicial no formato AAAA-MM-DD (padrão: todas as vendas).")
        parser.add_argument("--aplicar", action="store_true", help="Grava o CSP e os lançamentos.")

    def handle(self, desde=None, aplicar=False, **options):
        vendas = Venda.objects.filter(status="finalizada", itens__servico__isnull=False).distinct()
        if desde:
            data = parse_date(desde)
            if data is None:
                raise CommandError("Use a data no formato AAAA-MM-DD, por exemplo 2026-04-01.")
            vendas = vendas.filter(data_emissao__date__gte=data)
        vendas = vendas.order_by("data_emissao", "id")

        mudaram, total_antes, total_depois = 0, Decimal("0"), Decimal("0")
        for venda in vendas:
            antes = venda.csp
            try:
                with transaction.atomic():
                    depois = registrar_csp(venda)
                    if aplicar and depois != antes:
                        contabilizar_venda(venda)
                    if not aplicar:
                        raise _Simulacao
            except _Simulacao:
                pass
            total_antes += antes
            total_depois += depois
            if depois != antes:
                mudaram += 1
                self.stdout.write(f"Venda {venda.numero_formatado} ({venda.data_emissao:%d/%m/%Y}): "
                                  f"CSP R$ {antes:.2f} -> R$ {depois:.2f}")

        acao = "recalculadas" if aplicar else "mudariam"
        self.stdout.write(self.style.SUCCESS(
            f"{vendas.count()} venda(s) com serviço; {mudaram} {acao}. "
            f"CSP total R$ {total_antes:.2f} -> R$ {total_depois:.2f}."))
        if not aplicar and mudaram:
            self.stdout.write("Rode de novo com --aplicar para gravar.")
