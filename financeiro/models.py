from django.db import models
from django.utils import timezone
from django.db.models import Sum, F
from decimal import Decimal
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db.models import Sum, Case, When, DecimalField, Value




#====================================
# Models de FinanceiroCategoria
#====================================
class FinanceiroCategoria(models.Model):
    TIPO_CHOICES = (
        ('R', 'Receita'),
        ('D', 'Despesa'),
    )
    GRUPO_DRE_CHOICES = (
        ('RECEITA_BRUTA', 'Receita Bruta'),
        ('CUSTOS', 'Custos (CMV/CSP lançados à mão)'),
        ('DESPESA_VENDAS', 'Despesas com Vendas'),
        ('DESPESA_ADM', 'Despesas Administrativas'),
        ('DESPESA_GERAIS', 'Despesas Gerais'),
        ('RECEITA_PATRIMONIAL', 'Receitas Patrimoniais'),
        ('RECEITAS_FINANCEIRAS', 'Receitas Financeiras'),
        ('DESPESAS_FINANCEIRAS', 'Despesas Financeiras'),
        ("ICMS", "ICMS"),
        ("ISS", "ISS"),
        ("PIS", "PIS"),
        ("COFINS", "COFINS"),
        ("PIS_COFINS", "PIS/COFINS (juntos)"),
        ("IRPJ", "IRPJ"),
        ("CSLL", "CSLL"),
        ("IRPJ_CSLL", "IRPJ/CSLL (juntos)"),
    )

    nome = models.CharField(max_length=100)
    tipo = models.CharField(max_length=1, choices=TIPO_CHOICES)
    grupo_dre = models.CharField(
        max_length=30,
        choices=GRUPO_DRE_CHOICES,
        null=True,
        blank=True,
        help_text="Define onde esta categoria aparece no DRE",
        verbose_name="Grupo DRE"
    )
    # Conta do plano de contas onde a contabilidade lança os valores desta categoria.
    # Só contas analíticas. Se ficar vazia ao salvar pela tela, o sistema sugere uma (contabil/plano_padrao.py).
    conta_contabil = models.ForeignKey(
        "contabil.ContaContabil",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="categorias_financeiras",
        limit_choices_to={"tipo": "A"},
        verbose_name="Conta contábil",
        help_text="Conta do plano de contas onde a contabilidade lança esta categoria",
    )
    # Categorias que as vendas, compras e devoluções do Comercial preenchem sozinhas.
    # Ficam fora dos formulários manuais do Financeiro (Novo lançamento, contas a pagar/receber),
    # para ninguém lançar uma venda ou compra sem estoque, CMV e documento no Comercial.
    uso_comercial = models.BooleanField(
        default=False,
        verbose_name="Uso exclusivo do Comercial",
        help_text="Marcada: a categoria some do Novo lançamento e das contas manuais do Financeiro; "
                  "continua nos títulos gerados pelo Comercial e nos relatórios.",
    )

    class Meta:
        verbose_name = "Categoria Financeira"
        verbose_name_plural = "Categorias Financeiras"

    def __str__(self):
        return f"{self.nome} ({self.get_tipo_display()})"

    # Categoria que o Comercial usa (Compras, Receita de Vendas, devoluções); criada já marcada.
    @classmethod
    def do_comercial(cls, nome, tipo):
        categoria, _ = cls.objects.get_or_create(nome=nome, defaults={"tipo": tipo, "uso_comercial": True})
        return categoria

    # Categorias que podem ser escolhidas num lançamento manual; a atual (de um registro antigo) continua na lista.
    @classmethod
    def para_lancamento_manual(cls, atual=None):
        filtro = models.Q(uso_comercial=False)
        if atual:
            filtro |= models.Q(pk=atual)
        return cls.objects.filter(filtro)

#====================================
# Models de FinanceiroLancamento
#==================================
class FinanceiroLancamento(models.Model):
    
    data = models.DateField()
    categoria = models.ForeignKey(FinanceiroCategoria, on_delete=models.PROTECT)
    descricao = models.CharField(max_length=200)
    valor = models.DecimalField(max_digits=10, decimal_places=2)
    observacao = models.TextField(blank=True, null=True)
    contato = models.ForeignKey("cadastros.Contato", on_delete=models.PROTECT, null=True, blank=True)
    
    origem = models.CharField(max_length=20, default="LANCAMENTO")  # "LANCAMENTO", "MANUAL", etc
    referencia_id = models.IntegerField(blank=True, null=True)

    class Meta:
        verbose_name = "Lançamento Financeiro"
        verbose_name_plural = "Lançamentos Financeiros"
        
    def __str__(self):
        return f"{self.data} - {self.descricao} - {self.valor}"
     
    def get_titulo(self):
        lancamento_ct = ContentType.objects.get_for_model(FinanceiroLancamento)
        if self.categoria.tipo == "D":  # Despesa
            return FinanceiroPagar.objects.filter(
                origem="LANCAMENTO",
                content_type=lancamento_ct,
                object_id=self.id
            ).first()
 
        if self.categoria.tipo == "R":  # Receita
            return FinanceiroReceber.objects.filter(
                origem="LANCAMENTO",
                content_type=lancamento_ct,
                object_id=self.id
            ).first()

        return None
    
    
