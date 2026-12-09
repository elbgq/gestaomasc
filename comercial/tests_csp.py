# Testes do CSP automático dos serviços (custo padrão: tempo × custo-hora + insumos)
from datetime import date
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from cadastros.custos_servico import calcular_csp, sugerir_tempo
from cadastros.models import CustoHoraServico, Servico
from comercial.models import CSPItem, VendaItem
from comercial.tests import BaseComercialTest
from comercial.views.views_vendas import estornar_venda
from contabil import automatico
from contabil.models import ContaContabil, RegraContabil
from contabil.tests import ativos, linhas
from financeiro.models import FinanceiroCategoria

D = Decimal


def custo_hora(mes=None, mod="4012.00", horas="154", ferramentas="131.66"):
    mes = mes or timezone.localdate().replace(day=1)
    return CustoHoraServico.objects.create(competencia=mes, custo_mod_mensal=D(mod), horas_produtivas=D(horas),
                                           custo_ferramentas_mensal=D(ferramentas))


def interruptor(**extra):
    dados = {"codsv": "SV001", "descricao": "INSTALAÇÃO DE INTERRUPTOR SIMPLES ou PULSADOR", "unidade": "UN",
             "preco_servico": D("68.00"), "tempo_padrao": D("0.5"), "insumos_padrao": D("2.00")}
    dados.update(extra)
    return Servico.objects.create(**dados)


class CalculoCSPTests(TestCase):
    def test_exemplo_da_proposta(self):
        custo_hora()
        r = calcular_csp(interruptor())
        self.assertEqual(r.custo_mod, D("13.03"))           # 0,5 h × 26,0519
        self.assertEqual(r.custo_ferramentas, D("0.43"))    # 0,5 h × 0,8549
        self.assertEqual(r.custo_insumos, D("2.00"))
        self.assertEqual(r.total, D("15.46"))
        self.assertEqual(r.avisos, [])

    def test_quantidade_multiplica(self):
        custo_hora()
        r = calcular_csp(interruptor(), quantidade=10)
        self.assertEqual(r.horas, D("5.000"))
        self.assertEqual(r.total, D("154.53"))  # 130,26 + 4,27 + 20,00: arredonda sobre o total, não por unidade

    def test_sem_tempo_fica_so_com_insumos_e_avisa(self):
        custo_hora()
        r = calcular_csp(interruptor(tempo_padrao=None))
        self.assertEqual(r.total, D("2.00"))
        self.assertTrue(r.avisos)

    def test_sem_custo_hora_avisa(self):
        r = calcular_csp(interruptor())
        self.assertEqual(r.total, D("2.00"))
        self.assertIn("Custo-hora dos serviços não informado", r.avisos)

    def test_custo_hora_vigente_e_o_do_mes_ou_anterior(self):
        abril = custo_hora(date(2026, 4, 1), mod="3000")
        junho = custo_hora(date(2026, 6, 1), mod="5000")
        self.assertIsNone(CustoHoraServico.vigente(date(2026, 3, 31)))
        self.assertEqual(CustoHoraServico.vigente(date(2026, 5, 20)), abril)
        self.assertEqual(CustoHoraServico.vigente(date(2026, 6, 1)), junho)

    def test_competencia_grava_primeiro_dia(self):
        r = custo_hora(date(2026, 7, 15))
        self.assertEqual(r.competencia, date(2026, 7, 1))

    def test_sugestao_de_tempo_em_quartos_de_hora(self):
        self.assertEqual(sugerir_tempo(D("68"), D("136")), D("0.5"))
        self.assertEqual(sugerir_tempo(D("80"), D("136")), D("0.5"))   # 0,59 h -> 0,5
        self.assertEqual(sugerir_tempo(D("10"), D("136")), D("0.25"))  # mínimo de 15 min
        self.assertIsNone(sugerir_tempo(D("68"), None))


