import io
from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from cadastros.models import Contato
from financeiro.models import CaixaMovimento, FinanceiroCategoria, FinanceiroPagar, FinanceiroReceber


class TituloTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_superuser("teste", password="teste")
        self.client.force_login(user)
        self.contato = Contato.objects.create(nome="Fornecedor", tipo="FORNECEDOR")
        self.categoria = FinanceiroCategoria.objects.create(nome="Despesas", tipo="D")

    def titulo_pagar(self):
        return FinanceiroPagar.objects.create(
            data_lancamento=date.today(), data_vencimento=date.today(), contato=self.contato,
            descricao="Conta", valor=Decimal("30.00"), categoria=self.categoria, origem="MANUAL",
        )

    def test_pagar_titulo_duas_vezes_gera_um_movimento(self):
        from financeiro.models import Caixa
        Caixa.objects.create(nome="Caixa Principal", saldo_inicial=Decimal("100.00"))
        titulo = self.titulo_pagar()
        url = reverse("financeiro:pagar_titulo", args=[titulo.id])
        self.client.post(url)
        self.client.post(url)
        self.assertEqual(CaixaMovimento.objects.count(), 1)

    def test_quitar_sem_caixa_principal_mostra_erro(self):
        titulo = self.titulo_pagar()
        resp = self.client.post(reverse("financeiro:titulo_confirmar_quitacao", args=["D", titulo.id]))
        self.assertEqual(resp.status_code, 302)
        titulo.refresh_from_db()
        self.assertEqual(titulo.status, "pendente")

    def test_quitar_receber_sem_categoria(self):
        from financeiro.models import Caixa
        Caixa.objects.create(nome="Caixa Principal")
        titulo = FinanceiroReceber.objects.create(
            data_lancamento=date.today(), data_vencimento=date.today(), cliente=self.contato,
            descricao="Receita", valor=Decimal("10.00"), origem="MANUAL",
        )
        resp = self.client.post(reverse("financeiro:titulo_confirmar_quitacao", args=["R", titulo.id]))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(CaixaMovimento.objects.get().referencia_tipo, "R")

    def test_detalhe_conta_da_compra(self):
        from comercial.models import Compra
        compra = Compra.objects.create(fornecedor=self.contato, data=date.today(), numero_nota="1")
        for i in range(2):
            conta = FinanceiroPagar.objects.create(
                data_lancamento=date.today(), data_vencimento=date.today(), contato=self.contato,
                descricao=f"Parcela {i}", valor=Decimal("10.00"), categoria=self.categoria,
                origem="COMPRA", compra=compra,
            )
        resp = self.client.get(reverse("financeiro:conta_detalhe", args=[conta.id]))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.context["parcelas"]), 2)