#====================================
# Models de FinanceiroReceber
#====================================
class FinanceiroReceber(models.Model):
    data_lancamento = models.DateField()
    data_vencimento = models.DateField()
    data_pagamento = models.DateField(blank=True, null=True)

    cliente = models.ForeignKey("cadastros.Contato", on_delete=models.PROTECT)
    descricao = models.CharField(max_length=200)

    valor = models.DecimalField(max_digits=10, decimal_places=2)
    valor_pago = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    categoria = models.ForeignKey(FinanceiroCategoria, on_delete=models.PROTECT, null=True, blank=True)
    STATUS_CHOICES = [
        ("pendente", "Pendente"),
        ("pago", "Pago"),
        ("cancelado", "Cancelado"),
    ]
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pendente")

    ORIGEM_CHOICES = (
        ("LANCAMENTO", "Lançamento"),
        ("MANUAL", "Manual"),
        ("VENDA", "Venda"),
        ("RECEITA", "Receita Diversa"),
        ("DEVOLUCAO", "Devolução de compra"),
    )
    origem = models.CharField(max_length=20, choices=ORIGEM_CHOICES)
    # Campos para referência genérica
    content_type = models.ForeignKey(ContentType, on_delete=models.SET_NULL, null=True)
    object_id = models.PositiveIntegerField(null=True)
    referencia = GenericForeignKey("content_type", "object_id")

    caixa_movimento = models.ForeignKey(
        "financeiro.CaixaMovimento",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="titulos_receber"
    )
    tipo = models.CharField(max_length=1, default="R")  # Receita

    # Registro de alterações feitas depois da criação (ex.: reclassificação de categoria)
    observacao = models.TextField(blank=True, default="")

    # Acréscimos e desconto lançados na quitação (o valor do título não muda)
    valor_juros = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    valor_multa = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    valor_desconto = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))

    def total_quitado(self):
        return (self.valor_pago or 0) + self.valor_juros + self.valor_multa - self.valor_desconto

    def juros_e_multa(self):
        return self.valor_juros + self.valor_multa

    def esta_pago(self):
        return self.valor_pago and self.valor_pago >= self.valor
    
    def __str__(self):
        return f"{self.descricao} - {self.valor}"
    class Meta:
        verbose_name = "Conta a Receber"
        verbose_name_plural = "Contas a Receber"
        # Usado pelo Painel (títulos pendentes por vencimento)
        indexes = [models.Index(fields=["status", "data_vencimento"], name="receber_status_venc_idx")]
    

#====================================
# Models de FinanceiroPagar
#====================================
class FinanceiroPagar(models.Model):
    data_lancamento = models.DateField()
    data_vencimento = models.DateField()
    data_pagamento = models.DateField(blank=True, null=True)

    contato = models.ForeignKey("cadastros.Contato", on_delete=models.PROTECT, null=True, blank=True)
    descricao = models.CharField(max_length=200)

    valor = models.DecimalField(max_digits=10, decimal_places=2)
    valor_pago = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    categoria = models.ForeignKey(FinanceiroCategoria, on_delete=models.PROTECT)
    compra = models.ForeignKey("comercial.Compra", null=True, blank=True, on_delete=models.SET_NULL)
    STATUS_CHOICES = [
        ("pendente", "Pendente"),
        ("pago", "Pago"),
        ("cancelado", "Cancelado"),
    ]

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pendente")

    ORIGEM_CHOICES = (
        ("COMPRA", "Compra"),
        ("LANCAMENTO", "Lançamento"),
        ("MANUAL", "Manual"),
        ("DEVOLUCAO", "Devolução de venda"),
    )

    origem = models.CharField(max_length=20, choices=ORIGEM_CHOICES)
    tipo = models.CharField(max_length=1, default="D")  # Despesa
    caixa_movimento = models.ForeignKey("financeiro.CaixaMovimento", null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name="titulos_pagar"
    )
    # Campos para referência genérica
    content_type = models.ForeignKey(ContentType, on_delete=models.SET_NULL, null=True)
    object_id = models.PositiveIntegerField(null=True)
    referencia = GenericForeignKey("content_type", "object_id")

    # Registro de alterações feitas depois da criação (ex.: reclassificação de categoria)
    observacao = models.TextField(blank=True, default="")

    # Acréscimos e desconto lançados na quitação (o valor do título não muda)
    valor_juros = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    valor_multa = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    valor_desconto = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))

    def total_quitado(self):
        return (self.valor_pago or 0) + self.valor_juros + self.valor_multa - self.valor_desconto

    def juros_e_multa(self):
        return self.valor_juros + self.valor_multa

    def esta_pago(self):
        if self.valor_pago is None:
            return False    
        return self.valor_pago >= self.valor
     
    def __str__(self):
        return f"{self.descricao} - {self.valor}"
    
    class Meta:
        verbose_name = "Conta a Pagar"
        verbose_name_plural = "Contas a Pagar"
        # Usado pelo Painel (títulos pendentes por vencimento)
        indexes = [models.Index(fields=["status", "data_vencimento"], name="pagar_status_venc_idx")]
        # Ações sobre títulos; valem tanto para contas a pagar quanto a receber
        permissions = [
            ("quitar_titulo", "Pode quitar títulos"),
            ("estornar_quitacao", "Pode estornar quitação de títulos"),
            ("reclassificar_titulo", "Pode alterar a categoria de títulos pagos"),
        ]


