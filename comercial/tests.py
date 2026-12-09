import io
from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.test import TestCase
from django.urls import reverse

from cadastros.models import Contato, Produto
from comercial.models import Compra, CompraItem, Estoque, MovimentacaoEstoque, Venda, VendaItem
from comercial.views.views_estoque import registrar_cmv
from comercial.views.views_vendas import registrar_financeiro_venda
from financeiro.models import FinanceiroPagar, FinanceiroReceber


class BaseComercialTest(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_superuser("teste", password="teste")
        self.client.force_login(user)
        self.fornecedor = Contato.objects.create(nome="Fornecedor", tipo="FORNECEDOR")
        self.cliente = Contato.objects.create(nome="Cliente", tipo="CLIENTE")
        self.produto = Produto.objects.create(codor="P1", descricao="Produto 1", unidade="UN")

    def estoque(self):
        return Estoque.objects.get(produto=self.produto)

    def criar_compra(self, quantidade=10, preco="5.00"):
        compra = Compra.objects.create(fornecedor=self.fornecedor, data=date.today(), numero_nota="1")
        CompraItem.objects.create(
            compra=compra, produto=self.produto, quantidade=quantidade,
            preco_unitario=Decimal(preco), total=0, status="vinculado",
        )
        compra.atualizar_valor_total()
        return compra

    def dar_entrada(self, quantidade=10, preco="5.00"):
        MovimentacaoEstoque.objects.create(
            produto=self.produto, tipo="ENTRADA", quantidade=quantidade,
            preco=Decimal(preco), origem="AJUSTE",
        )

    def criar_venda(self, quantidade=2, preco="20.00"):
        venda = Venda.objects.create(cliente=self.cliente)
        VendaItem.objects.create(
            venda=venda, produto=self.produto, quantidade=quantidade,
            preco_unitario=Decimal(preco),
        )
        return venda

    def post_editar_venda(self, venda, quantidade, continuar="0", desconto="0", acrescimo="0"):
        item = venda.itens.first()
        return self.client.post(reverse("comercial:venda_editar", args=[venda.id]), {
            "cliente": self.cliente.id,
            "data_emissao": date.today().isoformat(),
            "forma_pagamento": "avista",
            "desconto": desconto,
            "acrescimo": acrescimo,
            "continuar": continuar,
            "itens-TOTAL_FORMS": "1",
            "itens-INITIAL_FORMS": "1",
            "itens-MIN_NUM_FORMS": "0",
            "itens-MAX_NUM_FORMS": "1000",
            "itens-0-id": item.id,
            "itens-0-venda": venda.id,
            "itens-0-produto": self.produto.id,
            "itens-0-servico": "",
            "itens-0-quantidade": str(quantidade),
            "itens-0-preco_unitario": "20.00",
            "itens-0-desconto": "0",
        })


class CompraTests(BaseComercialTest):
    def test_finalizar_compra_avista_soma_estoque_uma_vez(self):
        compra = self.criar_compra(quantidade=10, preco="5.00")
        self.client.post(reverse("comercial:compras_finalizar_avista", args=[compra.id]))
        self.assertEqual(self.estoque().quantidade, Decimal("10"))
        self.assertEqual(self.estoque().preco_medio, Decimal("5.00"))

    def test_finalizar_compra_duas_vezes_nao_duplica(self):
        compra = self.criar_compra(quantidade=10)
        url = reverse("comercial:compras_finalizar_avista", args=[compra.id])
        self.client.post(url)
        self.client.post(url)
        self.assertEqual(self.estoque().quantidade, Decimal("10"))
        self.assertEqual(FinanceiroPagar.objects.count(), 1)

    def test_compra_parcelada_parcelas_somam_total(self):
        compra = self.criar_compra(quantidade=1, preco="100.00")
        self.client.post(reverse("comercial:compras_finalizar_parcelado", args=[compra.id]), {
            "parcelas": "3", "dias_entre_parcelas": "30",
        })
        total = sum(t.valor for t in FinanceiroPagar.objects.all())
        self.assertEqual(total, Decimal("100.00"))

    def test_titulos_da_compra_aparecem_no_detalhe(self):
        compra = self.criar_compra()
        self.client.post(reverse("comercial:compras_finalizar_avista", args=[compra.id]))
        resp = self.client.get(reverse("comercial:compra_detalhe", args=[compra.id]))
        self.assertEqual(len(resp.context["titulos"]), 1)
        self.assertEqual(len(resp.context["movimentacoes"]), 1)

    def test_confirmar_compra_parcelado_pelo_formulario(self):
        compra = self.criar_compra(quantidade=1, preco="90.00")
        resp = self.client.post(reverse("comercial:compras_confirmar", args=[compra.id]), {
            "forma_pagamento": "parcelado", "parcelas": "3", "dias_entre_parcelas": "30",
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(FinanceiroPagar.objects.count(), 3)

    def test_criar_compra_redireciona(self):
        resp = self.client.post(reverse("comercial:compra_criar"), {
            "fornecedor": self.fornecedor.id,
            "data": date.today().isoformat(),
            "numero_nota": "123",
            "acao": "salvar",
            "itens-TOTAL_FORMS": "1",
            "itens-INITIAL_FORMS": "0",
            "itens-MIN_NUM_FORMS": "0",
            "itens-MAX_NUM_FORMS": "1000",
            "itens-0-produto": self.produto.id,
            "itens-0-unidade": "UN",
            "itens-0-quantidade": "2",
            "itens-0-preco_unitario": "3.00",
            "itens-0-total": "6.00",
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Compra.objects.count(), 1)

    def test_quantidade_fracionada_na_compra(self):
        compra = self.criar_compra(quantidade=Decimal("2.5"), preco="4.00")
        item = compra.itens.first()
        item.refresh_from_db()
        self.assertEqual(item.quantidade, Decimal("2.5"))
        self.assertEqual(compra.valor_total, Decimal("10.00"))

    def test_estoque_ajax_produto_inexistente(self):
        resp = self.client.get(reverse("comercial:ajax_estoque", args=[999]))
        self.assertEqual(resp.status_code, 404)


    def test_telas_de_compra_avisam_que_e_so_mercadoria_para_revenda(self):
        for nome in ("compra_list", "compra_criar", "compras_importar"):
            html = self.client.get(reverse(f"comercial:{nome}")).content.decode()
            self.assertIn("mercadorias para revenda", html, nome)
            self.assertIn("Financeiro → Novo lançamento", html, nome)

class VendaTests(BaseComercialTest):
    def test_finalizar_venda_avista(self):
        self.dar_entrada(10)
        venda = self.criar_venda(quantidade=2)
        resp = self.post_editar_venda(venda, 2)
        self.assertEqual(resp.status_code, 302)
        venda.refresh_from_db()
        self.assertEqual(venda.status, "finalizada")
        self.assertEqual(self.estoque().quantidade, Decimal("8"))
        self.assertEqual(FinanceiroReceber.objects.count(), 1)
        self.assertEqual(venda.cmv, Decimal("10.00"))

    def test_salvar_venda_finalizada_de_novo_nao_baixa_estoque_outra_vez(self):
        self.dar_entrada(10)
        venda = self.criar_venda(quantidade=2)
        self.post_editar_venda(venda, 2)
        self.post_editar_venda(venda, 2)
        self.assertEqual(self.estoque().quantidade, Decimal("8"))
        self.assertEqual(FinanceiroReceber.objects.count(), 1)

    def test_editar_quantidade_de_venda_finalizada(self):
        self.dar_entrada(10)
        venda = self.criar_venda(quantidade=2)
        self.post_editar_venda(venda, 2)
        self.post_editar_venda(venda, 3)
        self.assertEqual(self.estoque().quantidade, Decimal("7"))

    def test_linha_vazia_e_ignorada_ao_finalizar(self):
        self.dar_entrada(10)
        venda = self.criar_venda(quantidade=2)
        item = venda.itens.first()
        resp = self.client.post(reverse("comercial:venda_editar", args=[venda.id]), {
            "cliente": self.cliente.id,
            "data_emissao": date.today().isoformat(),
            "forma_pagamento": "avista",
            "desconto": "0", "acrescimo": "0", "continuar": "0",
            "itens-TOTAL_FORMS": "2", "itens-INITIAL_FORMS": "1",
            "itens-MIN_NUM_FORMS": "0", "itens-MAX_NUM_FORMS": "1000",
            "itens-0-id": item.id, "itens-0-venda": venda.id,
            "itens-0-produto": self.produto.id, "itens-0-servico": "",
            "itens-0-quantidade": "2", "itens-0-preco_unitario": "20.00", "itens-0-desconto": "0",
            # Linha extra mexida pelo usuário, mas sem produto nem serviço
            "itens-1-produto": "", "itens-1-servico": "",
            "itens-1-quantidade": "0", "itens-1-preco_unitario": "", "itens-1-desconto": "0,00",
        })
        self.assertEqual(resp.status_code, 302)
        venda.refresh_from_db()
        self.assertEqual(venda.status, "finalizada")
        self.assertEqual(venda.itens.count(), 1)

    def test_item_com_quantidade_zero_e_recusado(self):
        from comercial.forms import VendaItemForm
        self.dar_entrada(10)
        form = VendaItemForm(data={"produto": self.produto.id, "quantidade": "0", "preco_unitario": "20.00", "desconto": "0"})
        self.assertFalse(form.is_valid())

    def test_venda_com_parcela_recebida_nao_pode_ser_editada(self):
        self.dar_entrada(10)
        venda = self.criar_venda(quantidade=2)
        self.post_editar_venda(venda, 2)
        FinanceiroReceber.objects.update(valor_pago=Decimal("40.00"), status="pago")
        self.post_editar_venda(venda, 5)
        self.assertEqual(self.estoque().quantidade, Decimal("8"))

    def test_detalhe_mostra_parcelas(self):
        self.dar_entrada(10)
        venda = self.criar_venda(quantidade=2)
        self.client.post(reverse("comercial:venda_parcelamento", args=[venda.id]), {
            "parcelas": "2", "dias_entre_parcelas": "30",
        })
        resp = self.client.get(reverse("comercial:venda_detalhe", args=[venda.id]))
        self.assertEqual(len(resp.context["parcelas"]), 2)

    def test_parcelas_da_venda_somam_total(self):
        self.dar_entrada(10)
        venda = self.criar_venda(quantidade=1, preco="100.00")
        registrar_financeiro_venda(venda, parcelas=3, dias=30, data_inicial=date.today())
        total = sum(t.valor for t in FinanceiroReceber.objects.all())
        self.assertEqual(total, Decimal("100.00"))

    def test_registrar_cmv_duas_vezes_nao_duplica_saida(self):
        self.dar_entrada(10)
        venda = self.criar_venda(quantidade=2)
        registrar_cmv(venda)
        registrar_cmv(venda)
        self.assertEqual(self.estoque().quantidade, Decimal("8"))

    def test_estorno_de_venda_com_entrada_devolve_a_entrada_uma_vez(self):
        from financeiro.models import Caixa
        from comercial.views.views_vendas import estornar_venda
        caixa = Caixa.objects.create(nome="Caixa Principal", saldo_inicial=Decimal("100.00"))
        self.dar_entrada(10)
        venda = self.criar_venda(quantidade=1, preco="100.00")
        venda.entrada = Decimal("30.00")
        registrar_financeiro_venda(venda, parcelas=2, dias=30, data_inicial=date.today())
        self.assertEqual(caixa.saldo_atual(), Decimal("130.00"))
        estornar_venda(venda)
        self.assertEqual(caixa.saldo_atual(), Decimal("100.00"))
        self.assertFalse(FinanceiroReceber.objects.exists())

    def test_estorno_devolve_estoque_sem_alterar_custo(self):
        self.dar_entrada(10, preco="5.00")
        venda = self.criar_venda(quantidade=2)
        registrar_cmv(venda)
        from comercial.views.views_vendas import estornar_venda
        estornar_venda(venda)
        self.assertEqual(self.estoque().quantidade, Decimal("10"))
        self.assertEqual(self.estoque().preco_medio, Decimal("5.00"))
        self.assertFalse(FinanceiroReceber.objects.filter(
            content_type=ContentType.objects.get_for_model(Venda), object_id=venda.id,
        ).exists())


class FormularioVendaTests(BaseComercialTest):
    def test_lista_so_produtos_com_estoque(self):
        from comercial.forms import VendaItemForm
        sem_estoque = Produto.objects.create(codor="P2", descricao="Sem estoque", unidade="UN")
        self.dar_entrada(5)
        opcoes = list(VendaItemForm().fields["produto"].queryset)
        self.assertIn(self.produto, opcoes)
        self.assertNotIn(sem_estoque, opcoes)

    def test_item_salvo_mantem_produto_sem_estoque(self):
        from comercial.forms import VendaItemForm
        self.dar_entrada(2)
        venda = self.criar_venda(quantidade=2)
        registrar_cmv(venda)
        self.assertEqual(self.estoque().quantidade, Decimal("0"))
        form = VendaItemForm(instance=venda.itens.first())
        self.assertIn(self.produto, list(form.fields["produto"].queryset))


class SignalsTests(BaseComercialTest):
    def test_produto_novo_tem_um_estoque(self):
        self.assertEqual(Estoque.objects.filter(produto=self.produto).count(), 1)


def nfe_xml(chave="35261012345678000199550010000012341000012345", numero="1234", cstat="100",
            dest="98765432000110", itens=None, protocolo=True, emit_cnpj="12345678000199",
            prod_extra="", imposto="", cobr="", vnf=None):
    itens = itens or [("A1", "7891234567895", "Parafuso 3mm", "CX", "2.0000", "50.0000000000")]
    dets = "".join(
        f'<det nItem="{n}"><prod><cProd>{c}</cProd><cEAN>{e}</cEAN><xProd>{d}</xProd>'
        f'<NCM>73181500</NCM><uCom>{u}</uCom><qCom>{q}</qCom><vUnCom>{v}</vUnCom>{prod_extra}</prod>'
        f'{imposto}</det>'
        for n, (c, e, d, u, q, v) in enumerate(itens, 1)
    )
    nfe = (
        f'<NFe><infNFe Id="NFe{chave}" versao="4.00"><ide><nNF>{numero}</nNF>'
        f'<dhEmi>2026-10-10T10:00:00-03:00</dhEmi><tpAmb>1</tpAmb></ide>'
        f'<emit><CNPJ>{emit_cnpj}</CNPJ><xNome>Distribuidora X</xNome></emit>'
        f'<dest><CNPJ>{dest}</CNPJ></dest>{dets}'
        + (f'<total><ICMSTot><vNF>{vnf}</vNF></ICMSTot></total>' if vnf else '')
        + f'{cobr}</infNFe></NFe>'
    )
    prot = (
        f'<protNFe><infProt><chNFe>{chave}</chNFe><cStat>{cstat}</cStat>'
        f'<xMotivo>Autorizado o uso da NF-e</xMotivo></infProt></protNFe>'
    ) if protocolo else ""
    corpo = f'<nfeProc xmlns="http://www.portalfiscal.inf.br/nfe">{nfe}{prot}</nfeProc>' if protocolo \
        else nfe.replace("<NFe>", '<NFe xmlns="http://www.portalfiscal.inf.br/nfe">')
    return ('<?xml version="1.0" encoding="UTF-8"?>' + corpo).encode("utf-8")


class ImportacaoXmlTests(BaseComercialTest):
    def importar(self, conteudo, nome="nota.xml"):
        from django.core.files.uploadedfile import SimpleUploadedFile
        return self.client.post(
            reverse("comercial:compras_importar"),
            {"arquivo": SimpleUploadedFile(nome, conteudo, content_type="text/xml")},
        )

    def mensagens(self, resp):
        return [str(m) for m in resp.wsgi_request._messages]

    def test_importa_nota_e_cria_fornecedor_pelo_cnpj(self):
        resp = self.importar(nfe_xml())
        compra = Compra.objects.get()
        self.assertRedirects(resp, reverse("comercial:vincular_itens", args=[compra.id]))
        self.assertEqual(compra.chave_acesso, "35261012345678000199550010000012341000012345")
        self.assertEqual(compra.fornecedor.documento, "12.345.678/0001-99")
        self.assertEqual(compra.fornecedor.tipo, "FORNECEDOR")
        self.assertEqual(compra.valor_total, Decimal("100.00"))
        item = compra.itens.get()
        self.assertEqual((item.codigo_fornecedor, item.ean, item.ncm, item.unidade_fornecedor),
                         ("A1", "7891234567895", "73181500", "CX"))
        self.assertEqual(item.status, "pendente")

    def test_usa_fornecedor_existente_com_cnpj_formatado(self):
        existente = Contato.objects.create(nome="Distribuidora", tipo="FORNECEDOR", documento="12.345.678/0001-99")
        self.importar(nfe_xml())
        self.assertEqual(Compra.objects.get().fornecedor, existente)

    def test_bloqueia_nota_repetida_pela_chave(self):
        self.importar(nfe_xml())
        resp = self.importar(nfe_xml(numero="9999"))
        self.assertEqual(Compra.objects.count(), 1)
        self.assertTrue(any("já foi importada" in m for m in self.mensagens(resp)))

    def test_recusa_xml_sem_protocolo(self):
        resp = self.importar(nfe_xml(protocolo=False))
        self.assertEqual(Compra.objects.count(), 0)
        self.assertTrue(any("protocolo" in m for m in self.mensagens(resp)))

    def test_recusa_nota_nao_autorizada(self):
        self.importar(nfe_xml(cstat="110"))
        self.assertEqual(Compra.objects.count(), 0)

    def test_recusa_nota_de_outro_destinatario(self):
        with self.settings(EMPRESA_CNPJ="11111111000111"):
            resp = self.importar(nfe_xml())
        self.assertEqual(Compra.objects.count(), 0)
        self.assertTrue(any("outro destinatário" in m for m in self.mensagens(resp)))

    def test_vincula_automatico_pelo_ean(self):
        self.produto.ean = "7891234567895"
        self.produto.save()
        self.importar(nfe_xml())
        item = CompraItem.objects.get()
        self.assertEqual((item.produto, item.status), (self.produto, "vinculado"))

    def test_lembra_vinculo_e_fator_na_proxima_nota(self):
        self.importar(nfe_xml())
        compra = Compra.objects.get()
        item = compra.itens.get()
        self.client.post(reverse("comercial:vincular_itens", args=[compra.id]), {
            f"produto_{item.id}": self.produto.id, f"fator_{item.id}": "50",
        })
        self.importar(nfe_xml(chave="35261012345678000199550010000012351000012346", numero="1235"))
        novo = Compra.objects.get(numero_nota="1235").itens.get()
        self.assertEqual(novo.produto, self.produto)
        self.assertEqual(novo.fator_conversao, Decimal("50"))
        self.assertEqual(novo.status, "vinculado")

    def test_fator_converte_quantidade_e_custo_no_estoque(self):
        self.importar(nfe_xml())
        compra = Compra.objects.get()
        item = compra.itens.get()
        self.client.post(reverse("comercial:vincular_itens", args=[compra.id]), {
            f"produto_{item.id}": self.produto.id, f"fator_{item.id}": "50",
        })
        self.client.post(reverse("comercial:compras_finalizar_avista", args=[compra.id]))
        estoque = self.estoque()
        self.assertEqual(estoque.quantidade, Decimal("100"))
        self.assertEqual(estoque.preco_medio, Decimal("1.00"))
        self.assertEqual(FinanceiroPagar.objects.get().valor, Decimal("100.00"))

    def test_fator_invalido_nao_salva(self):
        self.importar(nfe_xml())
        compra = Compra.objects.get()
        item = compra.itens.get()
        self.client.post(reverse("comercial:vincular_itens", args=[compra.id]), {
            f"produto_{item.id}": self.produto.id, f"fator_{item.id}": "0",
        })
        item.refresh_from_db()
        self.assertEqual(item.status, "pendente")

    def test_cria_produto_novo_a_partir_do_item(self):
        self.importar(nfe_xml(itens=[("B7", "SEM GTIN", "Cola branca 1kg", "KG", "3.5", "10.00")]))
        compra = Compra.objects.get()
        item = compra.itens.get()
        resp = self.client.post(reverse("comercial:vincular_itens", args=[compra.id]), {
            f"produto_{item.id}": "novo", f"fator_{item.id}": "1",
        })
        self.assertRedirects(resp, reverse("comercial:compras_confirmar", args=[compra.id]))
        item.refresh_from_db()
        self.assertEqual(item.status, "novo_produto")
        self.assertEqual((item.produto.codor, item.produto.descricao, item.produto.unidade, item.produto.ncm),
                         ("B7", "Cola branca 1kg", "KG", "73181500"))
        self.assertEqual(item.ean, "")

    def test_telas_de_vinculo_e_confirmacao_abrem(self):
        self.importar(nfe_xml())
        compra = Compra.objects.get()
        resp = self.client.get(reverse("comercial:vincular_itens", args=[compra.id]))
        self.assertContains(resp, "Distribuidora X")
        item = compra.itens.get()
        self.client.post(reverse("comercial:vincular_itens", args=[compra.id]), {
            f"produto_{item.id}": self.produto.id, f"fator_{item.id}": "50",
        })
        resp = self.client.get(reverse("comercial:compras_confirmar", args=[compra.id]))
        self.assertContains(resp, "100 UN")

    def test_compra_finalizada_nao_permite_revincular(self):
        self.importar(nfe_xml())
        compra = Compra.objects.get()
        compra.confirmada = True
        compra.save()
        resp = self.client.get(reverse("comercial:vincular_itens", args=[compra.id]))
        self.assertEqual(resp.status_code, 302)


IMPOSTO_ST = (
    "<imposto><ICMS><ICMS10><vICMS>12.00</vICMS><vICMSST>8.00</vICMSST><vFCPST>2.00</vFCPST></ICMS10></ICMS>"
    "<IPI><IPITrib><vIPI>5.00</vIPI></IPITrib></IPI>"
    "<PIS><PISAliq><vPIS>1.65</vPIS></PISAliq></PIS><COFINS><COFINSAliq><vCOFINS>7.60</vCOFINS></COFINSAliq></COFINS></imposto>"
)
PROD_DESPESAS = "<vFrete>10.00</vFrete><vSeg>1.00</vSeg><vDesc>6.00</vDesc><vOutro>4.00</vOutro>"
DUPLICATAS = (
    "<cobr><dup><nDup>001</nDup><dVenc>2026-11-10</dVenc><vDup>60.00</vDup></dup>"
    "<dup><nDup>002</nDup><dVenc>2026-12-10</dVenc><vDup>64.00</vDup></dup></cobr>"
)


class ImportacaoXmlCustoTests(BaseComercialTest):
    importar = ImportacaoXmlTests.importar
    mensagens = ImportacaoXmlTests.mensagens

    def importar_vinculado(self, **kwargs):
        self.importar(nfe_xml(**kwargs))
        compra = Compra.objects.get()
        item = compra.itens.get()
        self.client.post(reverse("comercial:vincular_itens", args=[compra.id]), {
            f"produto_{item.id}": self.produto.id, f"fator_{item.id}": "50",
        })
        return compra

    def test_total_da_compra_inclui_despesas_ipi_e_st(self):
        # 100 de produtos + 10 frete + 1 seguro + 4 outras - 6 desconto + 5 IPI + 10 ST/FCP-ST
        compra = self.importar_vinculado(prod_extra=PROD_DESPESAS, imposto=IMPOSTO_ST, vnf="124.00")
        self.assertEqual(compra.valor_total, Decimal("124.00"))
        item = compra.itens.get()
        self.assertEqual((item.valor_icms, item.valor_pis, item.valor_cofins),
                         (Decimal("12.00"), Decimal("1.65"), Decimal("7.60")))

    def test_custo_no_estoque_inclui_despesas(self):
        compra = self.importar_vinculado(prod_extra=PROD_DESPESAS, imposto=IMPOSTO_ST)
        self.client.post(reverse("comercial:compras_finalizar_avista", args=[compra.id]))
        estoque = self.estoque()
        self.assertEqual(estoque.quantidade, Decimal("100"))
        self.assertEqual(estoque.preco_medio, Decimal("1.24"))
        self.assertEqual(FinanceiroPagar.objects.get().valor, Decimal("124.00"))

    def test_creditos_abatem_do_custo(self):
        compra = self.importar_vinculado(prod_extra=PROD_DESPESAS, imposto=IMPOSTO_ST)
        with self.settings(COMPRA_CREDITOS={"ICMS", "PIS", "COFINS"}):
            self.client.post(reverse("comercial:compras_finalizar_avista", args=[compra.id]))
        # 124 - 12 - 1,65 - 7,60 = 102,75 por 100 UN
        self.assertEqual(self.estoque().preco_medio, Decimal("1.03"))
        self.assertEqual(FinanceiroPagar.objects.get().valor, Decimal("124.00"))

    def test_aviso_quando_total_da_nota_difere(self):
        resp = self.importar(nfe_xml(vnf="150.00"))
        self.assertTrue(any("diferente da soma" in m for m in self.mensagens(resp)))

    def test_finaliza_pelas_duplicatas_da_nota(self):
        compra = self.importar_vinculado(prod_extra=PROD_DESPESAS, imposto=IMPOSTO_ST, cobr=DUPLICATAS)
        self.assertTrue(compra.duplicatas_conferem)
        resp = self.client.get(reverse("comercial:compras_confirmar", args=[compra.id]))
        self.assertContains(resp, "Conforme as duplicatas da nota (2)")
        self.client.post(reverse("comercial:compras_confirmar", args=[compra.id]), {"forma_pagamento": "duplicatas"})
        titulos = list(FinanceiroPagar.objects.order_by("data_vencimento").values_list("data_vencimento", "valor"))
        self.assertEqual(titulos, [(date(2026, 11, 10), Decimal("60.00")), (date(2026, 12, 10), Decimal("64.00"))])
        compra.refresh_from_db()
        self.assertTrue(compra.confirmada)
        self.assertEqual(self.estoque().quantidade, Decimal("100"))

    def test_duplicatas_que_nao_conferem_nao_sao_usadas(self):
        compra = self.importar_vinculado(cobr=DUPLICATAS)  # total 100, duplicatas 124
        self.assertFalse(compra.duplicatas_conferem)
        self.client.post(reverse("comercial:compras_finalizar_duplicatas", args=[compra.id]))
        self.assertEqual(FinanceiroPagar.objects.count(), 0)
        compra.refresh_from_db()
        self.assertFalse(compra.confirmada)

    def test_compra_manual_continua_igual(self):
        compra = self.criar_compra(quantidade=10, preco="5.00")
        self.assertEqual(compra.valor_total, Decimal("50.00"))
        self.client.post(reverse("comercial:compras_finalizar_avista", args=[compra.id]))
        self.assertEqual(self.estoque().preco_medio, Decimal("5.00"))


IMPOSTO_FISCAL = (
    "<imposto><ICMS><ICMS10><orig>0</orig><CST>10</CST><vBC>100.00</vBC><pICMS>12.0000</pICMS>"
    "<vICMS>12.00</vICMS><vBCST>140.00</vBCST><vICMSST>8.00</vICMSST></ICMS10></ICMS>"
    "<IPI><IPITrib><CST>50</CST><pIPI>5.0000</pIPI><vIPI>5.00</vIPI></IPITrib></IPI>"
    "<PIS><PISAliq><CST>01</CST><vPIS>1.65</vPIS></PISAliq></PIS>"
    "<COFINS><COFINSAliq><CST>01</CST><vCOFINS>7.60</vCOFINS></COFINSAliq></COFINS></imposto>"
)


class ImportacaoXmlFiscalTests(BaseComercialTest):
    importar = ImportacaoXmlTests.importar

    def test_guarda_classificacao_fiscal_do_item(self):
        self.importar(nfe_xml(prod_extra="<CFOP>5405</CFOP><CEST>1200100</CEST>", imposto=IMPOSTO_FISCAL))
        item = CompraItem.objects.get()
        self.assertEqual(
            (item.cfop, item.cest, item.origem, item.cst_icms, item.cst_pis, item.cst_cofins),
            ("5405", "1200100", "0", "10", "01", "01"),
        )
        self.assertEqual((item.base_icms, item.aliquota_icms, item.base_icms_st, item.aliquota_ipi),
                         (Decimal("100.00"), Decimal("12"), Decimal("140.00"), Decimal("5")))

    def test_csosn_do_simples(self):
        imposto = "<imposto><ICMS><ICMSSN102><orig>2</orig><CSOSN>102</CSOSN></ICMSSN102></ICMS></imposto>"
        self.importar(nfe_xml(imposto=imposto))
        item = CompraItem.objects.get()
        self.assertEqual((item.origem, item.cst_icms), ("2", "102"))

    def test_produto_novo_recebe_cest(self):
        self.importar(nfe_xml(prod_extra="<CEST>1200100</CEST>"))
        compra = Compra.objects.get()
        item = compra.itens.get()
        self.client.post(reverse("comercial:vincular_itens", args=[compra.id]), {f"produto_{item.id}": "novo"})
        item.refresh_from_db()
        self.assertEqual(item.produto.cest, "1200100")

    def test_baixar_xml_da_compra(self):
        self.importar(nfe_xml())
        compra = Compra.objects.get()
        resp = self.client.get(reverse("comercial:compra_xml", args=[compra.id]))
        self.assertEqual(resp.status_code, 200)
        self.assertIn(compra.chave_acesso, resp["Content-Disposition"])
        self.assertIn(b"<nfeProc", resp.content)
        detalhe = self.client.get(reverse("comercial:compra_detalhe", args=[compra.id]))
        self.assertContains(detalhe, "Baixar XML")

    def test_reprocessar_preenche_itens_antigos_sem_mudar_valores(self):
        from django.core.management import call_command
        self.importar(nfe_xml(prod_extra="<CFOP>5405</CFOP>", imposto=IMPOSTO_FISCAL))
        compra = Compra.objects.get()
        # Simula compra importada antes desta versão
        CompraItem.objects.update(cfop="", cst_icms="", valor_icms=0, aliquota_icms=0)
        total_antes = compra.valor_total
        call_command("reprocessar_fiscal_nfe", stdout=io.StringIO())
        item = CompraItem.objects.get()
        self.assertEqual((item.cfop, item.cst_icms, item.valor_icms), ("5405", "10", Decimal("12.00")))
        compra.refresh_from_db()
        self.assertEqual(compra.valor_total, total_antes)


class CorrecaoCompraNfeTests(BaseComercialTest):
    importar = ImportacaoXmlTests.importar

    def test_total_usa_valor_dos_produtos_da_nota(self):
        # 3 x 3,3333 = 9,9999, mas a nota informa vProd 10,00
        self.importar(nfe_xml(itens=[("A1", "", "Item", "UN", "3", "3.3333")], prod_extra="<vProd>10.00</vProd>"))
        self.assertEqual(Compra.objects.get().valor_total, Decimal("10.00"))

    def test_corrige_compra_importada_antes_da_etapa_b(self):
        from django.core.management import call_command
        self.importar(nfe_xml(prod_extra="<vProd>100.00</vProd>" + PROD_DESPESAS, imposto=IMPOSTO_ST))
        compra = Compra.objects.get()
        item = compra.itens.get()
        self.client.post(reverse("comercial:vincular_itens", args=[compra.id]), {
            f"produto_{item.id}": self.produto.id, f"fator_{item.id}": "50",
        })
        # Simula a importação antiga: sem despesas, impostos e desconto
        CompraItem.objects.update(valor_frete=0, valor_seguro=0, valor_outras=0, valor_desconto=0,
                                  valor_ipi=0, valor_icms_st=0)
        compra.atualizar_valor_total()
        self.client.post(reverse("comercial:compras_finalizar_parcelado", args=[compra.id]), {
            "parcelas": 2, "dias_entre_parcelas": 30, "data_inicial": "2026-11-01",
        })
        self.assertEqual(self.estoque().preco_medio, Decimal("1.00"))

        call_command("corrigir_compra_nfe", compra.id, stdout=io.StringIO())
        self.assertEqual(self.estoque().preco_medio, Decimal("1.00"))  # sem --aplicar nada muda

        call_command("corrigir_compra_nfe", compra.id, "--aplicar", stdout=io.StringIO())
        compra.refresh_from_db()
        self.assertEqual(compra.valor_total, Decimal("124.00"))
        self.assertEqual(self.estoque().preco_medio, Decimal("1.24"))
        self.assertEqual(self.estoque().quantidade, Decimal("100"))
        self.assertEqual(sorted(FinanceiroPagar.objects.values_list("valor", flat=True)),
                         [Decimal("62.00"), Decimal("62.00")])


class VendaDescontoTests(BaseComercialTest):
    def test_desconto_e_acrescimo_da_venda_entram_no_total_e_no_receber(self):
        self.dar_entrada()
        venda = self.criar_venda()  # 2 × 20
        self.post_editar_venda(venda, 2, desconto="5.00", acrescimo="1.50")
        venda.refresh_from_db()
        self.assertEqual(venda.status, "finalizada")
        self.assertEqual(venda.total, Decimal("36.50"))
        titulo = FinanceiroReceber.objects.get(origem="VENDA", object_id=venda.id)
        self.assertEqual(titulo.valor, Decimal("36.50"))

    def test_desconto_maior_que_os_itens_e_recusado(self):
        self.dar_entrada()
        venda = self.criar_venda()
        resp = self.post_editar_venda(venda, 2, desconto="50.00")
        self.assertContains(resp, "maior que o total dos itens")
        venda.refresh_from_db()
        self.assertEqual(venda.status, "rascunho")
        self.assertEqual(venda.desconto, Decimal("0"))
        self.assertFalse(FinanceiroReceber.objects.filter(origem="VENDA", object_id=venda.id).exists())


class CorrigirCMVTests(BaseComercialTest):
    def test_cria_cmv_que_falta_a_partir_da_saida(self):
        from django.core.management import call_command
        from comercial.models import CMVItem
        self.dar_entrada(preco="4.00")
        venda = self.criar_venda()
        venda.status = "finalizada"
        venda.save()
        MovimentacaoEstoque.objects.create(produto=self.produto, tipo="SAIDA", quantidade=2,
                                           origem="VENDA", referencia_id=venda.id)
        call_command("corrigir_cmv", stdout=io.StringIO())
        self.assertFalse(CMVItem.objects.exists())  # sem --aplicar não grava
        call_command("corrigir_cmv", aplicar=True, stdout=io.StringIO())
        cmv = CMVItem.objects.get()
        self.assertEqual(cmv.total_cmv, Decimal("8.00"))
        venda.refresh_from_db()
        self.assertEqual(venda.cmv, Decimal("8.00"))


class LeitorCodigoBarrasTests(BaseComercialTest):
    # Leitor de código de barras da tela de venda
    def ler(self, codigo):
        return self.client.get(reverse("comercial:api_produto_codigo"), {"codigo": codigo})

    def test_encontra_pelo_ean(self):
        self.produto.ean = "7891234567895"
        self.produto.save()
        self.dar_entrada(3)
        self.produto.refresh_from_db()
        dados = self.ler(" 7891234567895 ").json()
        self.assertEqual(dados["id"], self.produto.id)
        self.assertEqual(dados["preco"], float(self.produto.preco_venda))
        self.assertEqual(dados["estoque"], 3)

    def test_encontra_pelo_ean_da_nota_do_fornecedor(self):
        from comercial.models import ProdutoFornecedor
        ProdutoFornecedor.objects.create(fornecedor=self.fornecedor, codigo_fornecedor="A1",
                                         ean="7890000000017", produto=self.produto)
        self.assertEqual(self.ler("7890000000017").json()["id"], self.produto.id)

    def test_ean_da_caixa_nao_vale_como_unidade(self):
        from comercial.models import ProdutoFornecedor
        ProdutoFornecedor.objects.create(fornecedor=self.fornecedor, codigo_fornecedor="CX",
                                         ean="7890000000024", produto=self.produto, fator_conversao=12)
        self.assertEqual(self.ler("7890000000024").status_code, 404)

    def test_sem_ean_usa_o_codigo_interno(self):
        self.assertEqual(self.ler("p1").json()["id"], self.produto.id)

    def test_codigo_desconhecido(self):
        resposta = self.ler("999")
        self.assertEqual(resposta.status_code, 404)
        self.assertIn("999", resposta.json()["erro"])

    def test_codigo_em_dois_produtos(self):
        Produto.objects.create(codor="P1", descricao="Outro com o mesmo código", unidade="UN")
        self.assertEqual(self.ler("P1").status_code, 409)

    def test_tela_de_venda_tem_leitor_e_cliente_rapido(self):
        html = self.client.get(reverse("comercial:venda_create")).content.decode()
        self.assertIn('id="leitor-codigo"', html)
        self.assertIn('id="modalNovoCliente"', html)
        self.assertIn(reverse("comercial:api_produto_codigo"), html)


class EscolherItemVendaTests(BaseComercialTest):
    # Modal "Escolher item" da tela de venda
    def listar(self):
        return self.client.get(reverse("comercial:api_itens_venda")).json()

    def test_so_lista_produtos_com_estoque(self):
        self.dar_entrada(4)
        Produto.objects.create(codor="P2", descricao="Sem estoque", unidade="UN")
        zerado = Produto.objects.create(codor="P3", descricao="Estoque zerado", unidade="UN")
        Estoque.objects.create(produto=zerado, quantidade=0)
        produtos = self.listar()["produtos"]
        self.assertEqual([p["id"] for p in produtos], [self.produto.id])
        self.assertEqual(produtos[0]["estoque"], 4)
        self.assertEqual(produtos[0]["codigo"], "P1")

    def test_lista_servicos_com_categoria(self):
        from cadastros.models import CategoriaServico, Servico
        iluminacao = CategoriaServico.objects.create(nome="Iluminação", ordem=1)
        CategoriaServico.objects.create(nome="Vazia", ordem=2)
        Servico.objects.create(codsv="SV001", descricao="Instalar luminária", unidade="UN",
                               preco_servico=Decimal("80.00"), categoria=iluminacao)
        Servico.objects.create(codsv="SV002", descricao="Visita técnica", unidade="UN")
        dados = self.listar()
        self.assertEqual([c["nome"] for c in dados["categorias"]], ["Iluminação"])
        self.assertEqual([(s["codigo"], s["categoria"], s["preco"]) for s in dados["servicos"]],
                         [("SV001", iluminacao.id, 80.0), ("SV002", None, 0.0)])

    def test_tela_de_venda_tem_coluna_item_e_modal(self):
        html = self.client.get(reverse("comercial:venda_create")).content.decode()
        self.assertIn('id="modalEscolherItem"', html)
        self.assertIn(reverse("comercial:api_itens_venda"), html)
        self.assertIn('class="btn btn-outline-secondary w-100 text-start item-escolher"', html)
        self.assertNotIn("select2-produto", html)

    def test_editar_venda_mostra_o_item_gravado(self):
        self.dar_entrada(5)
        venda = self.criar_venda(quantidade=2)
        html = self.client.get(reverse("comercial:venda_editar", args=[venda.id])).content.decode()
        self.assertIn(f'<option value="{self.produto.id}" selected>P1 - Produto 1</option>', html)


    def _venda_com_produto_e_servico(self):
        from cadastros.models import Servico
        self.dar_entrada(5)
        venda = self.criar_venda(quantidade=2)
        servico = Servico.objects.create(codsv="SV001", descricao="Instalar tomada", unidade="UN")
        VendaItem.objects.create(venda=venda, servico=servico, quantidade=1,
                                 preco_unitario=Decimal("65.00"))
        return venda

    def test_detalhe_da_venda_tem_coluna_item_sem_none(self):
        venda = self._venda_com_produto_e_servico()
        html = self.client.get(reverse("comercial:venda_detalhe", args=[venda.id])).content.decode()
        self.assertIn("<th>Item</th>", html)
        self.assertNotIn("<th>Produto</th>", html)
        self.assertNotIn("<th>Serviço</th>", html)
        self.assertIn("P1 - Produto 1", html)
        self.assertIn("SV001 - Instalar tomada", html)
        self.assertNotIn("None", html)
        # Mercadorias e serviços em blocos separados, com subtotal
        self.assertIn('<h5 class="mt-3 mb-2">Mercadorias</h5>', html)
        self.assertIn('<h5 class="mt-3 mb-2">Serviços</h5>', html)
        self.assertLess(html.index("P1 - Produto 1"), html.index('<h5 class="mt-3 mb-2">Serviços</h5>'))
        self.assertLess(html.index('<h5 class="mt-3 mb-2">Serviços</h5>'), html.index("SV001 - Instalar tomada"))
        grupos = self.client.get(reverse("comercial:venda_detalhe", args=[venda.id])).context["grupos"]
        self.assertEqual(grupos["subtotal_mercadorias"], Decimal("40.00"))
        self.assertEqual(grupos["subtotal_servicos"], Decimal("65.00"))

    def test_venda_so_com_produtos_nao_mostra_bloco_servicos(self):
        self.dar_entrada(5)
        venda = self.criar_venda(quantidade=2)
        for nome in ("venda_detalhe", "venda_recibo"):
            html = self.client.get(reverse(f"comercial:{nome}", args=[venda.id])).content.decode()
            self.assertIn('<h5 class="mt-3 mb-2">Mercadorias</h5>', html)
            self.assertNotIn('<h5 class="mt-3 mb-2">Serviços</h5>', html)

    def test_recibo_mostra_item_sem_none(self):
        venda = self._venda_com_produto_e_servico()
        html = self.client.get(reverse("comercial:venda_recibo", args=[venda.id])).content.decode()
        self.assertIn("P1 - Produto 1", html)
        self.assertIn("SV001 - Instalar tomada", html)
        self.assertIn("Subtotal mercadorias", html)
        self.assertIn("Subtotal serviços", html)
        self.assertNotIn("None", html)

class CorrigirSaldosEstoqueTests(TestCase):
    def test_simula_e_depois_corrige_saldo_dobrado(self):
        from io import StringIO
        from django.core.management import call_command
        from cadastros.models import Produto
        from comercial.models import Estoque, MovimentacaoEstoque
        produto = Produto.objects.create(codor="D1", descricao="Dobrado", unidade="UN")
        MovimentacaoEstoque.objects.create(produto=produto, tipo="ENTRADA", quantidade=3,
                                           preco=Decimal("10.00"), origem="Compra")
        Estoque.objects.filter(produto=produto).update(quantidade=6)  # saldo gravado em dobro

        call_command("corrigir_saldos_estoque", stdout=StringIO())
        self.assertEqual(Estoque.objects.get(produto=produto).quantidade, 6)  # só simulou

        saida = StringIO()
        call_command("corrigir_saldos_estoque", "--aplicar", stdout=saida)
        self.assertEqual(Estoque.objects.get(produto=produto).quantidade, 3)
        self.assertIn("1 produto(s) corrigido(s)", saida.getvalue())


class PosVendaEMetaTests(TestCase):
    def setUp(self):
        from core.tests import usuario
        self.usuario = usuario
        self.cliente = Contato.objects.create(nome="Cliente", tipo="CLIENTE", telefone="1199")
        self.outro = Contato.objects.create(nome="Outro", tipo="CLIENTE")
        self.venda = Venda.objects.create(cliente=self.cliente, status="finalizada")

    def test_registrar_a_partir_da_venda(self):
        from comercial.models import PosVenda
        self.client.force_login(self.usuario("vend", "Vendedor"))
        url = reverse("comercial:posvenda_criar")
        resp = self.client.get(f"{url}?venda={self.venda.id}")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context["form"].initial, {"venda": self.venda.pk, "cliente": self.cliente.pk})
        dados = {"cliente": self.cliente.pk, "venda": self.venda.pk, "tipo": "devolucao", "data": "28/10/2026",
                 "descricao": "Quer devolver o cabo", "retorno": "", "status": "aberto", "solucao": ""}
        resp = self.client.post(url, dados)
        self.assertRedirects(resp, reverse("comercial:posvenda_list"))
        registro = PosVenda.objects.get()
        self.assertEqual((registro.usuario.username, registro.resolvido_em), ("vend", None))

        # Venda de outro cliente e resolvido sem solução não passam
        resp = self.client.post(url, {**dados, "cliente": self.outro.pk})
        self.assertIn("venda", resp.context["form"].errors)
        resp = self.client.post(reverse("comercial:posvenda_editar", args=[registro.pk]), {**dados, "status": "resolvido"})
        self.assertIn("solucao", resp.context["form"].errors)

        # Resolvido guarda a data; reaberto, perde
        self.client.post(reverse("comercial:posvenda_editar", args=[registro.pk]), {**dados, "status": "resolvido", "solucao": "Trocado"})
        registro.refresh_from_db()
        self.assertIsNotNone(registro.resolvido_em)
        self.assertContains(self.client.get(reverse("comercial:posvenda_list") + "?status=resolvido"), "Trocado")

    def test_metas(self):
        from comercial.models import MetaFaturamento
        self.client.force_login(self.usuario("vend", "Vendedor"))
        self.assertEqual(self.client.get(reverse("comercial:meta_list")).status_code, 403)  # meta é do gerente
        self.client.force_login(self.usuario("ger", "Gerente"))
        resp = self.client.post(reverse("comercial:meta_criar"), {"mes": "2026-11", "valor": "15000.00"})
        self.assertRedirects(resp, reverse("comercial:meta_list"))
        self.assertEqual(MetaFaturamento.objects.get().mes, date(2026, 11, 1))
        resp = self.client.post(reverse("comercial:meta_criar"), {"mes": "2026-11", "valor": "1.00"})
        self.assertIn("mes", resp.context["form"].errors)  # um mês, uma meta
        resp = self.client.post(reverse("comercial:meta_criar"), {"mes": "2026-12", "valor": "0"})
        self.assertIn("valor", resp.context["form"].errors)


class DevolucaoVendaTests(BaseComercialTest):
    # Venda de 2 x R$ 20,00 com custo R$ 5,00, finalizada à vista (título de R$ 40,00 em aberto)
    def setUp(self):
        super().setUp()
        from financeiro.models import Caixa
        self.caixa = Caixa.objects.create(nome="Caixa Principal", saldo_inicial=Decimal("100.00"))
        self.dar_entrada(10, preco="5.00")
        self.venda = self.criar_venda(quantidade=2)
        self.post_editar_venda(self.venda, 2)
        self.venda.refresh_from_db()
        self.item = self.venda.itens.get()

    def devolver(self, quantidade, confirmar=True, estoque=True, acerto="reembolso", venda=None, **extra):
        venda = venda or self.venda
        dados = {"data": date.today().strftime("%d/%m/%Y"), "motivo": "defeito", "acerto": acerto,
                 "observacao": "", "nf_numero": "", "nf_chave": ""}
        for item in venda.itens.all():
            dados[f"qtd_{item.id}"] = "0"
            dados[f"estoque_{item.id}"] = "1"
        dados[f"qtd_{self.item.id}"] = str(quantidade)
        if not estoque:
            dados.pop(f"estoque_{self.item.id}")
        dados.update(extra)
        url = reverse("comercial:devolucao_venda_criar", args=[venda.id])
        resp = self.client.post(url, dados)
        if confirmar and resp.status_code == 200 and resp.context["plano"]:
            resp = self.client.post(url, {**dados, "confirmar": "1"})
        return resp

    def titulo(self):
        return FinanceiroReceber.objects.get(object_id=self.venda.id, origem="VENDA")

    def test_resumo_antes_de_confirmar_nao_grava(self):
        from comercial.models import Devolucao
        resp = self.devolver(1, confirmar=False)
        self.assertEqual(resp.context["plano"]["valor_total"], Decimal("20.00"))
        self.assertContains(resp, "Confirmar devolução")
        self.assertFalse(Devolucao.objects.exists())
        self.assertEqual(self.estoque().quantidade, Decimal("8"))

    def test_parcial_volta_ao_estoque_e_abate_parcela_em_aberto(self):
        from comercial.models import Devolucao
        resp = self.devolver(1)
        dev = Devolucao.objects.get()
        self.assertRedirects(resp, reverse("comercial:devolucao_detalhe", args=[dev.id]))
        self.assertEqual((dev.valor_total, dev.valor_custo, dev.valor_abatido, dev.valor_reembolso),
                         (Decimal("20.00"), Decimal("5.00"), Decimal("20.00"), Decimal("0")))
        self.assertEqual(self.estoque().quantidade, Decimal("9"))
        self.assertEqual(self.estoque().preco_medio, Decimal("5.00"))
        titulo = self.titulo()
        self.assertEqual((titulo.valor, titulo.status), (Decimal("20.00"), "pendente"))
        self.assertIn(f"devolução #{dev.id}", titulo.observacao)
        self.assertEqual(self.caixa.saldo_atual(), Decimal("100.00"))
        # A venda mostra a devolução e ainda deixa devolver o outro item
        resp = self.client.get(reverse("comercial:venda_detalhe", args=[self.venda.id]))
        self.assertEqual(resp.context["total_devolvido"], Decimal("20.00"))
        self.assertTrue(resp.context["pode_devolver"])

    def test_venda_ja_paga_reembolso_no_caixa(self):
        from comercial.models import Devolucao
        from financeiro.services import quitar_titulo
        quitar_titulo(self.titulo())
        self.assertEqual(self.caixa.saldo_atual(), Decimal("140.00"))
        self.devolver(2, acerto="reembolso")
        dev = Devolucao.objects.get()
        self.assertEqual((dev.valor_abatido, dev.valor_reembolso), (Decimal("0"), Decimal("40.00")))
        self.assertEqual(self.caixa.saldo_atual(), Decimal("100.00"))
        self.assertEqual(self.estoque().quantidade, Decimal("10"))
        # Tudo devolvido: não há mais o que devolver
        resp = self.client.get(reverse("comercial:venda_detalhe", args=[self.venda.id]))
        self.assertFalse(resp.context["pode_devolver"])

    def test_venda_ja_paga_credito_do_cliente(self):
        from comercial.models import Devolucao
        from financeiro.services import quitar_titulo
        quitar_titulo(self.titulo())
        self.devolver(1, acerto="credito")
        dev = Devolucao.objects.get()
        credito = FinanceiroPagar.objects.get(origem="DEVOLUCAO")
        self.assertEqual((credito.valor, credito.contato, credito.status), (Decimal("20.00"), self.cliente, "pendente"))
        self.assertEqual(dev.valor_credito, Decimal("20.00"))
        self.assertEqual(self.caixa.saldo_atual(), Decimal("140.00"))

    def test_produto_sem_revenda_vira_perda(self):
        from relatorios.services.dre_service import dre_por_periodo
        self.devolver(1, estoque=False)
        self.assertEqual(self.estoque().quantidade, Decimal("8"))
        self.assertEqual(
            sorted(MovimentacaoEstoque.objects.filter(origem__in=["DEVOLUCAO_VENDA", "PERDA_DEVOLUCAO"]).values_list("origem", flat=True)),
            ["DEVOLUCAO_VENDA", "PERDA_DEVOLUCAO"])
        dre = dre_por_periodo(date.today(), date.today())
        self.assertEqual(dre["perdas_devolucoes"], Decimal("5.00"))
        self.assertEqual(dre["cmv"], Decimal("5.00"))  # 10 das vendas - 5 devolvidos

    def test_nao_devolve_mais_que_o_vendido(self):
        from comercial.models import Devolucao
        resp = self.devolver(3)
        self.assertIn("só restam 2", resp.context["erro"])
        self.devolver(2)
        resp = self.devolver(1)
        self.assertRedirects(resp, reverse("comercial:venda_detalhe", args=[self.venda.id]), fetch_redirect_response=False)
        self.assertEqual(Devolucao.objects.count(), 1)

    def test_venda_paga_exige_reembolso_ou_credito(self):
        from comercial.models import Devolucao
        from financeiro.services import quitar_titulo
        quitar_titulo(self.titulo())
        resp = self.devolver(1, acerto="", confirmar=False)
        self.assertIn("acerto", resp.context["form"].errors)
        self.assertNotContains(resp, "Confirmar devolução")
        resp = self.devolver(1, acerto="")  # confirmando direto também não passa
        self.assertIn("reembolso ou crédito", resp.context["erro"])
        self.assertFalse(Devolucao.objects.exists())

    def test_rateio_do_desconto_da_venda(self):
        from comercial.models import Devolucao
        self.venda.desconto = Decimal("10.00")
        self.venda.atualizar_total()  # 40 - 10 = 30
        self.devolver(1)
        self.devolver(1)
        self.assertEqual([d.valor_total for d in Devolucao.objects.order_by("id")], [Decimal("15.00"), Decimal("15.00")])

    def test_cancelar_desfaz_estoque_e_parcela(self):
        from comercial.models import Devolucao
        self.devolver(1)
        dev = Devolucao.objects.get()
        resp = self.client.post(reverse("comercial:devolucao_cancelar", args=[dev.id]), {"motivo": "Lançada errada"})
        self.assertRedirects(resp, reverse("comercial:devolucao_detalhe", args=[dev.id]))
        dev.refresh_from_db()
        self.assertEqual((dev.status, dev.motivo_cancelamento), ("cancelada", "Lançada errada"))
        self.assertEqual(self.estoque().quantidade, Decimal("8"))
        self.assertEqual((self.titulo().valor, self.titulo().status), (Decimal("40.00"), "pendente"))
        # Cancelada não conta mais: pode devolver de novo os 2
        self.devolver(2)
        self.assertEqual(Devolucao.objects.filter(status="confirmada").count(), 1)

    def test_cancelar_desfaz_reembolso_e_credito(self):
        from comercial.models import Devolucao
        from financeiro.services import quitar_titulo
        quitar_titulo(self.titulo())
        self.devolver(1, acerto="reembolso")
        self.devolver(1, acerto="credito")
        reembolso, credito = Devolucao.objects.order_by("id")
        self.client.post(reverse("comercial:devolucao_cancelar", args=[reembolso.id]))
        self.assertEqual(self.caixa.saldo_atual(), Decimal("140.00"))
        self.client.post(reverse("comercial:devolucao_cancelar", args=[credito.id]))
        self.assertEqual(FinanceiroPagar.objects.get(origem="DEVOLUCAO").status, "cancelado")
        self.assertEqual(self.estoque().quantidade, Decimal("8"))

    def test_nao_cancela_se_a_parcela_abatida_ja_foi_recebida(self):
        from comercial.models import Devolucao
        from financeiro.services import quitar_titulo
        self.devolver(1)
        quitar_titulo(self.titulo())
        dev = Devolucao.objects.get()
        self.client.post(reverse("comercial:devolucao_cancelar", args=[dev.id]))
        dev.refresh_from_db()
        self.assertEqual(dev.status, "confirmada")
        self.assertEqual(self.estoque().quantidade, Decimal("9"))

    def test_nao_cancela_se_o_credito_ja_foi_pago(self):
        from comercial.models import Devolucao
        from financeiro.services import quitar_titulo
        quitar_titulo(self.titulo())
        self.devolver(1, acerto="credito")
        quitar_titulo(FinanceiroPagar.objects.get(origem="DEVOLUCAO"))
        dev = Devolucao.objects.get()
        self.client.post(reverse("comercial:devolucao_cancelar", args=[dev.id]))
        dev.refresh_from_db()
        self.assertEqual(dev.status, "confirmada")

    def test_venda_com_devolucao_nao_edita_nem_estorna(self):
        from comercial.views.views_vendas import estornar_venda
        self.devolver(1)
        resp = self.client.get(reverse("comercial:venda_editar", args=[self.venda.id]))
        self.assertRedirects(resp, reverse("comercial:venda_detalhe", args=[self.venda.id]))
        resp = self.client.get(reverse("comercial:venda_parcelamento", args=[self.venda.id]))
        self.assertRedirects(resp, reverse("comercial:venda_detalhe", args=[self.venda.id]))
        with self.assertRaises(ValueError):
            estornar_venda(self.venda)

    def test_venda_em_rascunho_nao_tem_devolucao(self):
        rascunho = self.criar_venda(quantidade=1)
        resp = self.client.get(reverse("comercial:devolucao_venda_criar", args=[rascunho.id]))
        self.assertRedirects(resp, reverse("comercial:venda_detalhe", args=[rascunho.id]), fetch_redirect_response=False)

    def test_nfe_de_devolucao_lida_do_xml(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from comercial.models import Devolucao
        chave = "4" * 44
        xml = (f'<nfeProc><NFe><infNFe Id="NFe{chave}"><ide><nNF>123</nNF><finNFe>4</finNFe></ide></infNFe></NFe>'
               f'<protNFe><infProt><chNFe>{chave}</chNFe></infProt></protNFe></nfeProc>').encode()
        dados = {"data": date.today().strftime("%d/%m/%Y"), "motivo": "defeito", "acerto": "reembolso",
                 f"qtd_{self.item.id}": "1", f"estoque_{self.item.id}": "1"}
        url = reverse("comercial:devolucao_venda_criar", args=[self.venda.id])
        resp = self.client.post(url, {**dados, "xml": SimpleUploadedFile("dev.xml", xml)})
        # O XML segue escondido na tela de confirmação
        self.assertEqual(resp.context["xml_texto"], xml.decode())
        self.client.post(url, {**dados, "xml_texto": xml.decode(), "confirmar": "1"})
        dev = Devolucao.objects.get()
        self.assertEqual((dev.nf_chave, dev.nf_numero), (chave, "123"))
        resp = self.client.get(reverse("comercial:devolucao_xml", args=[dev.id]))
        self.assertEqual(resp.content, xml)

    def test_lista_e_permissoes(self):
        from core.tests import usuario
        self.devolver(1)
        resp = self.client.get(reverse("comercial:devolucao_list"))
        self.assertEqual(resp.context["total"], Decimal("20.00"))
        url = reverse("comercial:devolucao_venda_criar", args=[self.venda.id])
        self.client.force_login(usuario("vend", "Vendedor"))
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertNotContains(self.client.get(reverse("comercial:venda_detalhe", args=[self.venda.id])), "Registrar devolução")
        self.client.force_login(usuario("ger", "Gerente"))
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.get(reverse("comercial:devolucao_list")).status_code, 200)


class DevolucaoCompraTests(BaseComercialTest):
    # Estoque com 10 a R$ 7,00 e compra de 10 a R$ 5,00 confirmada à vista: 20 a R$ 6,00, duplicata de R$ 50,00
    def setUp(self):
        super().setUp()
        from financeiro.models import Caixa
        self.caixa = Caixa.objects.create(nome="Caixa Principal", saldo_inicial=Decimal("100.00"))
        self.dar_entrada(10, preco="7.00")
        self.compra = self.criar_compra(quantidade=10, preco="5.00")
        self.client.post(reverse("comercial:compras_confirmar", args=[self.compra.id]), {"forma_pagamento": "avista"})
        self.compra.refresh_from_db()
        self.item = self.compra.itens.get()

    def devolver(self, quantidade, confirmar=True, acerto="reembolso", **extra):
        dados = {"data": date.today().strftime("%d/%m/%Y"), "motivo": "avaria", "acerto": acerto,
                 f"qtd_{self.item.id}": str(quantidade), **extra}
        url = reverse("comercial:devolucao_compra_criar", args=[self.compra.id])
        resp = self.client.post(url, dados)
        if confirmar and resp.status_code == 200 and resp.context["plano"]:
            resp = self.client.post(url, {**dados, "confirmar": "1"})
        return resp

    def duplicata(self):
        return FinanceiroPagar.objects.get(compra=self.compra, origem="COMPRA")

    def test_base(self):
        self.assertTrue(self.compra.confirmada)
        self.assertEqual((self.estoque().quantidade, self.estoque().preco_medio), (Decimal("20"), Decimal("6.00")))

    def test_sai_pelo_custo_da_compra_e_abate_duplicata(self):
        from comercial.models import Devolucao
        resp = self.devolver(4, confirmar=False)
        self.assertEqual(resp.context["plano"]["valor_total"], Decimal("20.00"))
        self.devolver(4)
        dev = Devolucao.objects.get()
        self.assertEqual((dev.tipo, dev.valor_total, dev.valor_custo, dev.valor_abatido), ("COMPRA", Decimal("20.00"), Decimal("20.00"), Decimal("20.00")))
        # (20 x 6,00 - 4 x 5,00) / 16 = 6,25
        self.assertEqual((self.estoque().quantidade, self.estoque().preco_medio), (Decimal("16"), Decimal("6.25")))
        self.assertEqual((self.duplicata().valor, self.duplicata().status), (Decimal("30.00"), "pendente"))
        # O recálculo pelo histórico chega ao mesmo preço médio
        self.estoque().recalcular_preco_medio()
        self.assertEqual(self.estoque().preco_medio, Decimal("6.25"))
        resp = self.client.get(reverse("comercial:compra_detalhe", args=[self.compra.id]))
        self.assertEqual(resp.context["total_devolvido"], Decimal("20.00"))
        self.assertContains(resp, "Registrar devolução ao fornecedor")

    def test_compra_paga_reembolso_ou_credito_com_fornecedor(self):
        from comercial.models import Devolucao
        from financeiro.services import quitar_titulo
        quitar_titulo(self.duplicata())
        self.assertEqual(self.caixa.saldo_atual(), Decimal("50.00"))
        self.devolver(2, acerto="reembolso")
        self.assertEqual(self.caixa.saldo_atual(), Decimal("60.00"))
        self.devolver(2, acerto="credito")
        credito = FinanceiroReceber.objects.get(origem="DEVOLUCAO")
        self.assertEqual((credito.valor, credito.cliente, credito.status), (Decimal("10.00"), self.fornecedor, "pendente"))
        self.assertEqual([d.acerto for d in Devolucao.objects.order_by("id")], ["reembolso", "credito"])

    def test_nao_devolve_mais_que_o_comprado_nem_o_que_nao_tem_no_estoque(self):
        resp = self.devolver(11)
        self.assertIn("só restam 10", resp.context["erro"])
        MovimentacaoEstoque.objects.create(produto=self.produto, tipo="SAIDA", quantidade=15, origem="AJUSTE")
        resp = self.devolver(6)
        self.assertIn("o estoque tem 5", resp.context["erro"])

    def test_fator_de_conversao(self):
        from comercial.models import Devolucao
        type(self.item).objects.filter(pk=self.item.pk).update(fator_conversao=2)  # a nota vem em caixas de 2
        self.devolver(1)
        dev = Devolucao.objects.get()
        self.assertEqual(dev.itens.get().quantidade, Decimal("2"))
        self.assertEqual(self.estoque().quantidade, Decimal("18"))

    def test_cancelar_volta_estoque_preco_medio_e_duplicata(self):
        from comercial.models import Devolucao
        from financeiro.services import quitar_titulo
        self.devolver(4)
        dev = Devolucao.objects.get()
        self.client.post(reverse("comercial:devolucao_cancelar", args=[dev.id]))
        dev.refresh_from_db()
        self.assertEqual(dev.status, "cancelada")
        self.assertEqual((self.estoque().quantidade, self.estoque().preco_medio), (Decimal("20"), Decimal("6.00")))
        self.assertEqual(self.duplicata().valor, Decimal("50.00"))
        # Com reembolso: o cancelamento tira de novo do caixa
        quitar_titulo(self.duplicata())
        self.devolver(2)
        dev = Devolucao.objects.get(status="confirmada")
        self.assertEqual(self.caixa.saldo_atual(), Decimal("60.00"))
        self.client.post(reverse("comercial:devolucao_cancelar", args=[dev.id]))
        self.assertEqual(self.caixa.saldo_atual(), Decimal("50.00"))

    def test_nao_cancela_se_o_credito_ja_foi_recebido(self):
        from comercial.models import Devolucao
        from financeiro.services import quitar_titulo
        quitar_titulo(self.duplicata())
        self.devolver(2, acerto="credito")
        quitar_titulo(FinanceiroReceber.objects.get(origem="DEVOLUCAO"))
        dev = Devolucao.objects.get()
        self.client.post(reverse("comercial:devolucao_cancelar", args=[dev.id]))
        dev.refresh_from_db()
        self.assertEqual(dev.status, "confirmada")

    def test_compra_nao_confirmada_e_permissao(self):
        from core.tests import usuario
        aberta = self.criar_compra()
        resp = self.client.get(reverse("comercial:devolucao_compra_criar", args=[aberta.id]))
        self.assertRedirects(resp, reverse("comercial:compra_detalhe", args=[aberta.id]), fetch_redirect_response=False)
        url = reverse("comercial:devolucao_compra_criar", args=[self.compra.id])
        self.client.force_login(usuario("est", "Compras/Estoque"))
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(usuario("ger", "Gerente"))
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_nao_entra_no_dre_e_aparece_no_painel(self):
        from relatorios.services.dre_service import dre_por_periodo
        from relatorios.services.painel import bloco_estoque, periodo
        self.devolver(4)
        dre = dre_por_periodo(date.today(), date.today())
        self.assertEqual((dre["devolucoes_vendas"], dre["cmv"]), (Decimal("0"), Decimal("0")))
        dados = bloco_estoque(periodo("mes", date.today()), date.today(), ver_custos=True)
        self.assertEqual((dados["devolvido_fornecedor"], dados["devolvido_fornecedor_qtd"]), (Decimal("20.00"), 1))