class TelasFinanceiroTests(TestCase):
    setUp = TituloTests.setUp
    titulo_pagar = TituloTests.titulo_pagar

    def test_lancamentos_orientam_o_que_lancar(self):
        html = self.client.get(reverse("financeiro:lancamento_list")).content.decode()
        self.assertIn("Lance aqui só o que não vem do Comercial", html)
        self.assertIn("Compras de mercadorias para revenda:</strong> Comercial → Compras", html)
        html = self.client.get(reverse("financeiro:lancamento_create")).content.decode()
        self.assertIn("despesas e receitas avulsas", html)

    def test_novo_lancamento_tem_modal_de_novo_contato(self):
        html = self.client.get(reverse("financeiro:lancamento_create")).content.decode()
        self.assertIn('id="modalNovoContato"', html)
        self.assertIn(reverse("cadastros:contato_create_ajax"), html)
        self.assertIn('name="aceitar_existente" value="qualquer"', html)

    def test_painel_financeiro_abre(self):
        FinanceiroReceber.objects.create(
            data_lancamento=date.today(), data_vencimento=date.today(), cliente=self.contato,
            descricao="Receita", valor=Decimal("10.00"), origem="MANUAL",
        )
        # O dashboard antigo virou o bloco Financeiro do Painel
        self.assertRedirects(self.client.get(reverse("financeiro:dashboard")), reverse("relatorios:painel"))
        resp = self.client.get(reverse("relatorios:painel") + "?atualizar=1")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.context["financeiro"]["proximos"]), 1)

    def test_tela_de_pagar_titulo_abre(self):
        titulo = self.titulo_pagar()
        resp = self.client.get(reverse("financeiro:pagar_titulo", args=[titulo.id]))
        self.assertEqual(resp.status_code, 200)

    def test_tela_de_excluir_titulo_manual_abre(self):
        titulo = self.titulo_pagar()
        resp = self.client.get(reverse("financeiro:pagar_delete", args=[titulo.id]))
        self.assertContains(resp, "Conta")

    def test_caixa_aberto_fechar_sangria_e_reforco(self):
        from financeiro.models import Caixa, CaixaFechamento
        caixa = Caixa.objects.create(nome="Caixa Principal", saldo_inicial=Decimal("100.00"))
        self.client.post(reverse("financeiro:caixa_abrir", args=[caixa.id]), {"valor_abertura": "100"})
        self.assertEqual(self.client.get(reverse("financeiro:caixa_detalhe", args=[caixa.id])).status_code, 200)

        self.client.post(reverse("financeiro:caixa_reforco", args=[caixa.id]), {"valor": "50"})
        self.client.post(reverse("financeiro:caixa_sangria", args=[caixa.id]), {"valor": "30"})
        self.client.post(reverse("financeiro:caixa_sangria", args=[caixa.id]), {"valor": ""})
        self.client.post(reverse("financeiro:caixa_sangria", args=[caixa.id]), {"valor": "-5"})
        self.assertEqual(caixa.saldo_atual(), Decimal("120.00"))

        self.assertEqual(self.client.get(reverse("financeiro:caixa_fechar", args=[caixa.id])).status_code, 200)
        self.client.post(reverse("financeiro:caixa_fechar", args=[caixa.id]), {"valor_fechamento": "119.90"})
        self.assertEqual(CaixaFechamento.objects.get().diferenca, Decimal("-0.10"))

    def test_nova_e_editar_conta_a_receber_abrem(self):
        self.assertEqual(self.client.get(reverse("financeiro:receber_create")).status_code, 200)
        titulo = FinanceiroReceber.objects.create(
            data_lancamento=date.today(), data_vencimento=date.today(), cliente=self.contato,
            descricao="Receita", valor=Decimal("10.00"), origem="MANUAL",
        )
        self.assertEqual(self.client.get(reverse("financeiro:receber_update", args=[titulo.id])).status_code, 200)


