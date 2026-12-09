from datetime import date

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from contabil.models import ConfiguracaoContabil, ContaContabil
from contabil.plano_padrao import PLANO_PADRAO, codigo_sugerido
from financeiro.models import FinanceiroCategoria


def conta(codigo):
    return ContaContabil.objects.get(codigo=codigo)


class PlanoPadraoTests(TestCase):
    # O plano é carregado pela migração contabil 0002

    def test_plano_carregado(self):
        self.assertEqual(ContaContabil.objects.count(), len(PLANO_PADRAO))
        self.assertEqual(conta("1.1.01.001").nome, "Caixa")
        self.assertEqual(conta("2.1.01.001").natureza, "PASSIVO")
        self.assertEqual(conta("5.1.01.001").natureza, "CUSTO")

    def test_estrutura_consistente(self):
        for c in ContaContabil.objects.select_related("conta_mae"):
            if c.nivel == 1:
                self.assertIsNone(c.conta_mae, c)
                continue
            self.assertIsNotNone(c.conta_mae, c)
            self.assertEqual(c.conta_mae.tipo, "S", c)
            self.assertEqual(c.conta_mae.natureza, c.natureza, c)
            self.assertTrue(c.codigo.startswith(c.conta_mae.codigo + "."), c)
            c.full_clean()  # todas passam na validação da tela

    def test_toda_sintetica_tem_analitica_abaixo(self):
        for s in ContaContabil.objects.filter(tipo="S"):
            self.assertTrue(s.descendentes().filter(tipo="A").exists(), s)

    def test_data_inicio(self):
        self.assertEqual(ConfiguracaoContabil.atual().data_inicio, date(2026, 4, 1))

    def test_saldo_normal(self):
        self.assertEqual(conta("1.1.01.001").saldo_normal, "D")
        self.assertEqual(conta("2.1.01.001").saldo_normal, "C")
        self.assertEqual(conta("1.2.01.090").saldo_normal, "C")  # (-) depreciação acumulada
        self.assertEqual(conta("4.2.01.001").saldo_normal, "D")  # (-) devoluções de vendas


class SugestaoDeContaTests(TestCase):
    def test_categorias_atuais(self):
        casos = {
            ("Compras", "D", None): "1.1.03.001",
            ("CMV", "D", "CUSTOS"): "5.1.01.001",
            ("CSP", "D", "CUSTOS"): "5.1.01.002",
            ("Alugueis de Patrimônios", "R", "RECEITA_PATRIMONIAL"): "4.3.02.001",
            ("Aluguel de terceiros", "D", "DESPESA_ADM"): "6.1.01.004",
            ("Vendas de Produtos", "R", "RECEITA_BRUTA"): "4.1.01.001",
            ("Venda de servicos", "R", "RECEITA_BRUTA"): "4.1.01.002",
            ("ICMS a Recolher", "D", "ICMS"): "4.2.01.003",
            ("IRPJ_CSSL", "D", "IRPJ_CSLL"): "6.3.01.001",
            ("PIS_COFINS", "D", "PIS_COFINS"): "4.2.01.004",
            ("Salários administrativos", "D", "DESPESA_ADM"): "6.1.01.001",
            ("Água", "D", "DESPESA_GERAIS"): "6.1.01.006",
            ("Juros Recebidos", "R", "RECEITAS_FINANCEIRAS"): "4.3.01.001",
            ("Multas Pagas", "D", "DESPESAS_FINANCEIRAS"): "6.2.01.001",
        }
        for (nome, tipo, grupo), esperado in casos.items():
            self.assertEqual(codigo_sugerido(nome, tipo, grupo), esperado, nome)

    def test_palavra_inteira(self):
        # "iss" não pode casar com "Comissões"
        self.assertEqual(codigo_sugerido("Comissões de vendedores", "D", "DESPESA_VENDAS"), "6.1.02.001")

    def test_sem_pista_usa_grupo_e_tipo(self):
        self.assertEqual(codigo_sugerido("Xpto", "D", "DESPESA_GERAIS"), "6.1.01.099")
        self.assertEqual(codigo_sugerido("Xpto", "R", None), "4.3.02.002")

    def test_sugestao_aponta_para_conta_analitica(self):
        from contabil.plano_padrao import SUGESTAO_POR_GRUPO_DRE, SUGESTAO_POR_NOME, SUGESTAO_POR_TIPO
        codigos = {c for _, c in SUGESTAO_POR_NOME} | set(SUGESTAO_POR_GRUPO_DRE.values()) | set(SUGESTAO_POR_TIPO.values())
        for codigo in codigos:
            self.assertEqual(conta(codigo).tipo, "A", codigo)


class ValidacaoContaTests(TestCase):
    def nova(self, **dados):
        c = ContaContabil(**dados)
        c.full_clean()
        return c

    def test_herda_natureza_da_mae(self):
        c = self.nova(codigo="6.1.01.012", nome="Seguros", tipo="A", conta_mae=conta("6.1.01"), natureza="ATIVO")
        self.assertEqual(c.natureza, "DESPESA")

    def test_codigo_fora_da_mae(self):
        with self.assertRaises(ValidationError) as erro:
            self.nova(codigo="6.2.01.012", nome="X", tipo="A", conta_mae=conta("6.1.01"))
        self.assertIn("codigo", erro.exception.message_dict)

    def test_codigo_pulando_nivel(self):
        with self.assertRaises(ValidationError):
            self.nova(codigo="6.1.01.012.1", nome="X", tipo="A", conta_mae=conta("6.1.01"))

    def test_mae_analitica_recusada(self):
        with self.assertRaises(ValidationError) as erro:
            self.nova(codigo="1.1.01.001.1", nome="X", tipo="A", conta_mae=conta("1.1.01.001"))
        self.assertIn("conta_mae", erro.exception.message_dict)

    def test_codigo_invalido(self):
        with self.assertRaises(ValidationError):
            self.nova(codigo="6.1.a", nome="X", tipo="A", conta_mae=conta("6.1"))

    def test_sintetica_com_filhas_nao_vira_analitica(self):
        c = conta("1.1.01")
        c.tipo = "A"
        with self.assertRaises(ValidationError):
            c.full_clean()

    def test_analitica_com_categoria_nao_vira_sintetica(self):
        FinanceiroCategoria.objects.create(nome="Seguro", tipo="D", conta_contabil=conta("6.1.01.099"))
        c = conta("6.1.01.099")
        c.tipo = "S"
        with self.assertRaises(ValidationError):
            c.full_clean()

    def test_proximo_codigo(self):
        self.assertEqual(ContaContabil.proximo_codigo(conta("6.1.01")), "6.1.01.100")  # depois do .099
        self.assertEqual(ContaContabil.proximo_codigo(conta("6.1.02")), "6.1.02.005")
        self.assertEqual(ContaContabil.proximo_codigo(conta("6.1")), "6.1.04")
        self.assertEqual(ContaContabil.proximo_codigo(None), "7")


class TelasPlanoDeContasTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser("admin", password="x")
        self.client.force_login(self.admin)

    def test_lista(self):
        resp = self.client.get(reverse("contabil:plano_contas"))
        self.assertContains(resp, "1.1.01.001")
        self.assertContains(resp, "Estoque de mercadorias")
        self.assertContains(resp, "01/04/2026")

    def test_criar_subconta(self):
        mae = conta("6.1.01")
        resp = self.client.get(reverse("contabil:conta_criar") + f"?mae={mae.pk}")
        self.assertContains(resp, 'value="6.1.01.100"')
        resp = self.client.post(reverse("contabil:conta_criar"), {
            "conta_mae": mae.pk, "codigo": "6.1.01.012", "nome": "Seguros", "tipo": "A", "natureza": "",
        })
        self.assertEqual(resp.status_code, 302)
        nova = conta("6.1.01.012")
        self.assertEqual(nova.natureza, "DESPESA")
        self.assertTrue(nova.ativa)

    def test_criar_com_codigo_errado(self):
        resp = self.client.post(reverse("contabil:conta_criar"), {
            "conta_mae": conta("6.1.01").pk, "codigo": "6.2.01.012", "nome": "Seguros", "tipo": "A",
        })
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "um nível abaixo da conta mãe")
        self.assertFalse(ContaContabil.objects.filter(codigo="6.2.01.012").exists())

    def test_renomear(self):
        c = conta("6.1.01.004")
        resp = self.client.post(reverse("contabil:conta_editar", args=[c.pk]), {
            "conta_mae": c.conta_mae_id, "codigo": c.codigo, "nome": "Aluguel do imóvel", "tipo": "A",
        })
        self.assertEqual(resp.status_code, 302)
        c.refresh_from_db()
        self.assertEqual(c.nome, "Aluguel do imóvel")
        self.assertEqual(c.conta_mae.codigo, "6.1.01")

    def test_inativar_leva_as_de_baixo_e_reativar_exige_mae_ativa(self):
        grupo = conta("6.1.02")
        self.client.post(reverse("contabil:conta_inativar", args=[grupo.pk]))
        self.assertFalse(conta("6.1.02").ativa)
        self.assertFalse(conta("6.1.02.003").ativa)

        filha = conta("6.1.02.003")
        self.client.post(reverse("contabil:conta_inativar", args=[filha.pk]))
        self.assertFalse(conta("6.1.02.003").ativa)  # mãe ainda inativa

        self.client.post(reverse("contabil:conta_inativar", args=[grupo.pk]))
        self.client.post(reverse("contabil:conta_inativar", args=[filha.pk]))
        self.assertTrue(conta("6.1.02").ativa)
        self.assertTrue(conta("6.1.02.003").ativa)

    def test_nao_exclui_conta_com_filhas_ou_categoria(self):
        sintetica = conta("1.1.01")
        resp = self.client.post(reverse("contabil:conta_excluir", args=[sintetica.pk]))
        self.assertContains(resp, "não pode ser excluída")
        self.assertTrue(ContaContabil.objects.filter(pk=sintetica.pk).exists())

        ligada = conta("6.1.01.099")
        FinanceiroCategoria.objects.create(nome="Diversas", tipo="D", conta_contabil=ligada)
        resp = self.client.post(reverse("contabil:conta_excluir", args=[ligada.pk]))
        self.assertContains(resp, "categoria")
        self.assertTrue(ContaContabil.objects.filter(pk=ligada.pk).exists())

    def test_exclui_conta_livre(self):
        livre = conta("6.1.02.004")
        resp = self.client.post(reverse("contabil:conta_excluir", args=[livre.pk]))
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(ContaContabil.objects.filter(pk=livre.pk).exists())

    def test_vinculo_categorias(self):
        cat = FinanceiroCategoria.objects.create(nome="Seguro", tipo="D")
        resp = self.client.get(reverse("contabil:vinculo_categorias"))
        self.assertContains(resp, "Seguro")
        self.assertContains(resp, "6.1.01.099 Outras despesas administrativas")
        destino = conta("6.1.01.010")
        self.client.post(reverse("contabil:vinculo_categorias"), {f"conta_{cat.pk}": destino.pk})
        cat.refresh_from_db()
        self.assertEqual(cat.conta_contabil, destino)

    def test_vinculo_nao_aceita_conta_sintetica(self):
        cat = FinanceiroCategoria.objects.create(nome="Seguro", tipo="D")
        self.client.post(reverse("contabil:vinculo_categorias"), {f"conta_{cat.pk}": conta("6.1.01").pk})
        cat.refresh_from_db()
        self.assertIsNone(cat.conta_contabil)

    def test_configuracao(self):
        self.client.post(reverse("contabil:configuracao"), {"data_inicio": "2026-05-01"})
        self.assertEqual(ConfiguracaoContabil.atual().data_inicio, date(2026, 5, 1))
        self.assertEqual(ConfiguracaoContabil.objects.count(), 1)


class CategoriaFinanceiraComContaTests(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_superuser("admin", password="x"))

    def test_categoria_nova_sem_conta_recebe_sugestao(self):
        self.client.post(reverse("financeiro:categoria_create"), {
            "nome": "Tarifas bancárias", "tipo": "D", "grupo_dre": "DESPESAS_FINANCEIRAS", "conta_contabil": "",
        })
        cat = FinanceiroCategoria.objects.get(nome="Tarifas bancárias")
        self.assertEqual(cat.conta_contabil.codigo, "6.2.01.002")

    def test_categoria_com_conta_escolhida(self):
        escolhida = conta("6.1.01.010")
        self.client.post(reverse("financeiro:categoria_create"), {
            "nome": "Contador", "tipo": "D", "grupo_dre": "DESPESA_ADM", "conta_contabil": escolhida.pk,
        })
        self.assertEqual(FinanceiroCategoria.objects.get(nome="Contador").conta_contabil, escolhida)

    def test_lista_mostra_conta(self):
        FinanceiroCategoria.objects.create(nome="Energia", tipo="D", conta_contabil=conta("6.1.01.005"))
        resp = self.client.get(reverse("financeiro:categoria_list"))
        self.assertContains(resp, "6.1.01.005 Energia elétrica")


class PermissoesContabilTests(TestCase):
    def usuario(self, nome, grupo):
        user = get_user_model().objects.create_user(nome, password="x")
        user.groups.add(Group.objects.get(name=grupo))
        return user

    def test_administrador_edita(self):
        self.client.force_login(self.usuario("adm", "Administrador"))
        self.assertEqual(self.client.get(reverse("contabil:conta_criar")).status_code, 200)
        self.assertContains(self.client.get(reverse("home"), follow=True), "Contabilidade")

    def test_financeiro_nao_ve(self):
        self.client.force_login(self.usuario("fin", "Financeiro"))
        self.assertEqual(self.client.get(reverse("contabil:plano_contas")).status_code, 403)
        self.assertEqual(self.client.get(reverse("contabil:conta_criar")).status_code, 403)
        self.assertEqual(self.client.get(reverse("contabil:configuracao")).status_code, 403)
        self.assertNotContains(self.client.get(reverse("home"), follow=True), "Plano de contas")

    def test_gerente_nao_ve(self):
        self.client.force_login(self.usuario("ger", "Gerente"))
        self.assertEqual(self.client.get(reverse("contabil:balancete")).status_code, 403)

    def test_vendedor_nao_ve(self):
        self.client.force_login(self.usuario("vend", "Vendedor"))
        self.assertEqual(self.client.get(reverse("contabil:plano_contas")).status_code, 403)


# ===========================================================================
# Etapa 2: lançamentos, estorno, Diário, Razão e Balancete
# ===========================================================================
from decimal import Decimal  # noqa: E402

from contabil import relatorios  # noqa: E402
from contabil.forms import ler_valor  # noqa: E402
from contabil.models import LancamentoContabil, PartidaContabil  # noqa: E402
from contabil.services import Partida, estornar_lancamento, registrar_lancamento  # noqa: E402

D = Decimal


def lancar(data, historico, *linhas, **kw):
    # linhas: ("1.1.01.001", "D", "100.00")
    return registrar_lancamento(data, historico, [Partida(conta(c), t, D(v)) for c, t, v in linhas], **kw)


