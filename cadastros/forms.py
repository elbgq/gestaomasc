# cadastros/forms.py
from django import forms
from .models import Produto, Servico, Contato, ConfiguracaoPreco, CustoHoraServico, formatar_documento
from gestaomasc.utils.forms_mixins import MoedaMaskMixin


class ProdutoForm(MoedaMaskMixin, forms.ModelForm):
    class Meta:
        model = Produto
        fields = ["codor", "descricao", "unidade", "preco_venda", "preco_manual", "marca", "ean", "ncm", "cest"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.virou_manual = False
        # Sem compra ainda não há custo, e o preço digitado vale até a primeira compra
        self.sugerido = self.instance.preco_sugerido() if self.instance.pk else None

    # Preço diferente do sugerido é uma escolha do administrador: o produto passa a manual.
    # Automático com o preço sugerido: o sistema volta a acompanhar o custo.
    def clean(self):
        dados = super().clean()
        preco = dados.get("preco_venda")
        if self.sugerido is not None and preco is not None and not dados.get("preco_manual"):
            if preco != self.sugerido:
                dados["preco_manual"] = True
                self.virou_manual = True
        return dados


class ConfiguracaoPrecoForm(forms.ModelForm):
    class Meta:
        model = ConfiguracaoPreco
        fields = ["markup", "tolerancia"]
        widgets = {
            "markup": forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
            "tolerancia": forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
        }

class ServicoForm(MoedaMaskMixin, forms.ModelForm):
    class Meta:
        model = Servico
        fields = ["codsv", "descricao", "unidade", "categoria", "preco_servico", "preco_minimo", "preco_maximo",
                  "tempo_padrao", "insumos_padrao"]
        # Aceitam vírgula (0,5 h; R$ 2,50)
        localized_fields = ["tempo_padrao", "insumos_padrao"]


# Custo-hora do mês (MOD e ferramentas) usado no CSP das vendas de serviço
class CustoHoraServicoForm(forms.ModelForm):
    competencia = forms.DateField(
        label="Competência (mês)", input_formats=["%Y-%m", "%m/%Y", "%Y-%m-%d", "%d/%m/%Y"],
        widget=forms.DateInput(attrs={"type": "month"}, format="%Y-%m"),
    )

    class Meta:
        model = CustoHoraServico
        fields = ["competencia", "custo_mod_mensal", "horas_produtivas", "custo_ferramentas_mensal", "observacao"]
        localized_fields = ["custo_mod_mensal", "horas_produtivas", "custo_ferramentas_mensal"]

    def clean_competencia(self):
        competencia = self.cleaned_data["competencia"].replace(day=1)
        existe = CustoHoraServico.objects.filter(competencia=competencia).exclude(pk=self.instance.pk)
        if existe.exists():
            raise forms.ValidationError("Já existe custo-hora para este mês. Edite o registro dele.")
        return competencia

class ContatoForm(forms.ModelForm):
    class Meta:
        model = Contato
        fields = ["nome", "tipo", "documento", "telefone", "email", "categoria_padrao"]

    # A categoria padrão serve aos lançamentos manuais: as exclusivas do Comercial ficam de fora
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        campo = self.fields.get("categoria_padrao")
        if campo is not None:
            from financeiro.models import FinanceiroCategoria
            campo.queryset = FinanceiroCategoria.para_lancamento_manual(self.instance.categoria_padrao_id).order_by("tipo", "nome")

    # Grava CPF/CNPJ sempre com a pontuação, digitado com ou sem ela
    def clean_documento(self):
        documento = (self.cleaned_data.get("documento") or "").strip()
        return formatar_documento(documento) or None


# Cadastro rápido de contato, aberto num modal. Na tela de venda o tipo não é enviado e fica Cliente;
# no Novo lançamento do Financeiro o usuário escolhe o tipo (Fornecedor, Beneficiário, Cliente, Outro).
class ClienteRapidoForm(ContatoForm):
    class Meta(ContatoForm.Meta):
        fields = ["nome", "tipo", "documento", "telefone", "email"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["tipo"].required = False

    def clean(self):
        dados = super().clean()
        documento = dados.get("documento")
        if documento:
            self.existente = Contato.objects.filter(documento=documento).first()
            if self.existente:
                raise forms.ValidationError(
                    f'Já existe o contato "{self.existente.nome}" com este CPF/CNPJ.'
                )
        return dados

    def save(self, commit=True):
        self.instance.tipo = self.cleaned_data.get("tipo") or "CLIENTE"
        return super().save(commit)


# Escolha do contato que fica, ao unificar um contato duplicado
class ContatoUnificarForm(forms.Form):
    manter = forms.ModelChoiceField(
        label="Manter o contato",
        queryset=Contato.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, *args, remover, **kwargs):
        super().__init__(*args, **kwargs)
        campo = self.fields["manter"]
        campo.queryset = Contato.objects.exclude(pk=remover.pk).order_by("nome")
        campo.label_from_instance = lambda c: f"{c.nome} ({c.documento or 'sem documento'})"
        # Sugere o contato com o mesmo nome
        mesmo_nome = campo.queryset.filter(nome__iexact=remover.nome.strip()).first()
        if mesmo_nome and not self.is_bound:
            self.initial["manter"] = mesmo_nome.pk