class FluxoFinanceiroTests(TestCase):
    setUp_base = TituloTests.setUp
    titulo_pagar = TituloTests.titulo_pagar

    def setUp(self):
        from financeiro.models import Caixa
        self.setUp_base()
        self.caixa = Caixa.objects.create(nome="Caixa Principal", saldo_inicial=Decimal("100.00"))
        self.receita = FinanceiroCategoria.objects.create(nome="Receitas", tipo="R")

    def titulo_receber(self, origem="MANUAL"):
        return FinanceiroReceber.objects.create(
            data_lancamento=date.today(), data_vencimento=date.today(), cliente=self.contato,
            descricao="Receita", valor=Decimal("10.00"), origem=origem,
        )

    def test_as_duas_telas_de_quitacao_ligam_o_movimento_ao_titulo(self):
        a, b = self.titulo_pagar(), self.titulo_pagar()
        self.client.post(reverse("financeiro:pagar_titulo", args=[a.id]), {"data_pagamento": "2026-03-10"})
        self.client.post(reverse("financeiro:titulo_confirmar_quitacao", args=["D", b.id]))
        a.refresh_from_db(); b.refresh_from_db()
        self.assertEqual(a.caixa_movimento.data, date(2026, 3, 10))
        self.assertEqual(a.data_pagamento, date(2026, 3, 10))
        self.assertEqual(b.caixa_movimento.caixa, self.caixa)
        self.assertEqual(self.caixa.saldo_atual(), Decimal("40.00"))

    def test_pagar_sem_saldo_e_recusado(self):
        titulo = self.titulo_pagar()
        titulo.valor = Decimal("500.00"); titulo.save()
        self.client.post(reverse("financeiro:pagar_titulo", args=[titulo.id]))
        titulo.refresh_from_db()
        self.assertEqual(titulo.status, "pendente")
        self.assertFalse(CaixaMovimento.objects.exists())

    def test_estorno_da_quitacao_volta_o_saldo_e_o_titulo(self):
        titulo = self.titulo_receber()
        self.client.post(reverse("financeiro:titulo_confirmar_quitacao", args=["R", titulo.id]))
        self.assertEqual(self.caixa.saldo_atual(), Decimal("110.00"))
        self.assertEqual(self.client.get(reverse("financeiro:titulo_estornar_quitacao", args=["R", titulo.id])).status_code, 200)
        self.client.post(reverse("financeiro:titulo_estornar_quitacao", args=["R", titulo.id]))
        titulo.refresh_from_db()
        self.assertEqual(titulo.status, "pendente")
        self.assertEqual(titulo.valor_pago, Decimal("0.00"))
        self.assertIsNone(titulo.caixa_movimento)
        self.assertEqual(self.caixa.saldo_atual(), Decimal("100.00"))
        self.assertEqual(CaixaMovimento.objects.count(), 2)

    def test_titulo_pago_nao_e_editado_nem_excluido(self):
        pagar, receber = self.titulo_pagar(), self.titulo_receber()
        self.client.post(reverse("financeiro:pagar_titulo", args=[pagar.id]))
        self.client.post(reverse("financeiro:titulo_confirmar_quitacao", args=["R", receber.id]))

        self.client.post(reverse("financeiro:pagar_update", args=[pagar.id]), {"valor": "999"})
        self.client.post(reverse("financeiro:pagar_delete", args=[pagar.id]))
        self.client.post(reverse("financeiro:receber_update", args=[receber.id]), {"valor": "999"})
        self.client.post(reverse("financeiro:receber_delete", args=[receber.id]))

        pagar.refresh_from_db(); receber.refresh_from_db()
        self.assertEqual((pagar.valor, receber.valor), (Decimal("30.00"), Decimal("10.00")))

    def test_conta_a_receber_de_venda_nao_e_excluida(self):
        titulo = self.titulo_receber(origem="VENDA")
        self.client.post(reverse("financeiro:receber_delete", args=[titulo.id]))
        self.assertTrue(FinanceiroReceber.objects.filter(id=titulo.id).exists())
        # e só o vencimento pode ser alterado
        resp = self.client.get(reverse("financeiro:receber_update", args=[titulo.id]))
        self.assertEqual(list(resp.context["form"].fields), ["data_vencimento"])

    def dados_lancamento(self, categoria, valor="20.00"):
        return {"data": "2026-03-01", "contato": self.contato.id, "descricao": "Luz",
                "valor": valor, "categoria": categoria.id, "observacao": ""}

    def test_lancamento_cria_troca_e_exclui_o_titulo(self):
        from financeiro.models import FinanceiroLancamento
        self.client.post(reverse("financeiro:lancamento_create"), self.dados_lancamento(self.categoria))
        lanc = FinanceiroLancamento.objects.get()
        self.assertEqual(FinanceiroPagar.objects.get().valor, Decimal("20.00"))

        # Trocar despesa por receita troca o título
        self.client.post(reverse("financeiro:lancamento_update", args=[lanc.id]), self.dados_lancamento(self.receita))
        self.assertFalse(FinanceiroPagar.objects.exists())
        self.assertEqual(FinanceiroReceber.objects.get().cliente, self.contato)

        self.client.post(reverse("financeiro:lancamento_delete", args=[lanc.id]))
        self.assertFalse(FinanceiroLancamento.objects.exists())
        self.assertFalse(FinanceiroReceber.objects.exists())

    def test_lancamento_com_titulo_pago_nao_e_alterado(self):
        from financeiro.models import FinanceiroLancamento
        self.client.post(reverse("financeiro:lancamento_create"), self.dados_lancamento(self.categoria))
        lanc = FinanceiroLancamento.objects.get()
        self.client.post(reverse("financeiro:pagar_titulo", args=[FinanceiroPagar.objects.get().id]), {"confirmar_atraso": "1"})

        self.client.post(reverse("financeiro:lancamento_update", args=[lanc.id]), self.dados_lancamento(self.categoria, "99"))
        self.client.post(reverse("financeiro:lancamento_delete", args=[lanc.id]))
        lanc.refresh_from_db()
        self.assertEqual(lanc.valor, Decimal("20.00"))
        self.assertEqual(FinanceiroPagar.objects.get().valor, Decimal("20.00"))

    def test_caixa_nao_abre_duas_vezes(self):
        from financeiro.models import CaixaAbertura
        url = reverse("financeiro:caixa_abrir", args=[self.caixa.id])
        self.client.post(url, {"valor_abertura": "100"})
        self.client.post(url, {"valor_abertura": "100"})
        self.assertEqual(CaixaAbertura.objects.count(), 1)

    def test_movimento_manual_fica_no_caixa(self):
        resp = self.client.post(reverse("financeiro:caixa_create"), {
            "caixa": self.caixa.id, "data": "2026-03-01", "descricao": "Troco", "tipo": "E", "valor": "5.00",
        })
        self.assertRedirects(resp, reverse("financeiro:caixa_detalhe", args=[self.caixa.id]))
        mov = CaixaMovimento.objects.get()
        self.assertEqual((mov.caixa, mov.origem), (self.caixa, "MANUAL"))
        self.client.post(reverse("financeiro:caixa_create"), {
            "caixa": self.caixa.id, "data": "2026-03-01", "descricao": "Negativo", "tipo": "E", "valor": "-5",
        })
        self.assertEqual(CaixaMovimento.objects.count(), 1)

    def test_painel_e_historico_usam_o_saldo_do_caixa(self):
        self.client.post(reverse("financeiro:caixa_reforco", args=[self.caixa.id]), {"valor": "50"})
        painel = self.client.get(reverse("relatorios:painel") + "?atualizar=1")
        historico = self.client.get(reverse("financeiro:caixa_historico"))
        self.assertEqual(painel.context["financeiro"]["saldo"], Decimal("150.00"))
        self.assertEqual(historico.context["saldo_atual"], Decimal("150.00"))

    def test_grafico_tem_seis_meses_seguidos(self):
        from unittest import mock
        with mock.patch("relatorios.views.painel.timezone.localdate", return_value=date(2026, 3, 31)):
            resp = self.client.get(reverse("relatorios:painel") + "?atualizar=1")
        self.assertEqual(resp.context["financeiro"]["grafico"]["rotulos"],
                         ["out/25", "nov/25", "dez/25", "jan/26", "fev/26", "mar/26"])

    def test_totais_de_contas_a_pagar_separam_pago_e_aberto(self):
        pago, aberto = self.titulo_pagar(), self.titulo_pagar()
        self.client.post(reverse("financeiro:pagar_titulo", args=[pago.id]))
        resp = self.client.get(reverse("financeiro:contas_pagar_lista"))
        self.assertEqual(resp.context["aberto_avulsas"], Decimal("30.00"))
        self.assertEqual(resp.context["pago_avulsas"], Decimal("30.00"))
        resp = self.client.get(reverse("financeiro:contas_pagar_lista") + "?vencimento=hoje")
        self.assertEqual([t.id for t in resp.context["page_obj_avulsas"]], [aberto.id])

    def test_vincular_quitacoes_antigas(self):
        from django.core.management import call_command
        titulo = self.titulo_pagar()
        titulo.status, titulo.valor_pago, titulo.data_pagamento = "pago", titulo.valor, date.today()
        titulo.save()
        mov = CaixaMovimento.objects.create(caixa=self.caixa, data=date.today(), descricao="x", valor=titulo.valor,
                                            tipo="S", origem="PAGAMENTO", referencia_id=titulo.id, referencia_tipo="D")
        call_command("vincular_quitacoes", stdout=io.StringIO())
        titulo.refresh_from_db()
        self.assertIsNone(titulo.caixa_movimento)
        call_command("vincular_quitacoes", "--aplicar", stdout=io.StringIO())
        titulo.refresh_from_db()
        self.assertEqual(titulo.caixa_movimento, mov)