#====================================
# Models de CaixaMovimento
#====================================
class CaixaMovimento(models.Model):
    TIPO_CHOICES = (
        ("E", "Entrada"),
        ("S", "Saída"),
    )

    ORIGEM_CHOICES = (
        ("RECEITA", "Recebimento de Título"),
        ("PAGAMENTO", "Pagamento de Título"),
        ("MANUAL", "Ajuste Manual"),
        ("COMPRA", "Compra"),
        ("TRANSFERENCIA", "Transferência"),
        ("VENDA", "Entrada de Venda"),
        ("ESTORNO", "Estorno"),
        ("DEVOLUCAO", "Devolução"),
    )

    data = models.DateField()
    descricao = models.CharField(max_length=255)
    valor = models.DecimalField(max_digits=10, decimal_places=2)
    tipo = models.CharField(max_length=1, choices=TIPO_CHOICES) 
    origem = models.CharField(max_length=20, choices=ORIGEM_CHOICES)
    referencia_id = models.IntegerField(null=True, blank=True)
    referencia_tipo = models.CharField(
        max_length=1,
        choices=[("R", "Receber"), ("D", "Pagar")],
        null=True,
        blank=True
)
    observacao = models.TextField(blank=True, null=True)
    caixa = models.ForeignKey(
        "financeiro.Caixa",
        related_name="movimentos",
        on_delete=models.CASCADE,
        null=True,
        blank=True
    )
    
    class Meta:
        verbose_name = "Movimento de Caixa"
        verbose_name_plural = "Movimentos de Caixa"
    

#====================================
# Models de Caixa
#====================================
class Caixa(models.Model):
    nome = models.CharField(max_length=50, unique=True)
    saldo_inicial = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    data_abertura = models.DateField(auto_now_add=True)
    ativo = models.BooleanField(default=True)
    # Conta do plano de contas deste caixa ou banco (Caixa, Bancos conta movimento...).
    # Ligada sozinha pelo nome ao criar; muda-se em Contabilidade > Regras de contabilização.
    conta_contabil = models.ForeignKey(
        "contabil.ContaContabil",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="caixas_financeiros",
        limit_choices_to={"tipo": "A"},
        verbose_name="Conta contábil",
    )

    def saldo_atual(self):
        # Calcula o saldo atual do caixa com apenas UMA consulta ao banco.
        totals = self.movimentos.aggregate(
            entradas=Sum(
                Case(
                    When(tipo="E", then="valor"),
                    default=Value(0),
                    output_field=DecimalField()
                )
            ),
            saidas=Sum(
                Case(
                    When(tipo="S", then="valor"),
                    default=Value(0),
                    output_field=DecimalField()
                )
            )
        )
 
        entradas = totals["entradas"] or 0
        saidas = totals["saidas"] or 0

        return self.saldo_inicial + entradas - saidas

    class Meta:
        permissions = [("operar_caixa", "Pode abrir, fechar, fazer sangria e reforço de caixa")]

    def __str__(self):
        return self.nome
    
#====================================
# Models de CaixaAbertura
#====================================
class CaixaAbertura(models.Model):
    caixa = models.ForeignKey(Caixa, on_delete=models.CASCADE)
    data = models.DateTimeField(auto_now_add=True)
    valor_abertura = models.DecimalField(max_digits=10, decimal_places=2)
    operador = models.CharField(max_length=100)
    aberto = models.BooleanField(default=True)

#====================================
# Models de CaixaFechamento
#====================================
class CaixaFechamento(models.Model):
    abertura = models.OneToOneField(CaixaAbertura, on_delete=models.CASCADE)
    data = models.DateTimeField(auto_now_add=True)
    valor_fechamento = models.DecimalField(max_digits=10, decimal_places=2)
    operador = models.CharField(max_length=100)
    diferenca = models.DecimalField(max_digits=10, decimal_places=2)