class CSPNaVendaTests(BaseComercialTest):
    def setUp(self):
        super().setUp()
        self.dar_entrada(10, "5.00")
        custo_hora()
        self.servico = interruptor()

    def venda_com_servico(self, quantidade_servico=2):
        venda = self.criar_venda(quantidade=2, preco="20.00")
        VendaItem.objects.create(venda=venda, servico=self.servico, quantidade=quantidade_servico,
                                 preco_unitario=D("68.00"))
        return venda

    def test_finalizar_venda_grava_csp(self):
        venda = self.venda_com_servico()
        self.post_editar_venda(venda, 2)
        venda.refresh_from_db()
        self.assertEqual(venda.status, "finalizada")
        item = CSPItem.objects.get(venda=venda)
        self.assertEqual(item.quantidade, D("2"))
        self.assertEqual(item.custo_hora_mod, D("26.0519"))
        self.assertEqual(item.total_csp, D("30.90"))
        self.assertFalse(item.incompleto)
        self.assertEqual(venda.csp, D("30.90"))
        self.assertEqual(venda.cmv, D("10.00"))

    def test_lancamento_contabil_tem_csp_contra_redutora(self):
        venda = self.venda_com_servico()
        self.post_editar_venda(venda, 2)
        l = linhas(ativos("VENDA").get())
        self.assertEqual(l[("5.1.01.002", "D")], D("30.90"))
        self.assertEqual(l[("5.1.02.900", "C")], D("30.90"))
        self.assertEqual(l[("5.1.01.001", "D")], D("10.00"))
        self.assertEqual(l[("4.1.01.002", "C")], D("136.00"))

    def test_finalizar_de_novo_refaz_sem_duplicar(self):
        venda = self.venda_com_servico()
        self.post_editar_venda(venda, 2)
        self.post_editar_venda(venda, 2)
        self.assertEqual(CSPItem.objects.filter(venda=venda).count(), 1)
        self.assertEqual(ativos("VENDA").count(), 1)

    def test_estorno_apaga_csp_e_lancamento(self):
        venda = self.venda_com_servico()
        self.post_editar_venda(venda, 2)
        estornar_venda(venda)
        venda.refresh_from_db()
        self.assertEqual(venda.csp, D("0"))
        self.assertFalse(CSPItem.objects.filter(venda=venda).exists())
        self.assertFalse(ativos("VENDA").exists())

    def test_servico_sem_tempo_avisa_na_venda(self):
        self.servico.tempo_padrao = None
        self.servico.save()
        venda = self.venda_com_servico()
        self.post_editar_venda(venda, 2)
        self.assertTrue(CSPItem.objects.get(venda=venda).incompleto)
        resp = self.client.get(reverse("comercial:venda_detalhe", args=[venda.id]))
        self.assertContains(resp, "CSP incompleto")
        self.assertEqual(resp.context["csp_total"], D("4.00"))

    def test_detalhe_mostra_lucro_bruto(self):
        venda = self.venda_com_servico()
        self.post_editar_venda(venda, 2)
        resp = self.client.get(reverse("comercial:venda_detalhe", args=[venda.id]))
        self.assertEqual(resp.context["lucro_bruto"], D("176.00") - D("10.00") - D("30.90"))

    def test_comando_recalcular_csp(self):
        self.servico.tempo_padrao = None
        self.servico.save()
        venda = self.venda_com_servico()
        self.post_editar_venda(venda, 2)
        self.servico.tempo_padrao = D("0.5")
        self.servico.save()

        saida = StringIO()
        call_command("recalcular_csp", stdout=saida)
        venda.refresh_from_db()
        self.assertEqual(venda.csp, D("4.00"))  # simulação não grava
        self.assertIn("mudariam", saida.getvalue())

        call_command("recalcular_csp", "--aplicar", stdout=StringIO())
        venda.refresh_from_db()
        self.assertEqual(venda.csp, D("30.90"))
        self.assertEqual(linhas(ativos("VENDA").get())[("5.1.01.002", "D")], D("30.90"))