class RegistrarLancamentoTests(TestCase):
    def test_grava_lancamento_balanceado(self):
        l1 = lancar(date(2026, 4, 1), "Capital", ("1.1.01.001", "D", "5000"), ("3.1.01.001", "C", "5000"),
                    origem="ABERTURA")
        l2 = lancar(date(2026, 4, 2), "Compra", ("1.1.03.001", "D", "300"), ("1.1.01.001", "C", "100"),
                    ("2.1.01.001", "C", "200"))
        self.assertEqual((l1.numero, l2.numero), (1, 2))
        self.assertEqual(l2.partidas.count(), 3)
        self.assertEqual(l2.total, D("300"))

    def test_recusa_desbalanceado_sem_gravar_nada(self):
        with self.assertRaises(ValidationError) as erro:
            lancar(date(2026, 4, 2), "X", ("1.1.01.001", "D", "100"), ("3.1.01.001", "C", "90"))
        self.assertIn("não batem", " ".join(erro.exception.messages))
        self.assertIn("R$ 10,00", " ".join(erro.exception.messages))
        self.assertFalse(LancamentoContabil.objects.exists())
        self.assertFalse(PartidaContabil.objects.exists())

    def test_recusa_conta_sintetica_e_inativa(self):
        with self.assertRaises(ValidationError):
            lancar(date(2026, 4, 2), "X", ("1.1.01", "D", "100"), ("3.1.01.001", "C", "100"))
        inativa = conta("1.1.01.003")
        inativa.ativa = False
        inativa.save()
        with self.assertRaises(ValidationError):
            lancar(date(2026, 4, 2), "X", ("1.1.01.003", "D", "100"), ("3.1.01.001", "C", "100"))

    def test_recusa_data_antes_do_inicio(self):
        with self.assertRaises(ValidationError) as erro:
            lancar(date(2026, 3, 31), "X", ("1.1.01.001", "D", "100"), ("3.1.01.001", "C", "100"))
        self.assertIn("01/04/2026", erro.exception.messages[0])

    def test_recusa_valor_zero_e_um_lado_so(self):
        with self.assertRaises(ValidationError):
            lancar(date(2026, 4, 2), "X", ("1.1.01.001", "D", "0"), ("3.1.01.001", "C", "0"))
        with self.assertRaises(ValidationError):
            lancar(date(2026, 4, 2), "X", ("1.1.01.001", "D", "100"), ("1.1.01.002", "D", "100"))

    def test_conta_com_lancamento_nao_exclui_nem_muda(self):
        lancar(date(2026, 4, 2), "X", ("1.1.01.002", "D", "100"), ("3.1.01.001", "C", "100"))
        c = conta("1.1.01.002")
        c.codigo = "1.1.01.009"
        with self.assertRaises(ValidationError):
            c.full_clean()
        admin = get_user_model().objects.create_superuser("adm", password="x")
        self.client.force_login(admin)
        resp = self.client.post(reverse("contabil:conta_excluir", args=[c.pk]))
        self.assertContains(resp, "já tem lançamentos")


class EstornoTests(TestCase):
    def setUp(self):
        self.lanc = lancar(date(2026, 4, 5), "Aluguel", ("6.1.01.004", "D", "1200"), ("1.1.01.001", "C", "1200"))

    def test_estorno_inverte_partidas(self):
        est = estornar_lancamento(self.lanc, data=date(2026, 4, 6))
        self.assertEqual(est.origem, "ESTORNO")
        self.assertEqual(est.estorno_de, self.lanc)
        self.assertEqual(est.partidas.get(conta__codigo="6.1.01.004").tipo, "C")
        self.lanc.refresh_from_db()
        self.assertTrue(self.lanc.foi_estornado)
        saldo = relatorios.razao(conta("6.1.01.004"), date(2026, 4, 1), date(2026, 4, 30))
        self.assertEqual(saldo["saldo_final"], 0)

    def test_nao_estorna_duas_vezes_nem_estorno(self):
        est = estornar_lancamento(self.lanc, data=date(2026, 4, 6))
        with self.assertRaises(ValidationError):
            estornar_lancamento(self.lanc, data=date(2026, 4, 7))
        with self.assertRaises(ValidationError):
            estornar_lancamento(est, data=date(2026, 4, 7))

    def test_estorno_nao_antes_do_original(self):
        with self.assertRaises(ValidationError):
            estornar_lancamento(self.lanc, data=date(2026, 4, 4))

    def test_estorna_mesmo_com_conta_inativada(self):
        c = conta("6.1.01.004")
        c.ativa = False
        c.save()
        est = estornar_lancamento(self.lanc, data=date(2026, 4, 6))
        self.assertEqual(est.partidas.count(), 2)


class RelatoriosContabeisTests(TestCase):
    def setUp(self):
        lancar(date(2026, 4, 1), "Saldos de abertura", ("1.1.01.001", "D", "1000"), ("1.1.03.001", "D", "4000"),
               ("3.1.01.001", "C", "5000"), origem="ABERTURA")
        lancar(date(2026, 4, 10), "Venda à vista", ("1.1.01.001", "D", "800"), ("4.1.01.001", "C", "800"))
        lancar(date(2026, 4, 10), "Custo da venda", ("5.1.01.001", "D", "500"), ("1.1.03.001", "C", "500"))
        lancar(date(2026, 5, 3), "Energia", ("6.1.01.005", "D", "150"), ("1.1.01.001", "C", "150"))

    def test_razao_saldo_anterior_e_acumulado(self):
        r = relatorios.razao(conta("1.1.01.001"), date(2026, 5, 1), date(2026, 5, 31))
        self.assertEqual((r["saldo_anterior"], r["saldo_anterior_dc"]), (D("1800"), "D"))
        self.assertEqual(r["creditos"], D("150"))
        self.assertEqual((r["saldo_final"], r["saldo_final_dc"]), (D("1650"), "D"))
        self.assertEqual(r["linhas"][0]["contrapartida"], "6.1.01.005 Energia elétrica")

    def test_razao_de_sintetica_soma_as_de_baixo(self):
        r = relatorios.razao(conta("1.1"), date(2026, 4, 1), date(2026, 5, 31))
        self.assertEqual((r["saldo_final"], r["saldo_final_dc"]), (D("5150"), "D"))

    def test_balancete_fecha(self):
        b = relatorios.balancete(date(2026, 4, 1), date(2026, 4, 30))
        self.assertTrue(b["fechado"])
        self.assertEqual(b["total_debitos"], D("6300"))
        self.assertEqual(b["total_debitos"], b["total_creditos"])
        linhas = {l["conta"].codigo: l for l in b["linhas"]}
        self.assertEqual((linhas["1.1.03.001"]["atual"], linhas["1.1.03.001"]["atual_dc"]), (D("3500"), "D"))
        self.assertEqual((linhas["4"]["atual"], linhas["4"]["atual_dc"]), (D("800"), "C"))
        self.assertEqual((linhas["1"]["atual"], linhas["1"]["atual_dc"]), (D("5300"), "D"))
        self.assertNotIn("6.1.01.005", linhas)  # sem movimento até 30/04

    def test_balancete_maio_usa_saldo_anterior(self):
        b = relatorios.balancete(date(2026, 5, 1), date(2026, 5, 31))
        linhas = {l["conta"].codigo: l for l in b["linhas"]}
        self.assertEqual(linhas["1.1.01.001"]["anterior"], D("1800"))
        self.assertEqual(b["total_debitos"], D("150"))
        self.assertTrue(b["fechado"])

    def test_diario(self):
        d = relatorios.diario(date(2026, 4, 1), date(2026, 4, 30))
        self.assertEqual(len(d["lancamentos"]), 3)
        self.assertEqual(d["total"], D("6300"))
        self.assertEqual(len(relatorios.diario(date(2026, 4, 1), date(2026, 4, 30), "ABERTURA")["lancamentos"]), 1)


