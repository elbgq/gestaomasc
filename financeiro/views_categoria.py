from django.urls import reverse_lazy
from django.views.generic import ListView, CreateView, UpdateView, DeleteView
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import redirect

from contabil.models import ContaContabil
from contabil.services import conta_sugerida
from .models import FinanceiroCategoria

from django.core.paginator import Paginator

class CategoriaListView(ListView):
    model = FinanceiroCategoria
    template_name = "financeiro/categoria_list.html"
    context_object_name = "categorias"
    paginate_by = None  # desativa paginação automática

    def get_queryset(self):
        return FinanceiroCategoria.objects.select_related("conta_contabil").order_by("nome")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        categorias = context["categorias"]

        page = self.request.GET.get("page")
        paginator = Paginator(categorias, 20)
        page_obj = paginator.get_page(page)

        context.update({
            "page_obj": page_obj,
            "paginator": paginator,
            "categorias": page_obj.object_list,
            "params": self.request.GET.urlencode(),
        })

        return context

class CategoriaFormMixin:
    # A conta contábil é opcional na tela: se ficar vazia, o sistema escolhe a mais provável
    # pelo nome, pelo grupo DRE e pelo tipo (contabil/plano_padrao.py).
    model = FinanceiroCategoria
    fields = ["nome", "tipo", "grupo_dre", "conta_contabil"]
    template_name = "financeiro/categoria_form.html"
    success_url = reverse_lazy("financeiro:categoria_list")

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        campo = form.fields["conta_contabil"]
        atual = getattr(self.object, "conta_contabil_id", None) if getattr(self, "object", None) else None
        campo.queryset = ContaContabil.objects.filter(Q(tipo="A", ativa=True) | Q(pk=atual)).order_by("codigo")
        campo.empty_label = "(sugerir automaticamente)"
        campo.help_text = "Deixe em branco para o sistema sugerir pelo nome e pelo grupo DRE."
        return form

    def form_valid(self, form):
        categoria = form.save(commit=False)
        if categoria.conta_contabil_id is None:
            categoria.conta_contabil = conta_sugerida(categoria)
        categoria.save()
        self.object = categoria
        return redirect(self.get_success_url())


class CategoriaCreateView(CategoriaFormMixin, CreateView):
    pass


class CategoriaUpdateView(CategoriaFormMixin, UpdateView):
    pass


class CategoriaDeleteView(DeleteView):
    model = FinanceiroCategoria
    template_name = "financeiro/categoria_confirm_delete.html"
    success_url = reverse_lazy("financeiro:categoria_list")
    