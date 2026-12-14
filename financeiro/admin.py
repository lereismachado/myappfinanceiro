from django.contrib import admin
from django import forms
from django.db.models import DecimalField

from . import models
from .forms import BRLAdminInput, BRLInput, formatar_valor_monetario, normalizar_valor_monetario


class FinanceiroAdmin(admin.ModelAdmin):
    change_form_template = "admin/financeiro/change_form_moeda.html"
    formfield_overrides = {DecimalField: {"widget": BRLAdminInput}}


@admin.register(models.Conta)
class ContaAdmin(FinanceiroAdmin):
    list_display = ("nome", "banco", "tipo", "ambito", "ativa")
    list_filter = ("tipo", "ambito", "ativa")
    search_fields = ("nome", "banco", "numero", "titular")


@admin.register(models.Cartao)
class CartaoAdmin(FinanceiroAdmin):
    list_display = ("nome", "emissor", "final", "dia_fechamento", "dia_vencimento", "ativo")
    list_filter = ("ativo",)
    search_fields = ("nome", "emissor", "identificador_externo", "final")


@admin.register(models.Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ("nome", "tipo", "categoria_pai", "ativa")
    list_filter = ("tipo", "ativa")
    search_fields = ("nome",)


@admin.register(models.Pessoa)
class PessoaAdmin(admin.ModelAdmin):
    list_display = ("nome", "documento", "ativa")
    search_fields = ("nome", "documento")


class RegraCategoriaCondicaoAdminForm(forms.ModelForm):
    class Meta:
        model = models.RegraCategoriaCondicao
        fields = "__all__"
        widgets = {"valor": BRLInput({"inputmode": "text"}, condicional=True)}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self["campo"].value() == models.RegraCategoriaCondicao.Campo.VALOR:
            self.fields["valor"].widget.attrs["inputmode"] = "decimal"
            if not self.is_bound:
                self.initial["valor"] = formatar_valor_monetario(self.initial.get("valor"), ponto_decimal=True)

    def clean_valor(self):
        valor = self.cleaned_data["valor"]
        if self.cleaned_data.get("campo") == models.RegraCategoriaCondicao.Campo.VALOR:
            return normalizar_valor_monetario(valor, ponto_decimal=True)
        return valor


class RegraCategoriaCondicaoInline(admin.TabularInline):
    model = models.RegraCategoriaCondicao
    form = RegraCategoriaCondicaoAdminForm
    extra = 0


@admin.register(models.RegraCategoria)
class RegraCategoriaAdmin(FinanceiroAdmin):
    list_display = ("nome", "usuario", "prioridade", "versao_motor", "ativa")
    list_filter = ("versao_motor", "ativa", "combinador")
    search_fields = ("nome", "texto", "usuario__username")
    inlines = (RegraCategoriaCondicaoInline,)


admin.site.register(
    (
        models.Fatura,
        models.EventoFinanceiro,
        models.RateioCategoria,
        models.MovimentoConta,
        models.CompraCartao,
        models.ParcelaCartao,
        models.Titulo,
        models.Liquidacao,
        models.Importacao,
        models.ItemImportacao,
        models.Orcamento,
    ),
    FinanceiroAdmin,
)
