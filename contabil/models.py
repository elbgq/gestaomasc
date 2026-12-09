# contabil/models.py
#
# Contabilidade: plano de contas, configuração (data de início) e lançamentos em partidas dobradas.
# Etapa 1: plano de contas. Etapa 2: lançamentos manuais e estorno (os relatórios estão em contabil/relatorios.py).
# Etapas 3 e 4: regras e pendências da contabilização automática (compras, vendas, financeiro e devoluções;
# ver contabil/automatico.py). Fechamento mensal vem na Etapa 5 (ver PROPOSTA_APP_CONTABIL.md).
import re
from datetime import date

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Sum

# Data em que a contabilidade do sistema começa (decidida em 04/12/2026)
DATA_INICIO_PADRAO = date(2026, 4, 1)

# Quantos dígitos cada nível do código usa: 1 / 1.1 / 1.1.01 / 1.1.01.001
DIGITOS_POR_NIVEL = {1: 1, 2: 1, 3: 2}
DIGITOS_DEMAIS_NIVEIS = 3

CODIGO_VALIDO = re.compile(r"^\d+(\.\d+)*$")


class ContaContabil(models.Model):
    NATUREZA_CHOICES = (
        ("ATIVO", "Ativo"),
        ("PASSIVO", "Passivo"),
        ("PL", "Patrimônio Líquido"),
        ("RECEITA", "Receita"),
        ("CUSTO", "Custo"),
        ("DESPESA", "Despesa"),
    )
    # Saldo normal de cada natureza: devedor (D) ou credor (C)
    SALDO_NORMAL = {"ATIVO": "D", "CUSTO": "D", "DESPESA": "D", "PASSIVO": "C", "PL": "C", "RECEITA": "C"}

    TIPO_CHOICES = (
        ("S", "Sintética"),
        ("A", "Analítica"),
    )

    codigo = models.CharField("Código", max_length=30, unique=True,
                              help_text="Por níveis, separados por ponto. Ex.: 1.1.01.001")
    nome = models.CharField("Nome", max_length=120)
    natureza = models.CharField("Natureza", max_length=10, choices=NATUREZA_CHOICES)
    tipo = models.CharField("Tipo", max_length=1, choices=TIPO_CHOICES, default="A",
                            help_text="Sintética só agrupa as contas de baixo; analítica recebe lançamentos.")
    conta_mae = models.ForeignKey("self", verbose_name="Conta mãe", null=True, blank=True,
                                  on_delete=models.PROTECT, related_name="filhas")
    redutora = models.BooleanField("Conta redutora", default=False,
                                   help_text="Saldo ao contrário da natureza do grupo. Ex.: (-) Depreciação acumulada.")
    ativa = models.BooleanField("Ativa", default=True,
                                help_text="Conta inativa não aparece para novos lançamentos nem para as categorias.")
    criada_em = models.DateTimeField(auto_now_add=True)
    atualizada_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["codigo"]
        verbose_name = "Conta contábil"
        verbose_name_plural = "Plano de contas"

    def __str__(self):
        return f"{self.codigo} {self.nome}"

    # ---------- informações ----------
    @property
    def nivel(self):
        return self.codigo.count(".") + 1 if self.codigo else 0

    @property
    def sintetica(self):
        return self.tipo == "S"

    @property
    def analitica(self):
        return self.tipo == "A"

    @property
    def saldo_normal(self):
        # "D" (devedor) ou "C" (credor), já invertido nas contas redutoras
        normal = self.SALDO_NORMAL.get(self.natureza, "D")
        if self.redutora:
            return "C" if normal == "D" else "D"
        return normal

    def ordem_codigo(self):
        # Chave para ordenar 1.1.10 depois de 1.1.9
        return [int(p) for p in self.codigo.split(".")]

    def descendentes(self):
        return ContaContabil.objects.filter(codigo__startswith=self.codigo + ".")

    # ---------- validação ----------
    def clean(self):
        erros = {}
        codigo = (self.codigo or "").strip()
        self.codigo = codigo
        self.nome = (self.nome or "").strip()

        if not CODIGO_VALIDO.match(codigo):
            erros["codigo"] = "Use só números separados por ponto. Ex.: 6.1.01.012"
        elif self.conta_mae_id:
            mae = self.conta_mae
            if mae.pk == self.pk:
                erros["conta_mae"] = "Uma conta não pode ser mãe dela mesma."
            elif mae.tipo != "S":
                erros["conta_mae"] = "A conta mãe precisa ser sintética. Contas analíticas não têm contas abaixo."
            elif not codigo.startswith(mae.codigo + ".") or codigo.count(".") != mae.codigo.count(".") + 1:
                erros["codigo"] = f"O código precisa ser {mae.codigo}.N (um nível abaixo da conta mãe)."
            else:
                # A natureza vem sempre da conta mãe
                self.natureza = mae.natureza
        elif "." in codigo:
            erros["conta_mae"] = "Informe a conta mãe (contas com ponto no código ficam abaixo de outra)."

        if self.pk:
            antiga = ContaContabil.objects.filter(pk=self.pk).first()
            if antiga:
                tem_filhas = antiga.filhas.exists()
                if self.tipo == "A" and tem_filhas:
                    erros["tipo"] = "Esta conta tem contas abaixo dela e precisa continuar sintética."
                tem_partidas = antiga.partidas.exists()
                if antiga.codigo != codigo and tem_filhas:
                    erros["codigo"] = "Não é possível mudar o código de uma conta que tem contas abaixo dela."
                elif antiga.codigo != codigo and tem_partidas:
                    erros["codigo"] = "Não é possível mudar o código de uma conta que já tem lançamentos."
                if self.tipo == "S" and antiga.tipo == "A" and tem_partidas:
                    erros["tipo"] = "Esta conta já tem lançamentos e precisa continuar analítica."
                if self.tipo == "S" and antiga.tipo == "A" and antiga.categorias_financeiras.exists():
                    erros["tipo"] = ("Esta conta está ligada a categorias financeiras. "
                                     "Ligue as categorias a outra conta antes de torná-la sintética.")
                if antiga.conta_mae_id != self.conta_mae_id:
                    erros["conta_mae"] = "A conta mãe não pode ser trocada. Crie a conta no lugar novo e inative esta."

        if self.ativa and self.conta_mae_id and not self.conta_mae.ativa:
            erros["ativa"] = "A conta mãe está inativa. Reative a conta mãe primeiro."

        if erros:
            raise ValidationError(erros)

    # ---------- sugestão de código ----------
    @staticmethod
    def proximo_codigo(mae=None):
        # Próximo código livre abaixo da conta mãe (ou na raiz), com o número de dígitos do nível
        if mae is None:
            usados = [int(c) for c in ContaContabil.objects.filter(conta_mae__isnull=True)
                      .values_list("codigo", flat=True) if c.isdigit()]
            return str(max(usados, default=0) + 1)
        nivel = mae.nivel + 1
        digitos = DIGITOS_POR_NIVEL.get(nivel, DIGITOS_DEMAIS_NIVEIS)
        finais = []
        for c in mae.filhas.values_list("codigo", flat=True):
            ultimo = c.rsplit(".", 1)[-1]
            if ultimo.isdigit():
                finais.append(int(ultimo))
                digitos = max(digitos, len(ultimo))
        return f"{mae.codigo}.{str(max(finais, default=0) + 1).zfill(digitos)}"