class QuitacaoAcrescimosTests(TestCase):
    setUp = FluxoFinanceiroTests.setUp
    setUp_base = TituloTests.setUp
    titulo_pagar = TituloTests.titulo_pagar
    titulo_receber = FluxoFinanceiroTests.titulo_receber

    def quitar(self, tipo, titulo, **campos):
        dados = {"data_pagamento": "2026-03-10", **campos}
        return self.client.post(reverse("financeiro:titulo_confirmar_quitacao", args=[tipo, titulo.id]), dados)

    def test_juros_multa_e_desconto_entram_no_caixa(self):
        titulo = self.titulo_pagar()
        self.quitar("D", titulo, valor_quitado="30.00", valor_juros="1,50", valor_multa="0.60", valor_desconto="2.10")
        titulo.refresh_from_db()
        self.assertEqual(titulo.status, "pago")
        self.assertEqual(titulo.valor_pago, Decimal("30.00"))
        self.assertEqual(titulo.caixa_movimento.valor, Decimal("30.00"))
        self.assertEqual(titulo.total_quitado(), Decimal("30.00"))
        self.assertEqual((titulo.valor_juros, titulo.valor_multa, titulo.valor_desconto),
                         (Decimal("1.50"), Decimal("0.60"), Decimal("2.10")))

        receber = self.titulo_receber()
        self.quitar("R", receber, valor_juros="2.00")
        receber.refresh_from_db()
        self.assertEqual(receber.caixa_movimento.valor, Decimal("12.00"))
        self.assertEqual(self.caixa.saldo_atual(), Decimal("82.00"))

    def test_pagamento_parcial_deixa_o_saldo_em_aberto(self):
        titulo = self.titulo_pagar()
        self.client.post(reverse("financeiro:pagar_titulo", args=[titulo.id]), {"valor_quitado": "10.00"})
        titulo.refresh_from_db()
        saldo = FinanceiroPagar.objects.exclude(id=titulo.id).get()
        self.assertEqual((titulo.valor, titulo.status), (Decimal("10.00"), "pago"))
        self.assertEqual((saldo.valor, saldo.status, saldo.descricao), (Decimal("20.00"), "pendente", "Conta (saldo)"))
        self.assertEqual(saldo.data_vencimento, titulo.data_vencimento)

        # Quitar o saldo em duas vezes não repete "(saldo)"
        self.quitar("D", saldo, valor_quitado="5.00")
        self.assertEqual(FinanceiroPagar.objects.filter(status="pendente").get().descricao, "Conta (saldo)")
        self.assertEqual(sum(t.valor for t in FinanceiroPagar.objects.all()), Decimal("30.00"))

    def test_valores_invalidos_sao_recusados(self):
        titulo = self.titulo_pagar()
        for campos in ({"valor_quitado": "31"}, {"valor_quitado": "0"}, {"valor_juros": "-1"},
                       {"valor_desconto": "30"}, {"valor_juros": "abc"}):
            self.quitar("D", titulo, **campos)
        titulo.refresh_from_db()
        self.assertEqual(titulo.status, "pendente")
        self.assertFalse(CaixaMovimento.objects.exists())
        self.assertEqual(FinanceiroPagar.objects.count(), 1)

    def test_estorno_devolve_o_total_com_juros(self):
        titulo = self.titulo_pagar()
        self.quitar("D", titulo, valor_juros="5.00")
        self.assertEqual(self.caixa.saldo_atual(), Decimal("65.00"))
        self.client.post(reverse("financeiro:titulo_estornar_quitacao", args=["D", titulo.id]))
        titulo.refresh_from_db()
        self.assertEqual(self.caixa.saldo_atual(), Decimal("100.00"))
        self.assertEqual((titulo.status, titulo.valor_juros), ("pendente", Decimal("0.00")))

    def test_telas_de_quitacao_mostram_os_campos(self):
        titulo = self.titulo_pagar()
        for url in (reverse("financeiro:pagar_titulo", args=[titulo.id]),
                    reverse("financeiro:titulo_confirmar_quitacao", args=["D", titulo.id])):
            self.assertContains(self.client.get(url), 'name="valor_juros"')


    def test_detalhe_mostra_a_quitacao_mesmo_sem_encargos(self):
        titulo = self.titulo_pagar()
        self.quitar("D", titulo)
        resp = self.client.get(reverse("financeiro:titulo_detalhe", args=["D", titulo.id]))
        self.assertContains(resp, "Quitação")
        self.assertContains(resp, "(+) Juros")
        self.assertContains(resp, "Total pago")

    def test_parcelas_da_compra_mostram_juros_e_total_pago(self):
        titulo = self.titulo_pagar()
        titulo.origem = "COMPRA"
        titulo.save()
        self.quitar("D", titulo, valor_juros="1.25", valor_multa="0.75")
        html = self.client.get(reverse("financeiro:conta_detalhe", args=[titulo.id])).content.decode()
        self.assertIn("Juros/Multa", html)
        self.assertIn("R$ 2,00", html)   # juros + multa
        self.assertIn("R$ 32,00", html)  # total pago