class TelasLancamentoTests(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_superuser("adm", password="x"))

    def dados(self, linhas, **extra):
        post = {"data": "2026-04-02", "historico": "Integralização de capital", "origem": "MANUAL",
                "partidas-TOTAL_FORMS": str(len(linhas)), "partidas-INITIAL_FORMS": "0",
                "partidas-MIN_NUM_FORMS": "0", "partidas-MAX_NUM_FORMS": "1000"}
        for i, (cod, deb, cred) in enumerate(linhas):
            post[f"partidas-{i}-conta"] = conta(cod).pk if cod else ""
            post[f"partidas-{i}-debito"] = deb
            post[f"partidas-{i}-credito"] = cred
            post[f"partidas-{i}-historico"] = ""
        post.update(extra)
        return post

    def test_ler_valor(self):
        self.assertEqual(ler_valor("1.234,56"), D("1234.56"))
        self.assertEqual(ler_valor("1234.56"), D("1234.56"))
        self.assertEqual(ler_valor("R$ 10,5"), D("10.5"))
        self.assertIsNone(ler_valor(""))

    def test_novo_lancamento_orienta_o_que_lancar(self):
        html = self.client.get(reverse("contabil:lancamento_criar")).content.decode()
        self.assertIn("Lance aqui só o que o sistema não contabiliza sozinho", html)
        self.assertIn("6.1.01.011 Depreciação", html)

    def test_tela_abre(self):
        resp = self.client.get(reverse("contabil:lancamento_criar"))
        self.assertContains(resp, "Gravar lançamento")
        self.assertContains(resp, "1.1.01.001 Caixa")

    def test_grava_pela_tela_ignorando_linhas_vazias(self):
        resp = self.client.post(reverse("contabil:lancamento_criar"), self.dados([
            ("1.1.01.002", "10.000,00", ""), ("3.1.01.001", "", "10.000,00"), (None, "", ""), (None, "", ""),
        ]))
        lanc = LancamentoContabil.objects.get()
        self.assertRedirects(resp, reverse("contabil:lancamento_detalhe", args=[lanc.pk]))
        self.assertEqual(lanc.total, D("10000"))
        self.assertEqual(lanc.usuario.username, "adm")

    def test_tela_mostra_diferenca(self):
        resp = self.client.post(reverse("contabil:lancamento_criar"), self.dados([
            ("1.1.01.002", "100,00", ""), ("3.1.01.001", "", "90,00"),
        ]))
        self.assertContains(resp, "Diferença: R$ 10,00")
        self.assertFalse(LancamentoContabil.objects.exists())

    def test_linha_com_debito_e_credito(self):
        resp = self.client.post(reverse("contabil:lancamento_criar"), self.dados([
            ("1.1.01.002", "100,00", "100,00"), ("3.1.01.001", "", "100,00"),
        ]))
        self.assertContains(resp, "não os dois")
        self.assertFalse(LancamentoContabil.objects.exists())

    def test_estornar_pela_tela(self):
        lanc = lancar(date(2026, 4, 5), "Aluguel", ("6.1.01.004", "D", "1200"), ("1.1.01.001", "C", "1200"))
        self.assertContains(self.client.get(reverse("contabil:lancamento_detalhe", args=[lanc.pk])), "Estornar")
        resp = self.client.post(reverse("contabil:lancamento_estornar", args=[lanc.pk]),
                                {"data": "2026-04-06", "motivo": "valor errado"})
        est = LancamentoContabil.objects.get(estorno_de=lanc)
        self.assertRedirects(resp, reverse("contabil:lancamento_detalhe", args=[est.pk]))
        self.assertIn("valor errado", est.historico)

    def test_relatorios_abrem(self):
        lancar(date(2026, 4, 5), "Aluguel", ("6.1.01.004", "D", "1200"), ("1.1.01.001", "C", "1200"))
        periodo = "?inicio=2026-04-01&fim=2026-04-30"
        self.assertContains(self.client.get(reverse("contabil:diario") + periodo), "Aluguel")
        resp = self.client.get(reverse("contabil:razao") + periodo + f"&conta={conta('1.1.01.001').pk}")
        self.assertContains(resp, "1.200,00 C")
        resp = self.client.get(reverse("contabil:balancete") + periodo)
        self.assertContains(resp, "Balancete conferido")


class PermissoesLancamentoTests(TestCase):
    def usuario(self, nome, grupo):
        user = get_user_model().objects.create_user(nome, password="x")
        user.groups.add(Group.objects.get(name=grupo))
        return user

    def test_financeiro_nao_consulta_nem_lanca(self):
        self.client.force_login(self.usuario("fin", "Financeiro"))
        self.assertEqual(self.client.get(reverse("contabil:balancete")).status_code, 403)
        self.assertEqual(self.client.get(reverse("contabil:diario")).status_code, 403)
        self.assertEqual(self.client.get(reverse("contabil:balanco")).status_code, 403)
        self.assertEqual(self.client.get(reverse("contabil:lancamento_criar")).status_code, 403)

    def test_administrador_lanca_e_estorna(self):
        user = self.usuario("adm2", "Administrador")
        self.assertTrue(user.has_perm("contabil.add_lancamentocontabil"))
        self.assertTrue(user.has_perm("contabil.estornar_lancamento"))


#====================================
# ETAPA 3: CONTABILIZAÇÃO AUTOMÁTICA
#====================================
from io import StringIO  # noqa: E402

from django.core.management import call_command  # noqa: E402
from django.test import override_settings  # noqa: E402
from django.utils import timezone  # noqa: E402

from cadastros.models import Servico  # noqa: E402
from comercial.models import VendaItem  # noqa: E402
from comercial.tests import BaseComercialTest  # noqa: E402
from comercial.views.views_vendas import estornar_venda  # noqa: E402
from contabil import automatico  # noqa: E402
from contabil.models import LancamentoContabil, PendenciaContabil, RegraContabil  # noqa: E402


def linhas(lanc):
    # {(codigo, tipo): valor} das partidas do lançamento
    return {(p.conta.codigo, p.tipo): p.valor for p in lanc.partidas.select_related("conta")}


def ativos(origem):
    return LancamentoContabil.objects.filter(origem=origem, estorno__isnull=True)


class RegrasPadraoTests(TestCase):
    def test_regras_criadas_pela_migracao(self):
        self.assertEqual(RegraContabil.objects.count(), len(RegraContabil.PAPEIS))
        for papel, _, codigo in RegraContabil.PAPEIS:
            self.assertEqual(RegraContabil.objects.get(papel=papel).conta.codigo, codigo)
        self.assertEqual(conta("1.1.04.003").nome, "IPI a recuperar")


class ContabilizarCompraTests(BaseComercialTest):
    def test_compra_avista_gera_estoque_contra_fornecedores(self):
        compra = self.criar_compra(quantidade=10, preco="5.00")
        self.client.post(reverse("comercial:compras_finalizar_avista", args=[compra.id]))
        lanc = ativos("COMPRA").get()
        self.assertEqual(lanc.documento, compra)
        self.assertEqual(lanc.data, compra.data)
        self.assertEqual(linhas(lanc), {("1.1.03.001", "D"): D("50.00"), ("2.1.01.001", "C"): D("50.00")})

    def test_finalizar_duas_vezes_nao_duplica(self):
        compra = self.criar_compra()
        url = reverse("comercial:compras_finalizar_avista", args=[compra.id])
        self.client.post(url)
        self.client.post(url)
        self.assertEqual(LancamentoContabil.objects.filter(origem="COMPRA").count(), 1)

    def test_compra_parcelada(self):
        compra = self.criar_compra(quantidade=1, preco="100.00")
        self.client.post(reverse("comercial:compras_finalizar_parcelado", args=[compra.id]),
                         {"parcelas": "3", "dias_entre_parcelas": "30"})
        self.assertEqual(linhas(ativos("COMPRA").get())[("2.1.01.001", "C")], D("100.00"))

    @override_settings(COMPRA_CREDITOS={"ICMS", "PIS", "COFINS"})
    def test_creditos_de_tributos_vao_para_contas_a_recuperar(self):
        compra = self.criar_compra(quantidade=1, preco="100.00")
        compra.itens.update(valor_icms=D("9.00"), valor_pis=D("1.00"), valor_cofins=D("4.00"), valor_ipi=D("0"))
        self.client.post(reverse("comercial:compras_finalizar_avista", args=[compra.id]))
        self.assertEqual(linhas(ativos("COMPRA").get()), {
            ("1.1.03.001", "D"): D("86.00"),
            ("1.1.04.001", "D"): D("9.00"),
            ("1.1.04.002", "D"): D("5.00"),
            ("2.1.01.001", "C"): D("100.00"),
        })

    def test_compra_antes_do_inicio_nao_contabiliza(self):
        compra = self.criar_compra()
        compra.data = date(2026, 3, 31)
        compra.save()
        self.client.post(reverse("comercial:compras_finalizar_avista", args=[compra.id]))
        compra.refresh_from_db()
        self.assertTrue(compra.confirmada)
        self.assertFalse(LancamentoContabil.objects.exists())
        self.assertFalse(PendenciaContabil.objects.exists())


