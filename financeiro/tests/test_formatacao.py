from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from financeiro.forms import BRLDecimalField
from financeiro.models import Categoria, Orcamento
from financeiro.templatetags.financeiro_format import classe_valor


class CampoMonetarioTests(SimpleTestCase):
    def test_valor_digitado_e_formatos_anteriores(self):
        campo = BRLDecimalField(required=False)
        for entrada, esperado in (
            ("R$ 0,25", Decimal("0.25")),
            ("R$ 254,50", Decimal("254.50")),
            ("-R$ 1.234,56", Decimal("-1234.56")),
            ("R$\u00a099.999,00", Decimal("99999.00")),
            ("1.234,56", Decimal("1234.56")),
            ("1.234", Decimal("1234")),
            ("", None),
            ("R$ 0,00", Decimal("0")),
        ):
            with self.subTest(entrada=entrada):
                self.assertEqual(campo.clean(entrada), esperado)

        self.assertEqual(campo.prepare_value(Decimal("-1234.56")), "-R$ 1.234,56")
        self.assertEqual(campo.prepare_value(Decimal("0.00")), "R$ 0,00")
        self.assertEqual(campo.prepare_value(None), "")

    def test_validadores_monetarios_continuam_ativos(self):
        campo = BRLDecimalField(min_value=Decimal("0.01"))
        for entrada in ("", "R$ 0,00", "-R$ 5,00", "R$ 5,001", "R$ 100.000.000.000.000,00", "R$ 12.34,56"):
            with self.subTest(entrada=entrada), self.assertRaises(ValidationError):
                campo.clean(entrada)


class CampoMonetarioAdminTests(TestCase):
    def test_admin_exibe_e_grava_valor_formatado(self):
        gestor = get_user_model().objects.create_superuser(username="admin-moeda")
        categoria = Categoria.objects.create(usuario=gestor, nome="Mercado")
        orcamento = Orcamento.objects.create(
            usuario=gestor, categoria=categoria, mes="2026-12", limite=Decimal("99999.00"),
        )
        self.client.force_login(gestor)
        url = reverse("admin:financeiro_orcamento_change", args=(orcamento.pk,))

        resposta = self.client.get(url)
        self.assertContains(resposta, 'value="R$ 99.999,00"')
        self.assertContains(resposta, "const seletorMoeda")

        dados = {
            "usuario": gestor.pk,
            "categoria": categoria.pk,
            "mes": "2026-12",
            "ambito": orcamento.ambito,
            "limite": "R$ 254,50",
        }
        self.assertEqual(self.client.post(url, dados).status_code, 302)
        orcamento.refresh_from_db()
        self.assertEqual(orcamento.limite, Decimal("254.50"))


class ClasseValorTests(SimpleTestCase):
    def test_classifica_valores_assinados(self):
        self.assertEqual(classe_valor(Decimal("10.00")), "amount-positive")
        self.assertEqual(classe_valor(Decimal("-10.00")), "amount-negative")

    def test_classifica_magnitude_de_saida(self):
        self.assertEqual(classe_valor(Decimal("10.00"), "saida"), "amount-negative")
        self.assertEqual(classe_valor(Decimal("-10.00"), "saida"), "amount-positive")
        self.assertEqual(classe_valor(Decimal("10.00"), "PAGAR"), "amount-negative")

    def test_mantem_zero_nulo_e_invalido_neutros(self):
        self.assertEqual(classe_valor(Decimal("0.00")), "")
        self.assertEqual(classe_valor(None), "")
        self.assertEqual(classe_valor("invalido"), "")