class CategoriaSugeridaTests(TestCase):
    setUp = FluxoFinanceiroTests.setUp
    setUp_base = TituloTests.setUp
    titulo_pagar = TituloTests.titulo_pagar

    def sugestao(self, tipo=""):
        return self.client.get(reverse("financeiro:api_categoria_sugerida", args=[self.contato.id]) + f"?tipo={tipo}").json()

    def test_sugere_a_categoria_padrao_do_contato(self):
        energia = FinanceiroCategoria.objects.create(nome="Energia elétrica", tipo="D")
        self.contato.categoria_padrao = energia
        self.contato.save()
        self.assertEqual(self.sugestao("D"), {"contato": "Fornecedor", "categoria_id": energia.id,
                                              "categoria": "Energia elétrica", "origem": "padrao"})
        # Categoria padrão de despesa não é sugerida para uma receita
        self.assertIsNone(self.sugestao("R")["categoria_id"])

    def test_sem_padrao_sugere_a_ultima_usada(self):
        from financeiro.models import FinanceiroLancamento
        FinanceiroLancamento.objects.create(data=date(2026, 1, 5), categoria=self.categoria, contato=self.contato,
                                            descricao="x", valor=Decimal("1"))
        self.assertEqual(self.sugestao()["categoria_id"], self.categoria.id)
        self.assertEqual(self.sugestao()["origem"], "historico")

    def test_formularios_trazem_a_sugestao(self):
        from financeiro.models import FinanceiroLancamento
        self.assertContains(self.client.get(reverse("financeiro:lancamento_create")), "aviso-categoria")
        self.assertContains(self.client.get(reverse("financeiro:receber_create")), "aviso-categoria")

    def test_reclassifica_titulo_pago_sem_mexer_no_caixa(self):
        from financeiro.models import FinanceiroLancamento
        energia = FinanceiroCategoria.objects.create(nome="Energia elétrica", tipo="D")
        self.client.post(reverse("financeiro:lancamento_create"), {
            "data": "2026-03-01", "contato": self.contato.id, "descricao": "Luz", "valor": "20.00",
            "categoria": self.categoria.id, "observacao": ""})
        titulo = FinanceiroPagar.objects.get()
        self.client.post(reverse("financeiro:pagar_titulo", args=[titulo.id]), {"confirmar_atraso": "1"})
        saldo = self.caixa.saldo_atual()

        url = reverse("financeiro:titulo_reclassificar", args=["D", titulo.id])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.post(url, {"categoria": energia.id})

        titulo.refresh_from_db()
        lanc = FinanceiroLancamento.objects.get()
        self.assertEqual((titulo.categoria, lanc.categoria, titulo.status), (energia, energia, "pago"))
        self.assertIn('de "Despesas" para "Energia elétrica"', titulo.observacao)
        self.assertIn("teste", lanc.observacao)
        self.assertEqual(self.caixa.saldo_atual(), saldo)

    def test_reclassificar_recusa_categoria_de_outro_tipo(self):
        titulo = self.titulo_pagar()
        self.client.post(reverse("financeiro:titulo_reclassificar", args=["D", titulo.id]), {"categoria": self.receita.id})
        titulo.refresh_from_db()
        self.assertEqual(titulo.categoria, self.categoria)


