from decimal import Decimal, InvalidOperation

from django import forms

from contabil.models import ConfiguracaoContabil, ContaContabil


class ContaContabilForm(forms.ModelForm):
    class Meta:
        model = ContaContabil
        fields = ["conta_mae", "codigo", "nome", "tipo", "natureza", "redutora"]
        widgets = {
            "conta_mae": forms.Select(attrs={"class": "form-select"}),
            "codigo": forms.TextInput(attrs={"class": "form-control", "placeholder": "Ex.: 6.1.01.012"}),
            "nome": forms.TextInput(attrs={"class": "form-control"}),
            "tipo": forms.Select(attrs={"class": "form-select"}),
            "natureza": forms.Select(attrs={"class": "form-select"}),
            "redutora": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["conta_mae"].queryset = ContaContabil.objects.filter(tipo="S").order_by("codigo")
        self.fields["conta_mae"].empty_label = "(nenhuma: conta de 1º nível)"
        self.fields["natureza"].required = False
        self.fields["natureza"].help_text = "Só para contas de 1º nível. As demais herdam a natureza da conta mãe."
        if self.instance.pk:
            # A conta mãe não muda depois de criada
            self.fields["conta_mae"].disabled = True
        else:
            self.fields["conta_mae"].queryset = self.fields["conta_mae"].queryset.filter(ativa=True)

    def clean(self):
        dados = super().clean()
        mae = dados.get("conta_mae")
        if mae:
            dados["natureza"] = mae.natureza
            self.instance.natureza = mae.natureza
        elif not dados.get("natureza"):
            self.add_error("natureza", "Informe a natureza da conta de 1º nível.")
        return dados


class ConfiguracaoContabilForm(forms.ModelForm):
    class Meta:
        model = ConfiguracaoContabil
        fields = ["data_inicio", "contabilizar_automatico"]
        widgets = {
            "contabilizar_automatico": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "data_inicio": forms.DateInput(attrs={"class": "form-control", "type": "date"}, format="%Y-%m-%d"),
        }


#====================================
# LANÇAMENTO MANUAL
#====================================

def ler_valor(texto):
    # Aceita "1.234,56", "1234,56" e "1234.56"
    texto = (texto or "").strip().replace("R$", "").replace(" ", "")
    if not texto:
        return None
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    try:
        return Decimal(texto)
    except InvalidOperation:
        raise forms.ValidationError("Valor inválido. Use, por exemplo, 1.234,56.")


class ValorField(forms.CharField):
    def to_python(self, value):
        return ler_valor(super().to_python(value))


class LancamentoForm(forms.Form):
    ORIGENS = (("MANUAL", "Lançamento manual"), ("ABERTURA", "Saldos de abertura"))

    data = forms.DateField(label="Data", widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}, format="%Y-%m-%d"))
    historico = forms.CharField(label="Histórico", max_length=250,
                                widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Ex.: Integralização de capital"}))
    origem = forms.ChoiceField(label="Tipo", choices=ORIGENS, initial="MANUAL",
                               widget=forms.Select(attrs={"class": "form-select"}))


def contas_para_lancamento():
    contas = list(ContaContabil.objects.filter(tipo="A", ativa=True))
    contas.sort(key=ContaContabil.ordem_codigo)
    return contas


class PartidaForm(forms.Form):
    conta = forms.ModelChoiceField(queryset=ContaContabil.objects.none(), required=False,
                                   widget=forms.Select(attrs={"class": "form-select form-select-sm campo-conta"}))
    debito = ValorField(required=False, widget=forms.TextInput(
        attrs={"class": "form-control form-control-sm text-end campo-debito", "inputmode": "decimal", "autocomplete": "off"}))
    credito = ValorField(required=False, widget=forms.TextInput(
        attrs={"class": "form-control form-control-sm text-end campo-credito", "inputmode": "decimal", "autocomplete": "off"}))
    historico = forms.CharField(required=False, max_length=250, widget=forms.TextInput(
        attrs={"class": "form-control form-control-sm", "placeholder": "Complemento (opcional)"}))

    def __init__(self, *args, contas=None, **kwargs):
        # contas: lista das analíticas ativas, lida uma vez para todas as linhas (ver contas_para_lancamento)
        super().__init__(*args, **kwargs)
        contas = contas if contas is not None else contas_para_lancamento()
        self.fields["conta"].queryset = ContaContabil.objects.filter(tipo="A", ativa=True)
        self.fields["conta"].choices = [("", "Escolha a conta")] + [(c.pk, str(c)) for c in contas]

    def clean(self):
        dados = super().clean()
        conta, d, c = dados.get("conta"), dados.get("debito"), dados.get("credito")
        if not conta and not d and not c:
            return dados  # linha em branco: ignorada
        if not conta:
            raise forms.ValidationError("Escolha a conta.")
        if d and c:
            raise forms.ValidationError("Informe débito ou crédito, não os dois na mesma linha.")
        if not d and not c:
            raise forms.ValidationError("Informe o valor a débito ou a crédito.")
        valor = d or c
        if valor <= 0:
            raise forms.ValidationError("O valor precisa ser maior que zero.")
        return dados


PartidaFormSet = forms.formset_factory(PartidaForm, extra=0, min_num=4, validate_min=False)