class ContasEPapeisCSPTests(TestCase):
    def test_contas_e_regras_criadas(self):
        redutora = ContaContabil.objects.get(codigo="5.1.02.900")
        self.assertTrue(redutora.redutora)
        self.assertEqual(redutora.natureza, "CUSTO")
        self.assertTrue(ContaContabil.objects.filter(codigo="5.1.02.001", tipo="A").exists())
        self.assertEqual(RegraContabil.objects.get(papel="CSP").conta.codigo, "5.1.01.002")
        self.assertEqual(RegraContabil.objects.get(papel="CSP_APROPRIADO").conta.codigo, "5.1.02.900")

    def test_migracao_marca_categoria_csp(self):
        import importlib
        from django.apps import apps as django_apps
        migracao = importlib.import_module("financeiro.migrations.0029_csp_uso_comercial")
        csp = FinanceiroCategoria.objects.create(nome="CSP", tipo="D", grupo_dre="CUSTOS")
        mod = FinanceiroCategoria.objects.create(nome="Salários técnicos", tipo="D", grupo_dre="CUSTOS")
        migracao.marcar_csp(django_apps, None)
        csp.refresh_from_db()
        mod.refresh_from_db()
        self.assertTrue(csp.uso_comercial)
        self.assertFalse(mod.uso_comercial)

    def test_categoria_de_mao_de_obra_sugere_conta_de_custo(self):
        from contabil.plano_padrao import codigo_sugerido
        self.assertEqual(codigo_sugerido("Mão de obra dos técnicos", "D", None), "5.1.02.001")
        self.assertEqual(codigo_sugerido("Salários técnicos", "D", None), "5.1.02.001")
        self.assertEqual(codigo_sugerido("Salários", "D", None), "6.1.01.001")


class TelasCSPTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser("admin", password="x")
        self.client.force_login(self.admin)
        self.servico = interruptor(tempo_padrao=None, insumos_padrao=D("0"))

    def test_gravar_custo_hora_com_virgula(self):
        resp = self.client.post(reverse("cadastros:custo_servicos"), {
            "competencia": "2026-12", "custo_mod_mensal": "4.012,00", "horas_produtivas": "154",
            "custo_ferramentas_mensal": "131,66", "observacao": "",
        })
        self.assertEqual(resp.status_code, 302)
        r = CustoHoraServico.objects.get()
        self.assertEqual(r.competencia, date(2026, 12, 1))
        self.assertEqual(r.custo_mod_mensal, D("4012.00"))

    def test_mes_repetido_e_recusado(self):
        custo_hora(date(2026, 12, 1))
        resp = self.client.post(reverse("cadastros:custo_servicos"), {
            "competencia": "2026-12", "custo_mod_mensal": "1", "horas_produtivas": "1",
            "custo_ferramentas_mensal": "0",
        })
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(CustoHoraServico.objects.count(), 1)

    def test_tela_de_tempos_grava_e_sugere(self):
        resp = self.client.get(reverse("cadastros:tempos_servicos"), {"valor_hora": "136,00"})
        self.assertEqual(resp.context["linhas"][0]["sugestao"], D("0.5"))
        self.client.post(reverse("cadastros:tempos_servicos"), {
            "servico": [self.servico.pk], f"tempo_{self.servico.pk}": "0,5", f"insumos_{self.servico.pk}": "2,00",
        })
        self.servico.refresh_from_db()
        self.assertEqual(self.servico.tempo_padrao, D("0.5"))
        self.assertEqual(self.servico.insumos_padrao, D("2.00"))

    def test_lista_de_servicos_mostra_csp(self):
        custo_hora()
        self.servico.tempo_padrao = D("0.5")
        self.servico.insumos_padrao = D("2")
        self.servico.save()
        resp = self.client.get(reverse("cadastros:servico_list"))
        self.assertContains(resp, "15,46")
        resp = self.client.get(reverse("cadastros:servico_detail", args=[self.servico.pk]))
        self.assertEqual(resp.context["csp"].total, D("15.46"))

    def test_so_administrador_acessa(self):
        admin = get_user_model().objects.create_user("a", password="x")
        admin.groups.add(Group.objects.get(name="Administrador"))
        self.client.force_login(admin)
        self.assertEqual(self.client.get(reverse("cadastros:custo_servicos")).status_code, 200)
        self.assertEqual(self.client.get(reverse("cadastros:tempos_servicos")).status_code, 200)
        gerente = get_user_model().objects.create_user("g", password="x")
        gerente.groups.add(Group.objects.get(name="Gerente"))
        self.client.force_login(gerente)
        self.assertEqual(self.client.get(reverse("cadastros:custo_servicos")).status_code, 403)
        self.assertEqual(self.client.get(reverse("cadastros:tempos_servicos")).status_code, 403)
        vendedor = get_user_model().objects.create_user("v", password="x")
        vendedor.groups.add(Group.objects.get(name="Vendedor"))
        self.client.force_login(vendedor)
        self.assertEqual(self.client.get(reverse("cadastros:custo_servicos")).status_code, 403)
        resp = self.client.get(reverse("cadastros:servico_list"))
        self.assertNotContains(resp, "Lucro bruto")