class SaldoNaQuitacaoTests(TestCase):
    setUp = FluxoFinanceiroTests.setUp
    setUp_base = TituloTests.setUp
    titulo_pagar = TituloTests.titulo_pagar

    def movimento(self, dia, tipo, valor):
        return CaixaMovimento.objects.create(caixa=self.caixa, data=dia, descricao="x", tipo=tipo,
                                             valor=Decimal(valor), origem="MANUAL")

    def pagar(self, titulo, dia):
        return self.client.post(reverse("financeiro:pagar_titulo", args=[titulo.id]),
                                {"data_pagamento": dia.isoformat()}, follow=True)

    def test_saldo_disponivel_e_o_menor_saldo_a_partir_da_data(self):
        from financeiro.services import saldo_disponivel
        self.movimento(date(2026, 3, 1), "E", "50.00")   # 150
        self.movimento(date(2026, 3, 5), "S", "120.00")  # 30
        self.movimento(date(2026, 3, 9), "E", "200.00")  # 230
        self.assertEqual(saldo_disponivel(self.caixa, date(2026, 2, 1)), Decimal("30.00"))
        self.assertEqual(saldo_disponivel(self.caixa, date(2026, 3, 1)), Decimal("30.00"))
        self.assertEqual(saldo_disponivel(self.caixa, date(2026, 3, 9)), Decimal("230.00"))
        self.assertEqual(saldo_disponivel(self.caixa, date(2026, 4, 1)), Decimal("230.00"))

    def test_pagamento_retroativo_nao_pode_deixar_dia_seguinte_negativo(self):
        self.movimento(date(2026, 3, 5), "S", "90.00")  # sobra 10 a partir de 05/03
        titulo = self.titulo_pagar()  # R$ 30
        resp = self.pagar(titulo, date(2026, 3, 1))
        titulo.refresh_from_db()
        self.assertEqual(titulo.status, "pendente")
        self.assertContains(resp, "Saldo insuficiente")
        self.assertContains(resp, "R$ 10.00")

    def test_pagamento_na_data_com_saldo_passa_mesmo_com_dia_antigo_negativo(self):
        self.movimento(date(2026, 1, 10), "S", "300.00")  # -200 em janeiro
        self.movimento(date(2026, 2, 1), "E", "500.00")   # 300 depois
        titulo = self.titulo_pagar()
        self.pagar(titulo, date(2026, 3, 1))
        titulo.refresh_from_db()
        self.assertEqual(titulo.status, "pago")

    def test_tela_de_pagamento_mostra_saldo_disponivel(self):
        titulo = self.titulo_pagar()
        for url in (reverse("financeiro:pagar_titulo", args=[titulo.id]),
                    reverse("financeiro:titulo_confirmar_quitacao", args=["D", titulo.id])):
            resp = self.client.get(url)
            self.assertContains(resp, "Saldo disponível hoje no Caixa Principal")
            self.assertContains(resp, "R$ 100,00")

    def test_recebimento_nao_mostra_nem_exige_saldo(self):
        receber = FinanceiroReceber.objects.create(
            data_lancamento=date.today(), data_vencimento=date.today(), cliente=self.contato,
            descricao="Receita", valor=Decimal("500.00"), origem="MANUAL",
        )
        resp = self.client.get(reverse("financeiro:titulo_confirmar_quitacao", args=["R", receber.id]))
        self.assertNotContains(resp, "Saldo disponível")
        self.client.post(reverse("financeiro:titulo_confirmar_quitacao", args=["R", receber.id]))
        receber.refresh_from_db()
        self.assertEqual(receber.status, "pago")

    def test_sangria_sem_saldo_e_recusada(self):
        resp = self.client.post(reverse("financeiro:caixa_sangria", args=[self.caixa.id]), {"valor": "150"}, follow=True)
        self.assertContains(resp, "Saldo insuficiente")
        self.assertEqual(self.caixa.saldo_atual(), Decimal("100.00"))
        self.client.post(reverse("financeiro:caixa_sangria", args=[self.caixa.id]), {"valor": "100"})
        self.assertEqual(self.caixa.saldo_atual(), Decimal("0.00"))