class ContabilizarVendaTests(BaseComercialTest):
    def setUp(self):
        super().setUp()
        self.dar_entrada(10, "5.00")

    def test_venda_avista_gera_receita_e_cmv(self):
        venda = self.criar_venda(quantidade=2, preco="20.00")
        self.post_editar_venda(venda, 2)
        lanc = ativos("VENDA").get()
        self.assertEqual(lanc.documento, venda)
        self.assertEqual(lanc.data, timezone.localdate())
        self.assertEqual(linhas(lanc), {
            ("1.1.02.001", "D"): D("40.00"),
            ("4.1.01.001", "C"): D("40.00"),
            ("5.1.01.001", "D"): D("10.00"),
            ("1.1.03.001", "C"): D("10.00"),
        })

    def test_desconto_e_acrescimo(self):
        venda = self.criar_venda(quantidade=2, preco="20.00")
        self.post_editar_venda(venda, 2, desconto="5.00", acrescimo="2.00")
        l = linhas(ativos("VENDA").get())
        self.assertEqual(l[("1.1.02.001", "D")], D("37.00"))
        self.assertEqual(l[("4.2.01.002", "D")], D("5.00"))
        self.assertEqual(l[("4.1.01.001", "C")], D("42.00"))  # mercadorias + acréscimo na mesma conta

    def test_venda_parcelada(self):
        venda = self.criar_venda(quantidade=1, preco="100.00")
        self.client.post(reverse("comercial:venda_parcelamento", args=[venda.id]),
                         {"parcelas": "2", "dias_entre_parcelas": "30"})
        self.assertEqual(linhas(ativos("VENDA").get())[("1.1.02.001", "D")], D("100.00"))

    def test_finalizar_de_novo_sem_mudanca_nao_gera_lancamento(self):
        venda = self.criar_venda(quantidade=2)
        self.post_editar_venda(venda, 2)
        self.post_editar_venda(venda, 2)
        self.assertEqual(LancamentoContabil.objects.count(), 1)

    def test_venda_alterada_estorna_e_refaz(self):
        venda = self.criar_venda(quantidade=2)
        self.post_editar_venda(venda, 2)
        antigo = ativos("VENDA").get()
        self.post_editar_venda(venda, 3)
        antigo.refresh_from_db()
        self.assertTrue(antigo.foi_estornado)
        self.assertEqual(antigo.estorno.data, antigo.data)
        novo = ativos("VENDA").get()
        self.assertEqual(linhas(novo)[("1.1.02.001", "D")], D("60.00"))
        self.assertEqual(linhas(novo)[("5.1.01.001", "D")], D("15.00"))

    def test_servico_vai_para_receita_de_servicos(self):
        servico = Servico.objects.create(descricao="Instalação", unidade="UN", preco_servico=D("30.00"))
        venda = self.criar_venda(quantidade=1, preco="20.00")
        VendaItem.objects.create(venda=venda, servico=servico, quantidade=1, preco_unitario=D("30.00"))
        registrar_cmv_e_finalizar(venda)
        self.assertEqual(automatico.contabilizar_venda(venda), automatico.CRIADO)
        l = linhas(ativos("VENDA").get())
        self.assertEqual(l[("4.1.01.001", "C")], D("20.00"))
        self.assertEqual(l[("4.1.01.002", "C")], D("30.00"))
        self.assertEqual(l[("1.1.02.001", "D")], D("50.00"))

    def test_estorno_da_venda_estorna_lancamento(self):
        venda = self.criar_venda(quantidade=2)
        self.post_editar_venda(venda, 2)
        estornar_venda(venda)
        self.assertFalse(ativos("VENDA").exists())
        self.assertEqual(LancamentoContabil.objects.filter(origem="ESTORNO").count(), 1)

    def test_rascunho_nao_contabiliza(self):
        venda = self.criar_venda(quantidade=2)
        self.assertEqual(automatico.contabilizar_venda(venda), automatico.NADA)
        self.assertFalse(LancamentoContabil.objects.exists())

    def test_desligado_nao_contabiliza(self):
        config = ConfiguracaoContabil.atual()
        config.contabilizar_automatico = False
        config.save()
        venda = self.criar_venda(quantidade=2)
        self.post_editar_venda(venda, 2)
        self.assertFalse(LancamentoContabil.objects.exists())


def registrar_cmv_e_finalizar(venda):
    from comercial.views.views_estoque import registrar_cmv
    registrar_cmv(venda)
    venda.status = "finalizada"
    venda.save()


class PendenciasTests(BaseComercialTest):
    def setUp(self):
        super().setUp()
        self.dar_entrada(10, "5.00")

    def test_conta_inativa_gera_pendencia_sem_bloquear_a_venda(self):
        ContaContabil.objects.filter(codigo="1.1.02.001").update(ativa=False)
        venda = self.criar_venda(quantidade=2)
        resp = self.post_editar_venda(venda, 2)
        self.assertEqual(resp.status_code, 302)
        venda.refresh_from_db()
        self.assertEqual(venda.status, "finalizada")
        self.assertFalse(LancamentoContabil.objects.exists())
        pend = PendenciaContabil.objects.get()
        self.assertEqual(pend.documento, venda)
        self.assertIn("inativa", pend.mensagem)

        # Tela mostra a pendência; depois de corrigir, reprocessar resolve
        resp = self.client.get(reverse("contabil:pendencias"))
        self.assertContains(resp, venda.numero_formatado)
        ContaContabil.objects.filter(codigo="1.1.02.001").update(ativa=True)
        self.client.post(reverse("contabil:pendencia_reprocessar"), {"pendencia": pend.pk})
        self.assertFalse(PendenciaContabil.objects.exists())
        self.assertEqual(ativos("VENDA").count(), 1)

    def test_regra_sem_conta_gera_pendencia(self):
        RegraContabil.objects.filter(papel="CMV").delete()
        venda = self.criar_venda(quantidade=2)
        self.post_editar_venda(venda, 2)
        self.assertIn("Falta a conta", PendenciaContabil.objects.get().mensagem)


class ContabilizarHistoricoTests(BaseComercialTest):
    def test_simula_e_depois_grava_sem_duplicar(self):
        config = ConfiguracaoContabil.atual()
        config.contabilizar_automatico = False
        config.save()
        self.dar_entrada(10, "5.00")
        compra = self.criar_compra()
        self.client.post(reverse("comercial:compras_finalizar_avista", args=[compra.id]))
        venda = self.criar_venda(quantidade=2)
        self.post_editar_venda(venda, 2)
        self.assertFalse(LancamentoContabil.objects.exists())

        saida = StringIO()
        call_command("contabilizar_historico", stdout=saida)
        self.assertFalse(LancamentoContabil.objects.exists())
        self.assertIn("Nada foi gravado", saida.getvalue())

        call_command("contabilizar_historico", "--aplicar", stdout=StringIO())
        self.assertEqual(ativos("COMPRA").count(), 1)
        self.assertEqual(ativos("VENDA").count(), 1)
        call_command("contabilizar_historico", "--aplicar", stdout=StringIO())
        self.assertEqual(LancamentoContabil.objects.count(), 2)