class ConfiguracaoContabil(models.Model):
    # Registro único (id=1) com os parâmetros da contabilidade
    data_inicio = models.DateField(
        "Início da contabilidade", default=DATA_INICIO_PADRAO,
        help_text="Operações a partir desta data serão contabilizadas. Os saldos de abertura são desta data.")
    contabilizar_automatico = models.BooleanField(
        "Contabilizar compras e vendas automaticamente", default=True,
        help_text="Desmarcado, compras e vendas finalizadas não geram lançamentos (dá para gerar depois pelo comando contabilizar_historico).")
    atualizada_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Configuração contábil"
        verbose_name_plural = "Configuração contábil"
        default_permissions = ("view", "change")

    def __str__(self):
        return f"Contabilidade desde {self.data_inicio:%d/%m/%Y}"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def atual(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class LancamentoContabil(models.Model):
    # Cabeçalho do lançamento. Nunca é alterado nem apagado: correções são feitas por estorno.
    ORIGEM_CHOICES = (
        ("MANUAL", "Manual"),
        ("ABERTURA", "Saldos de abertura"),
        ("ESTORNO", "Estorno"),
        ("COMPRA", "Compra"),
        ("VENDA", "Venda"),
        ("QUITACAO", "Quitação"),
        ("DEVOLUCAO", "Devolução"),
        ("TITULO", "Conta a pagar/receber"),
        ("CAIXA", "Movimento de caixa"),
    )

    numero = models.PositiveIntegerField("Número", unique=True)
    data = models.DateField("Data")
    historico = models.CharField("Histórico", max_length=250)
    origem = models.CharField("Origem", max_length=20, choices=ORIGEM_CHOICES, default="MANUAL")
    # Documento que gerou o lançamento (venda, compra, título...), usado pelas etapas 3 e 4
    content_type = models.ForeignKey(ContentType, null=True, blank=True, on_delete=models.PROTECT)
    object_id = models.PositiveIntegerField(null=True, blank=True)
    documento = GenericForeignKey("content_type", "object_id")
    estorno_de = models.OneToOneField("self", null=True, blank=True, on_delete=models.PROTECT,
                                      related_name="estorno", verbose_name="Estorno do lançamento")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["data", "numero"]
        verbose_name = "Lançamento contábil"
        verbose_name_plural = "Lançamentos contábeis"
        default_permissions = ("add", "view")
        permissions = [("estornar_lancamento", "Pode estornar lançamento contábil")]
        indexes = [models.Index(fields=["data"]), models.Index(fields=["content_type", "object_id"])]

    def __str__(self):
        return f"Lançamento {self.numero} de {self.data:%d/%m/%Y}"

    @property
    def total(self):
        return self.partidas.filter(tipo="D").aggregate(t=Sum("valor"))["t"] or 0

    @property
    def foi_estornado(self):
        return hasattr(self, "estorno")


class PartidaContabil(models.Model):
    # Linha do lançamento: uma conta analítica, a débito ou a crédito
    TIPO_CHOICES = (("D", "Débito"), ("C", "Crédito"))

    lancamento = models.ForeignKey(LancamentoContabil, on_delete=models.PROTECT, related_name="partidas")
    conta = models.ForeignKey(ContaContabil, on_delete=models.PROTECT, related_name="partidas")
    tipo = models.CharField(max_length=1, choices=TIPO_CHOICES)
    valor = models.DecimalField(max_digits=14, decimal_places=2)
    historico = models.CharField("Histórico complementar", max_length=250, blank=True)

    class Meta:
        ordering = ["lancamento", "-tipo", "id"]  # débitos primeiro
        verbose_name = "Partida contábil"
        verbose_name_plural = "Partidas contábeis"
        default_permissions = ()

    def __str__(self):
        return f"{self.get_tipo_display()} {self.conta.codigo} {self.valor}"


#====================================
# ETAPA 3: CONTABILIZAÇÃO AUTOMÁTICA
#====================================

class RegraContabil(models.Model):
    # Qual conta faz cada papel nos lançamentos automáticos (ex.: "Clientes" -> 1.1.02.001).
    # Editável em Contabilidade > Regras de contabilização, sem mexer no código.
    PAPEIS = (
        ("CLIENTES", "Clientes a receber", "1.1.02.001"),
        ("RECEITA_MERCADORIAS", "Receita de venda de mercadorias", "4.1.01.001"),
        ("RECEITA_SERVICOS", "Receita de prestação de serviços", "4.1.01.002"),
        ("DESCONTO_VENDA", "Desconto dado no total da venda", "4.2.01.002"),
        ("ACRESCIMO_VENDA", "Acréscimo cobrado no total da venda", "4.1.01.001"),
        ("CMV", "Custo das mercadorias vendidas (CMV)", "5.1.01.001"),
        ("CSP", "Custo dos serviços prestados (CSP)", "5.1.01.002"),
        ("CSP_APROPRIADO", "Contrapartida do CSP: custos apropriados aos serviços", "5.1.02.900"),
        ("ESTOQUE", "Estoque de mercadorias", "1.1.03.001"),
        ("FORNECEDORES", "Fornecedores a pagar", "2.1.01.001"),
        ("ICMS_RECUPERAR", "ICMS a recuperar (crédito na compra)", "1.1.04.001"),
        ("PIS_COFINS_RECUPERAR", "PIS e COFINS a recuperar (crédito na compra)", "1.1.04.002"),
        ("IPI_RECUPERAR", "IPI a recuperar (crédito na compra)", "1.1.04.003"),
        # Etapa 4: financeiro e devoluções
        ("CONTAS_PAGAR", "Contas a pagar de lançamentos e contas manuais", "2.1.04.003"),
        ("CONTAS_RECEBER", "Contas a receber de lançamentos e contas manuais", "1.1.02.001"),
        ("CAIXA", "Caixa (movimento sem caixa ou caixa sem conta contábil)", "1.1.01.001"),
        ("AJUSTE_CAIXA", "Contrapartida de sangria, reforço e movimento manual de caixa", "1.1.01.004"),
        ("JUROS_PAGOS", "Juros e multas pagos", "6.2.01.001"),
        ("JUROS_RECEBIDOS", "Juros e multas recebidos", "4.3.01.001"),
        ("DESCONTOS_OBTIDOS", "Desconto obtido ao pagar título", "4.3.01.002"),
        ("DESCONTOS_CONCEDIDOS", "Desconto concedido ao receber título", "6.2.01.003"),
        ("DEVOLUCAO_VENDA", "Devoluções de vendas", "4.2.01.001"),
        ("CREDITO_CLIENTES", "Crédito de cliente gerado por devolução", "2.1.04.001"),
        ("CREDITO_FORNECEDORES", "Crédito com fornecedor gerado por devolução", "1.1.02.003"),
    )
    # Agrupamento só para a tela de regras
    GRUPOS = (
        ("Compras e vendas", ("CLIENTES", "RECEITA_MERCADORIAS", "RECEITA_SERVICOS", "DESCONTO_VENDA",
                              "ACRESCIMO_VENDA", "CMV", "CSP", "CSP_APROPRIADO", "ESTOQUE", "FORNECEDORES", "ICMS_RECUPERAR",
                              "PIS_COFINS_RECUPERAR", "IPI_RECUPERAR")),
        ("Financeiro", ("CONTAS_PAGAR", "CONTAS_RECEBER", "CAIXA", "AJUSTE_CAIXA", "JUROS_PAGOS",
                        "JUROS_RECEBIDOS", "DESCONTOS_OBTIDOS", "DESCONTOS_CONCEDIDOS")),
        ("Devoluções", ("DEVOLUCAO_VENDA", "CREDITO_CLIENTES", "CREDITO_FORNECEDORES")),
    )
    PAPEL_CHOICES = tuple((codigo, nome) for codigo, nome, _ in PAPEIS)
    CONTA_PADRAO = {codigo: conta for codigo, _, conta in PAPEIS}

    papel = models.CharField("Papel", max_length=30, choices=PAPEL_CHOICES, unique=True)
    conta = models.ForeignKey(ContaContabil, on_delete=models.PROTECT, related_name="regras",
                              limit_choices_to={"tipo": "A"}, verbose_name="Conta")

    class Meta:
        verbose_name = "Regra de contabilização"
        verbose_name_plural = "Regras de contabilização"
        default_permissions = ("view", "change")

    def __str__(self):
        return f"{self.get_papel_display()}: {self.conta}"


class PendenciaContabil(models.Model):
    # Documento que não pôde ser contabilizado (ex.: conta da regra inativa). A operação comercial
    # não é bloqueada; o documento fica aqui até ser reprocessado em Contabilidade > Pendências.
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveIntegerField()
    documento = GenericForeignKey("content_type", "object_id")
    evento = models.CharField(max_length=20)
    mensagem = models.TextField()
    criada_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Pendência contábil"
        verbose_name_plural = "Pendências contábeis"
        default_permissions = ()
        constraints = [models.UniqueConstraint(fields=["content_type", "object_id", "evento"],
                                               name="pendencia_contabil_unica")]

    def __str__(self):
        return f"{self.evento} {self.content_type.model} #{self.object_id}: {self.mensagem[:60]}"


#====================================
# ETAPA 5: FECHAMENTO MENSAL
#====================================

class PeriodoContabil(models.Model):
    # Mês fechado (ou reaberto) da contabilidade. Mês sem registro está aberto.
    # Os meses fecham em ordem desde o início da contabilidade e reabrem do último para trás,
    # então o fechamento vale "até" o último mês fechado (ver contabil/periodos.py).
    ano = models.PositiveSmallIntegerField()
    mes = models.PositiveSmallIntegerField()
    fechado = models.BooleanField(default=True)
    fechado_em = models.DateTimeField(null=True, blank=True)
    fechado_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    reaberto_em = models.DateTimeField(null=True, blank=True)
    reaberto_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="+")
    historico = models.TextField("Histórico de fechamentos", blank=True, default="")

    class Meta:
        ordering = ["ano", "mes"]
        verbose_name = "Período contábil"
        verbose_name_plural = "Períodos contábeis"
        default_permissions = ("view",)
        permissions = [("fechar_periodo", "Pode fechar e reabrir mês contábil")]
        constraints = [models.UniqueConstraint(fields=["ano", "mes"], name="periodo_contabil_unico")]

    def __str__(self):
        return f"{self.mes:02d}/{self.ano}"