class QuitacaoEmAtrasoTests(TestCase):
    setUp = FluxoFinanceiroTests.setUp
    setUp_base = TituloTests.setUp
    titulo_pagar = TituloTests.titulo_pagar
    titulo_receber = FluxoFinanceiroTests.titulo_receber

    def vencido(self, titulo):
        titulo.data_vencimento = date(2026, 3, 1); titulo.save()
        return titulo

    def quitar(self, titulo, **campos):
        dados = {"data_pagamento": "2026-03-11", **campos}
        return self.client.post(reverse("financeiro:titulo_confirmar_quitacao", args=[titulo.tipo, titulo.id]),
                                dados, follow=True)

    def test_vencido_sem_encargos_exige_confirmacao(self):
        titulo = self.vencido(self.titulo_pagar())
        resp = self.quitar(titulo)
        titulo.refresh_from_db()
        self.assertEqual(titulo.status, "pendente")
        self.assertContains(resp, "vencido há 10 dia(s)")

    def test_confirmacao_fica_registrada_com_o_usuario(self):
        titulo = self.vencido(self.titulo_receber())
        self.quitar(titulo, confirmar_atraso="1")
        titulo.refresh_from_db()
        self.assertEqual(titulo.status, "pago")
        self.assertIn("teste: confirmou a quitação em 11/03/2026, 10 dia(s) após o vencimento", titulo.observacao)
        self.assertIn("sem juros e sem multa", titulo.observacao)

    def test_com_juros_nao_pede_confirmacao(self):
        titulo = self.vencido(self.titulo_pagar())
        self.quitar(titulo, valor_juros="1.00")
        titulo.refresh_from_db()
        self.assertEqual(titulo.status, "pago")
        self.assertNotIn("confirmou", titulo.observacao)

    def test_em_dia_nao_pede_confirmacao(self):
        titulo = self.titulo_pagar()
        self.quitar(titulo, data_pagamento=titulo.data_vencimento.isoformat())
        titulo.refresh_from_db()
        self.assertEqual(titulo.status, "pago")

    def test_tela_mostra_aviso_de_vencido(self):
        titulo = self.vencido(self.titulo_pagar())
        resp = self.client.get(reverse("financeiro:pagar_titulo", args=[titulo.id]))
        self.assertContains(resp, "Título vencido")
        self.assertContains(resp, 'name="confirmar_atraso"')