class TelasEtapa3Tests(BaseComercialTest):
    def test_tela_de_regras_troca_a_conta(self):
        self.assertEqual(self.client.get(reverse("contabil:regras")).status_code, 200)
        outra = conta("1.1.02.002") if ContaContabil.objects.filter(codigo="1.1.02.002", tipo="A").exists() \
            else ContaContabil.objects.filter(tipo="A", ativa=True).exclude(codigo="1.1.02.001").first()
        dados = {f"conta_{r.papel}": r.conta_id for r in RegraContabil.objects.all()}
        dados["conta_CLIENTES"] = outra.pk
        self.client.post(reverse("contabil:regras"), dados)
        self.assertEqual(RegraContabil.objects.get(papel="CLIENTES").conta, outra)
        self.assertEqual(RegraContabil.objects.get(papel="CMV").conta.codigo, "5.1.01.001")

    def test_conta_usada_em_regra_nao_pode_ser_excluida(self):
        resp = self.client.get(reverse("contabil:conta_excluir", args=[conta("2.1.01.001").pk]))
        self.assertContains(resp, "regra")

    def test_detalhe_do_lancamento_liga_ao_documento(self):
        compra = self.criar_compra()
        self.client.post(reverse("comercial:compras_finalizar_avista", args=[compra.id]))
        resp = self.client.get(reverse("contabil:lancamento_detalhe", args=[ativos("COMPRA").get().pk]))
        self.assertContains(resp, reverse("comercial:compra_detalhe", args=[compra.id]))

    def test_financeiro_nao_altera_regras(self):
        user = get_user_model().objects.create_user("fin3", password="x")
        user.groups.add(Group.objects.get(name="Financeiro"))
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("contabil:regras")).status_code, 403)
        self.assertFalse(user.has_perm("contabil.view_regracontabil"))


#====================================
# ETAPA 4: FINANCEIRO E DEVOLUÇÕES
#====================================
from django.db.models import Q, Sum  # noqa: E402

from cadastros.models import Contato  # noqa: E402
from comercial.services.devolucoes import (cancelar_devolucao, registrar_devolucao_compra,  # noqa: E402
                                           registrar_devolucao_venda)
from contabil.models import PartidaContabil  # noqa: E402
from financeiro.models import (Caixa, CaixaMovimento, FinanceiroLancamento, FinanceiroPagar,  # noqa: E402
                               FinanceiroReceber)
from financeiro.services import estornar_quitacao, quitar_titulo, reclassificar_categoria  # noqa: E402
from financeiro.views_lancamento import sincronizar_titulo  # noqa: E402


def saldo(codigo):
    # Débitos - créditos da conta, somando lançamentos e estornos
    agg = PartidaContabil.objects.filter(conta__codigo=codigo).aggregate(
        d=Sum("valor", filter=Q(tipo="D")), c=Sum("valor", filter=Q(tipo="C")))
    return (agg["d"] or D("0")) - (agg["c"] or D("0"))


def ativo_de(doc, origem):
    from django.contrib.contenttypes.models import ContentType
    return LancamentoContabil.objects.get(content_type=ContentType.objects.get_for_model(doc), object_id=doc.pk,
                                          origem=origem, estorno__isnull=True)


class TitulosFinanceiroTests(TestCase):
    def setUp(self):
        self.caixa = Caixa.objects.create(nome="Caixa Principal", saldo_inicial=D("1000.00"))
        self.contato = Contato.objects.create(nome="Companhia de Energia", tipo="FORNECEDOR")
        self.energia = FinanceiroCategoria.objects.create(nome="Energia", tipo="D", conta_contabil=conta("6.1.01.005"))
        self.aluguel = FinanceiroCategoria.objects.create(nome="Aluguel recebido", tipo="R",
                                                          conta_contabil=conta("4.3.02.001"))

    def pagar(self, valor="30.00", **kw):
        return FinanceiroPagar.objects.create(
            data_lancamento=date.today(), data_vencimento=date.today(), contato=self.contato, descricao="Luz",
            valor=D(valor), categoria=kw.pop("categoria", self.energia), origem=kw.pop("origem", "MANUAL"), **kw)

    def receber(self, valor="100.00"):
        return FinanceiroReceber.objects.create(
            data_lancamento=date.today(), data_vencimento=date.today(), cliente=self.contato, descricao="Aluguel",
            valor=D(valor), categoria=self.aluguel, origem="MANUAL")

    def test_caixa_ligado_a_conta(self):
        self.assertEqual(self.caixa.conta_contabil.codigo, "1.1.01.001")
        banco = Caixa.objects.create(nome="Banco Itaú")
        self.assertEqual(banco.conta_contabil.codigo, "1.1.01.002")

    def test_conta_a_pagar_lanca_despesa(self):
        titulo = self.pagar()
        self.assertEqual(linhas(ativo_de(titulo, "TITULO")),
                         {("6.1.01.005", "D"): D("30.00"), ("2.1.04.003", "C"): D("30.00")})

    def test_quitacao_com_juros_multa_e_desconto(self):
        titulo = self.pagar()
        mov = quitar_titulo(titulo, juros="2.00", multa="1.00", desconto="0.50")
        self.assertEqual(linhas(ativo_de(mov, "QUITACAO")), {
            ("2.1.04.003", "D"): D("30.00"),
            ("6.2.01.001", "D"): D("3.00"),
            ("1.1.01.001", "C"): D("32.50"),
            ("4.3.01.002", "C"): D("0.50"),
        })
        self.assertEqual(saldo("2.1.04.003"), 0)
        self.assertEqual(saldo("1.1.01.001"), D("-32.50"))

    def test_estorno_da_quitacao_desfaz(self):
        titulo = self.pagar()
        quitar_titulo(titulo, juros="2.00")
        estornar_quitacao(titulo)
        self.assertEqual(saldo("1.1.01.001"), 0)
        self.assertEqual(saldo("6.2.01.001"), 0)
        self.assertEqual(saldo("2.1.04.003"), D("-30.00"))  # volta a dever

    def test_recebimento_com_desconto(self):
        titulo = self.receber()
        mov = quitar_titulo(titulo, desconto="5.00")
        self.assertEqual(linhas(ativo_de(mov, "QUITACAO")), {
            ("1.1.01.001", "D"): D("95.00"),
            ("6.2.01.003", "D"): D("5.00"),
            ("1.1.02.001", "C"): D("100.00"),
        })
        self.assertEqual(saldo("4.3.02.001"), D("-100.00"))
        self.assertEqual(saldo("1.1.02.001"), 0)

    def test_quitacao_parcial_divide_o_titulo(self):
        titulo = self.pagar("100.00")
        quitar_titulo(titulo, valor="40.00")
        self.assertEqual(FinanceiroPagar.objects.count(), 2)
        self.assertEqual(saldo("6.1.01.005"), D("100.00"))
        self.assertEqual(saldo("2.1.04.003"), D("-60.00"))

    def test_titulo_cancelado_ou_apagado_estorna(self):
        t1, t2 = self.pagar(), self.pagar("10.00")
        t1.status = "cancelado"
        t1.save()
        t2.delete()
        self.assertEqual(saldo("6.1.01.005"), 0)
        self.assertEqual(saldo("2.1.04.003"), 0)

    def test_lancamento_do_financeiro_e_reclassificacao(self):
        lanc = FinanceiroLancamento.objects.create(data=date.today(), categoria=self.energia, descricao="Luz",
                                                   valor=D("50.00"), contato=self.contato)
        titulo = sincronizar_titulo(lanc)
        self.assertEqual(saldo("6.1.01.005"), D("50.00"))
        outra = FinanceiroCategoria.objects.create(nome="Telefone", tipo="D", conta_contabil=conta("6.1.01.007"))
        reclassificar_categoria(titulo, outra)
        self.assertEqual(saldo("6.1.01.005"), 0)
        self.assertEqual(saldo("6.1.01.007"), D("50.00"))

    def test_categoria_sem_conta_gera_pendencia(self):
        sem = FinanceiroCategoria.objects.create(nome="Diversos", tipo="D")
        FinanceiroCategoria.objects.filter(pk=sem.pk).update(conta_contabil=None)
        titulo = self.pagar(categoria=FinanceiroCategoria.objects.get(pk=sem.pk))
        self.assertIn("não está ligada", PendenciaContabil.objects.get().mensagem)
        self.assertEqual(PendenciaContabil.objects.get().documento, titulo)

    def test_categoria_nova_recebe_conta_sugerida(self):
        cat = FinanceiroCategoria.objects.create(nome="Honorários contábeis", tipo="D")
        self.assertIsNotNone(cat.conta_contabil)

    def test_sangria_e_movimento_manual(self):
        mov = CaixaMovimento.objects.create(caixa=self.caixa, data=date.today(), descricao="Sangria de caixa",
                                            tipo="S", valor=D("200.00"), origem="MANUAL")
        self.assertEqual(saldo("1.1.01.004"), D("200.00"))
        mov.valor = D("150.00")
        mov.save()
        self.assertEqual(saldo("1.1.01.004"), D("150.00"))
        mov.delete()
        self.assertEqual(saldo("1.1.01.004"), 0)
        self.assertEqual(saldo("1.1.01.001"), 0)

    def test_movimento_no_banco_usa_a_conta_do_banco(self):
        banco = Caixa.objects.create(nome="Banco do Brasil")
        CaixaMovimento.objects.create(caixa=banco, data=date.today(), descricao="Reforço", tipo="E",
                                      valor=D("80.00"), origem="MANUAL")
        self.assertEqual(saldo("1.1.01.002"), D("80.00"))

    def test_entrada_de_venda_abate_clientes(self):
        CaixaMovimento.objects.create(caixa=self.caixa, data=date.today(), descricao="Entrada da venda #1",
                                      tipo="E", valor=D("25.00"), origem="VENDA", referencia_id=1)
        self.assertEqual(saldo("1.1.02.001"), D("-25.00"))
        self.assertEqual(saldo("1.1.01.001"), D("25.00"))

    def test_movimento_automatico_nao_e_refeito(self):
        titulo = self.pagar()
        mov = quitar_titulo(titulo)
        self.assertEqual(automatico.contabilizar(mov), automatico.SEM_MUDANCA)
        self.assertEqual(LancamentoContabil.objects.filter(origem="QUITACAO").count(), 1)


