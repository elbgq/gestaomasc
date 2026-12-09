from django import forms
from . models import FinanceiroCategoria, FinanceiroLancamento, FinanceiroPagar
from gestaomasc.widgets import DatePickerInput 
from financeiro.models import FinanceiroReceber


class PagarVencimentoForm(forms.ModelForm):
    class Meta:
        model = FinanceiroPagar
        fields = ["data_vencimento"]
        widgets = {
            'data_vencimento': forms.DateInput(attrs={"class": "form-control datepicker"}),
        }

class ReceberVencimentoForm(forms.ModelForm):
    class Meta:
        model = FinanceiroReceber
        fields = ["data_vencimento"]
        widgets = {
            'data_vencimento': forms.DateInput(attrs={"class": "form-control datepicker"}),
        }

# Parelamento de ecompras
class ParcelamentoCompraForm(forms.Form):
    parcelas = forms.IntegerField(min_value=1, initial=1)
    dias_entre_parcelas = forms.IntegerField(min_value=0, initial=30)
    data_inicial = forms.DateField(required=False)

# Esconde as categorias de uso exclusivo do Comercial (Compras, Receita de Vendas...) nos
# formulários manuais; a categoria que o registro já tem continua aparecendo ao editar.
class CategoriaManualMixin:
    def limitar_categorias(self):
        campo = self.fields.get("categoria")
        if campo is not None:
            campo.queryset = FinanceiroCategoria.para_lancamento_manual(self.instance.categoria_id).order_by("tipo", "nome")


class LancamentoForm(CategoriaManualMixin, forms.ModelForm):
    class Meta:
        model = FinanceiroLancamento
        fields = [
            'data',
            'contato',
            'descricao',
            'valor',
            'categoria',
            'observacao'
        ]
        widgets = {
            'data': forms.DateInput(attrs={"class": "form-control datepicker"}),
            'descricao': forms.TextInput(attrs={'placeholder': 'Ex: Aluguel, Energia, Material de escritório'}),
            'valor': forms.NumberInput(attrs={'step': '0.01'}),
            'observacao': forms.Textarea(attrs={'rows': 3}),
        }
        
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["contato"].required = True
        self.limitar_categorias()


class FinanceiroPagarForm(CategoriaManualMixin, forms.ModelForm):
    class Meta:
        model = FinanceiroPagar
        fields = [
            'data_lancamento',
            'data_vencimento',
            'contato',
            'descricao',
            'valor',
            'categoria',
            'origem',
        ]
        widgets = {
            'data_lancamento': forms.DateInput(attrs={"class": "form-control datepicker"}),
            'data_vencimento': forms.DateInput(attrs={"class": "form-control datepicker"}),
            'descricao': forms.TextInput(attrs={'placeholder': 'Descrição da conta'}),
            'valor': forms.NumberInput(attrs={'step': '0.01'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.limitar_categorias()



# Formulário para Contas a Receber
class FinanceiroReceberForm(CategoriaManualMixin, forms.ModelForm):
    class Meta:
        model = FinanceiroReceber
        fields = [
            'data_lancamento',
            'data_vencimento',
            'cliente',
            'descricao',
            'valor',
            'categoria',
        ]

        widgets = {
            'data_lancamento': forms.DateInput(attrs={"class": "form-control datepicker"}),
            'data_vencimento': forms.DateInput(attrs={"class": "form-control datepicker"}),
            'descricao': forms.TextInput(
                attrs={'placeholder': 'Descrição do recebimento'}),
            'valor': forms.NumberInput(
                attrs={'step': '0.01'}),
            'cliente': forms.Select(
                attrs={'class': 'form-select '}),
            'categoria': forms.Select(
                attrs={'class': 'form-select '}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.limitar_categorias()

# Formulário para quitação de títulos a receber e pagar
class QuitacaoForm(forms.Form):
    data_pagamento = forms.DateField(
        label="Data da quitação",
        widget=forms.DateInput(attrs={"class": "form-control datepicker"}),
    )
            