# Categorias de uso exclusivo do Comercial ficam fora dos formulários manuais do Financeiro
class CategoriaUsoComercialTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_superuser("teste", password="teste")
        self.client.force_login(user)
        self.contato = Contato.objects.create(nome="Fornecedor", tipo="FORNECEDOR")
        self.livre = FinanceiroCategoria.objects.create(nome="Energia", tipo="D")
        self.compras = FinanceiroCategoria.objects.create(nome="Compras", tipo="D", uso_comercial=True)
        self.vendas = FinanceiroCategoria.objects.create(nome="Receita de Vendas", tipo="R", uso_comercial=True)

    def opcoes(self, form):
        return set(form.fields["categoria"].queryset)

    def test_novo_lancamento_esconde_categorias_do_comercial(self):
        resp = self.client.get(reverse("financeiro:lancamento_create"))
        self.assertEqual(resp.status_code, 200)
        opcoes = self.opcoes(resp.context["form"])
        self.assertIn(self.livre, opcoes)
        self.assertNotIn(self.compras, opcoes)
        self.assertNotIn(self.vendas, opcoes)

    def test_post_com_categoria_do_comercial_e_recusado(self):
        from financeiro.models import FinanceiroLancamento
        resp = self.client.post(reverse("financeiro:lancamento_create"), {
            "data": date.today().strftime("%d/%m/%Y"), "contato": self.contato.id, "descricao": "Teste",
            "valor": "10.00", "categoria": self.vendas.id,
        })
        self.assertEqual(resp.status_code, 200)
        self.assertIn("categoria", resp.context["form"].errors)
        self.assertFalse(FinanceiroLancamento.objects.exists())

    def test_contas_manuais_escondem_categorias_do_comercial(self):
        from financeiro.forms import FinanceiroPagarForm, FinanceiroReceberForm
        self.assertNotIn(self.compras, self.opcoes(FinanceiroPagarForm()))
        self.assertNotIn(self.vendas, self.opcoes(FinanceiroReceberForm()))
        self.assertIn(self.livre, self.opcoes(FinanceiroPagarForm()))

    def test_editar_registro_antigo_mantem_a_categoria_atual(self):
        from financeiro.forms import LancamentoForm
        from financeiro.models import FinanceiroLancamento
        lanc = FinanceiroLancamento(data=date.today(), categoria=self.compras, descricao="Antigo",
                                    valor=Decimal("5.00"), contato=self.contato)
        lanc.save()
        opcoes = self.opcoes(LancamentoForm(instance=lanc))
        self.assertIn(self.compras, opcoes)
        self.assertNotIn(self.vendas, opcoes)

    def test_sugestao_ignora_categoria_do_comercial(self):
        from financeiro.services import categoria_sugerida
        self.contato.categoria_padrao = self.compras
        self.contato.save()
        self.assertEqual(categoria_sugerida(self.contato, "D"), (None, None))

    def test_do_comercial_cria_marcada(self):
        nova = FinanceiroCategoria.do_comercial("Devoluções de vendas", "D")
        self.assertTrue(nova.uso_comercial)
        self.assertEqual(FinanceiroCategoria.do_comercial("Compras", "D"), self.compras)

    def test_lista_e_formulario_de_categoria_mostram_a_marcacao(self):
        resp = self.client.get(reverse("financeiro:categoria_list"))
        self.assertContains(resp, "Comercial")
        resp = self.client.get(reverse("financeiro:categoria_update", args=[self.compras.id]))
        self.assertIn("uso_comercial", resp.context["form"].fields)

    def test_migracao_marca_cmv_e_deixa_csp_livre(self):
        import importlib
        from django.apps import apps as django_apps
        migracao = importlib.import_module("financeiro.migrations.0028_cmv_uso_comercial")
        cmv = FinanceiroCategoria.objects.create(nome="CMV", tipo="D", grupo_dre="CUSTOS")
        csp = FinanceiroCategoria.objects.create(nome="CSP", tipo="D", grupo_dre="CUSTOS")
        migracao.marcar_cmv(django_apps, None)
        cmv.refresh_from_db()
        csp.refresh_from_db()
        self.assertTrue(cmv.uso_comercial)
        self.assertFalse(csp.uso_comercial)