class VendaRecebidaTests(BaseComercialTest):
    def test_venda_recebida_zera_clientes(self):
        Caixa.objects.create(nome="Caixa Principal")
        self.dar_entrada(10, "5.00")
        venda = self.criar_venda(quantidade=2)
        self.post_editar_venda(venda, 2)
        titulo = FinanceiroReceber.objects.get(origem="VENDA")
        self.assertFalse(LancamentoContabil.objects.filter(origem="TITULO").exists())  # já está na venda
        quitar_titulo(titulo)
        self.assertEqual(saldo("1.1.02.001"), 0)
        self.assertEqual(saldo("1.1.01.001"), D("40.00"))


class DevolucoesContabeisTests(BaseComercialTest):
    def setUp(self):
        super().setUp()
        self.caixa = Caixa.objects.create(nome="Caixa Principal", saldo_inicial=D("500.00"))
        self.dar_entrada(10, "5.00")

    def test_devolucao_de_venda_com_reembolso_e_cancelamento(self):
        venda = self.criar_venda(quantidade=2)
        self.post_editar_venda(venda, 2)
        quitar_titulo(FinanceiroReceber.objects.get(origem="VENDA"))
        item = venda.itens.get()
        dev = registrar_devolucao_venda(venda, {item.id: (D("1"), True)},
                                        {"data": date.today(), "motivo": "defeito", "acerto": "reembolso"})
        self.assertEqual(linhas(ativo_de(dev, "DEVOLUCAO")), {
            ("4.2.01.001", "D"): D("20.00"),
            ("1.1.02.001", "C"): D("20.00"),
            ("1.1.03.001", "D"): D("5.00"),
            ("5.1.01.001", "C"): D("5.00"),
        })
        self.assertEqual(saldo("1.1.02.001"), 0)  # reembolso pago no caixa
        self.assertEqual(saldo("1.1.01.001"), D("20.00"))  # recebeu 40, devolveu 20

        cancelar_devolucao(dev)
        self.assertEqual(saldo("4.2.01.001"), 0)
        self.assertEqual(saldo("1.1.02.001"), 0)
        self.assertEqual(saldo("1.1.01.001"), D("40.00"))

    def test_devolucao_de_venda_abatendo_parcela(self):
        venda = self.criar_venda(quantidade=2)
        self.post_editar_venda(venda, 2)
        item = venda.itens.get()
        registrar_devolucao_venda(venda, {item.id: (D("1"), False)}, {"data": date.today(), "motivo": "defeito"})
        self.assertEqual(saldo("1.1.02.001"), D("20.00"))  # 40 da venda - 20 abatidos
        self.assertEqual(saldo("5.1.01.001"), D("10.00"))  # sem volta ao estoque, o custo fica

    def test_devolucao_de_compra_com_credito_do_fornecedor(self):
        compra = self.criar_compra(quantidade=10, preco="5.00")
        self.client.post(reverse("comercial:compras_finalizar_avista", args=[compra.id]))
        quitar_titulo(FinanceiroPagar.objects.get(compra=compra))
        item = compra.itens.get()
        dev = registrar_devolucao_compra(compra, {item.id: D("2")},
                                         {"data": date.today(), "motivo": "avaria", "acerto": "credito"})
        self.assertEqual(linhas(ativo_de(dev, "DEVOLUCAO")),
                         {("1.1.02.003", "D"): D("10.00"), ("1.1.03.001", "C"): D("10.00")})
        quitar_titulo(FinanceiroReceber.objects.get(origem="DEVOLUCAO"))
        self.assertEqual(saldo("1.1.02.003"), 0)
        self.assertEqual(saldo("2.1.01.001"), 0)
        self.assertEqual(saldo("1.1.03.001"), D("40.00"))  # 50 comprados - 10 devolvidos


class HistoricoEtapa4Tests(TestCase):
    def test_comando_contabiliza_financeiro(self):
        config = ConfiguracaoContabil.atual()
        config.contabilizar_automatico = False
        config.save()
        Caixa.objects.create(nome="Caixa Principal", saldo_inicial=D("100.00"))
        cat = FinanceiroCategoria.objects.create(nome="Energia", tipo="D", conta_contabil=conta("6.1.01.005"))
        contato = Contato.objects.create(nome="Fornecedor", tipo="FORNECEDOR")
        titulo = FinanceiroPagar.objects.create(
            data_lancamento=date.today(), data_vencimento=date.today(), contato=contato, descricao="Luz",
            valor=D("30.00"), categoria=cat, origem="MANUAL")
        quitar_titulo(titulo)
        self.assertFalse(LancamentoContabil.objects.exists())
        call_command("contabilizar_historico", "--aplicar", stdout=StringIO())
        self.assertEqual(LancamentoContabil.objects.filter(origem="TITULO").count(), 1)
        self.assertEqual(LancamentoContabil.objects.filter(origem="QUITACAO").count(), 1)
        self.assertEqual(saldo("2.1.04.003"), 0)
        call_command("contabilizar_historico", "--aplicar", stdout=StringIO())
        self.assertEqual(LancamentoContabil.objects.count(), 2)


#====================================
# ETAPA 5: FECHAMENTO MENSAL, BALANÇO E DRE
#====================================
from contabil import periodos, relatorios  # noqa: E402
from contabil.models import PeriodoContabil  # noqa: E402


class FechamentoMensalTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser("adm5", password="x")
        self.client.force_login(self.user)
        lancar(date(2026, 4, 1), "Capital", ("1.1.01.001", "D", "1000"), ("3.1.01.001", "C", "1000"), origem="ABERTURA")

    def test_fecha_em_ordem_e_bloqueia_datas(self):
        with self.assertRaises(ValidationError):
            periodos.fechar(2026, 5)  # abril ainda aberto
        periodos.fechar(2026, 4, usuario=self.user)
        self.assertEqual(periodos.fechado_ate(), date(2026, 4, 30))
        with self.assertRaises(ValidationError) as erro:
            lancar(date(2026, 4, 20), "Atrasado", ("6.1.01.005", "D", "10"), ("1.1.01.001", "C", "10"))
        self.assertIn("04/2026 está fechado", str(erro.exception))
        lancar(date(2026, 5, 2), "Normal", ("6.1.01.005", "D", "10"), ("1.1.01.001", "C", "10"))

    def test_estorno_nao_entra_em_mes_fechado(self):
        lanc = lancar(date(2026, 4, 10), "Luz", ("6.1.01.005", "D", "10"), ("1.1.01.001", "C", "10"))
        periodos.fechar(2026, 4)
        with self.assertRaises(ValidationError):
            estornar_lancamento(lanc, data=date(2026, 4, 15))
        estornar_lancamento(lanc, data=date(2026, 5, 1))

    def test_reabre_do_ultimo_para_tras(self):
        periodos.fechar(2026, 4)
        periodos.fechar(2026, 5)
        with self.assertRaises(ValidationError):
            periodos.reabrir(2026, 4)
        periodos.reabrir(2026, 5, motivo="ajuste")
        self.assertEqual(periodos.fechado_ate(), date(2026, 4, 30))
        self.assertIn("motivo: ajuste", PeriodoContabil.objects.get(mes=5).historico)

    def test_mes_atual_nao_fecha(self):
        hoje = timezone.localdate()
        ano, mes = 2026, 4
        while (ano, mes) < (hoje.year, hoje.month):
            periodos.fechar(ano, mes)
            ano, mes = periodos.mes_seguinte(ano, mes)
        with self.assertRaises(ValidationError):
            periodos.fechar(hoje.year, hoje.month)

    def test_telas(self):
        self.assertEqual(self.client.get(reverse("contabil:fechamento")).status_code, 200)
        resp = self.client.get(reverse("contabil:periodo_fechar", args=[2026, 4]))
        self.assertContains(resp, "Confirmar fechamento")
        self.client.post(reverse("contabil:periodo_fechar", args=[2026, 4]))
        self.assertTrue(PeriodoContabil.objects.get(ano=2026, mes=4).fechado)
        self.client.post(reverse("contabil:periodo_reabrir", args=[2026, 4]), {"motivo": "x"})
        self.assertFalse(PeriodoContabil.objects.get(ano=2026, mes=4).fechado)

    def test_financeiro_nao_ve_nem_fecha(self):
        user = get_user_model().objects.create_user("fin5", password="x")
        user.groups.add(Group.objects.get(name="Financeiro"))
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("contabil:fechamento")).status_code, 403)
        self.assertEqual(self.client.post(reverse("contabil:periodo_fechar", args=[2026, 4])).status_code, 403)


class FechamentoComAutomaticoTests(TestCase):
    def test_documento_de_mes_fechado_vai_para_o_primeiro_dia_aberto(self):
        periodos.fechar(2026, 4)
        cat = FinanceiroCategoria.objects.create(nome="Energia", tipo="D", conta_contabil=conta("6.1.01.005"))
        contato = Contato.objects.create(nome="Fornecedor", tipo="FORNECEDOR")
        titulo = FinanceiroPagar.objects.create(
            data_lancamento=date(2026, 4, 15), data_vencimento=date(2026, 4, 15), contato=contato,
            descricao="Luz de abril", valor=D("30.00"), categoria=cat, origem="MANUAL")
        lanc = ativo_de(titulo, "TITULO")
        self.assertEqual(lanc.data, date(2026, 5, 1))
        self.assertIn("mês fechado", lanc.historico)
        titulo.save()  # gravar de novo sem mudança não refaz
        self.assertEqual(LancamentoContabil.objects.count(), 1)
        titulo.valor = D("35.00")
        titulo.save()
        self.assertEqual(ativo_de(titulo, "TITULO").data, date(2026, 5, 1))
        self.assertEqual(saldo("6.1.01.005"), D("35.00"))

    def test_alteracao_de_documento_ja_lancado_estorna_no_mes_aberto(self):
        cat = FinanceiroCategoria.objects.create(nome="Energia", tipo="D", conta_contabil=conta("6.1.01.005"))
        contato = Contato.objects.create(nome="Fornecedor", tipo="FORNECEDOR")
        titulo = FinanceiroPagar.objects.create(
            data_lancamento=date(2026, 4, 15), data_vencimento=date(2026, 4, 15), contato=contato,
            descricao="Luz", valor=D("30.00"), categoria=cat, origem="MANUAL")
        periodos.fechar(2026, 4)
        titulo.save()
        self.assertEqual(ativo_de(titulo, "TITULO").data, date(2026, 4, 15))  # sem mudança, fica
        titulo.status = "cancelado"
        titulo.save()
        estorno = LancamentoContabil.objects.get(origem="ESTORNO")
        self.assertEqual(estorno.data, date(2026, 5, 1))


class BalancoEDreTests(TestCase):
    def setUp(self):
        lancar(date(2026, 4, 1), "Capital", ("1.1.01.001", "D", "1000"), ("3.1.01.001", "C", "1000"), origem="ABERTURA")
        lancar(date(2026, 4, 5), "Compra", ("1.1.03.001", "D", "300"), ("2.1.01.001", "C", "300"))
        lancar(date(2026, 4, 10), "Venda", ("1.1.02.001", "D", "500"), ("4.1.01.001", "C", "500"))
        lancar(date(2026, 4, 10), "CMV", ("5.1.01.001", "D", "200"), ("1.1.03.001", "C", "200"))
        lancar(date(2026, 4, 12), "Devolução", ("4.2.01.001", "D", "50"), ("1.1.02.001", "C", "50"))
        lancar(date(2026, 4, 20), "Luz", ("6.1.01.005", "D", "40"), ("1.1.01.001", "C", "40"))
        lancar(date(2026, 4, 21), "Juros", ("6.2.01.001", "D", "5"), ("1.1.01.001", "C", "5"))
        lancar(date(2026, 4, 22), "Rendimento", ("1.1.01.001", "D", "15"), ("4.3.01.003", "C", "15"))

    def test_dre(self):
        d = relatorios.dre(date(2026, 4, 1), date(2026, 4, 30))
        sub = {l["subtotal"]: l["valor"] for l in d["estrutura"] if "subtotal" in l}
        self.assertEqual(sub["Receita líquida"], D("450"))
        self.assertEqual(sub["Lucro bruto"], D("250"))
        self.assertEqual(sub["Resultado operacional"], D("210"))
        self.assertEqual(sub["Resultado líquido do período"], D("220"))

    def test_balanco_fecha(self):
        b = relatorios.balanco(date(2026, 4, 30))
        self.assertTrue(b["fechado"])
        self.assertEqual(b["total_ativo"], D("1520"))  # caixa 970 + clientes 450 + estoque 100
        self.assertEqual(b["total_passivo"], D("300"))
        self.assertEqual(b["resultado"], D("220"))
        self.assertEqual(b["total_passivo_pl"], D("1520"))

    def test_telas(self):
        user = get_user_model().objects.create_superuser("adm6", password="x")
        self.client.force_login(user)
        resp = self.client.get(reverse("contabil:balanco") + "?data=2026-04-30")
        self.assertContains(resp, "Ativo igual a Passivo")
        resp = self.client.get(reverse("contabil:dre") + "?inicio=2026-04-01&fim=2026-04-30")
        self.assertContains(resp, "Resultado líquido do período")
