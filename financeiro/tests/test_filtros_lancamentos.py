from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from financeiro.models import Cartao, Categoria, Conta, FiltroLancamentos, Pessoa


class FiltrosLancamentosTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.usuario = get_user_model().objects.create_user(username="titular")
        cls.outro = get_user_model().objects.create_user(username="outra-conta")
        cls.conta = Conta.objects.create(usuario=cls.usuario, nome="Conta corrente")
        cls.outra_conta = Conta.objects.create(usuario=cls.outro, nome="Conta de outro usuário")
        cls.cartao = Cartao.objects.create(
            usuario=cls.usuario, nome="Cartão", conta_pagamento_padrao=cls.conta, dia_vencimento=10,
        )
        cls.pessoa = Pessoa.objects.create(usuario=cls.usuario, nome="Fornecedor")
        cls.pai = Categoria.objects.create(usuario=cls.usuario, nome="Transporte")
        cls.categoria = Categoria.objects.create(usuario=cls.usuario, nome="Combustível", categoria_pai=cls.pai)

    def setUp(self):
        self.client.force_login(self.usuario)
        self.criar_url = reverse("filtro_lancamentos_criar")

    def criar(self, **criterios):
        return self.client.post(self.criar_url, {"acao": "criar", "nome": "Combustível", **criterios})

    def test_salva_campos_visiveis_sem_datas_ou_contexto_de_navegacao(self):
        criterios = {
            "account": str(self.conta.pk), "card": str(self.cartao.pk), "q": "all", "origin": "CARTAO",
            "category": str(self.categoria.pk), "parent_category": str(self.pai.pk), "nature": "DESPESA",
            "category_nature": "PESSOAL", "essentiality": "ESSENCIAL", "computes": "COMPUTA",
            "person": str(self.pessoa.pk), "status": "REALIZADO", "card_purchase_date": "1", "group_card_invoices": "1",
        }
        resposta = self.criar(
            **criterios, period="2026-10", date_from="06/10/2026", date_to="23/10/2026",
            dashboard_context="1", analysis_basis="purchase", analysis_type="categoria", usuario=self.outro.pk,
        )
        self.assertEqual(resposta.status_code, 201)
        salvo = FiltroLancamentos.objects.get(usuario=self.usuario)
        self.assertEqual(salvo.criterios, criterios)

        outro_navegador = Client()
        outro_navegador.force_login(self.usuario)
        for periodo, inicio, fim in [("2026-10", "06/10/2026", "23/10/2026"), ("2026-11", "", "")]:
            with self.subTest(periodo=periodo):
                pagina = outro_navegador.get(reverse("eventos"), {"period": periodo, "date_from": inicio, "date_to": fim})
                self.assertEqual(pagina.context["filtros_salvos"], [resposta.json()["filtro"]])
                self.assertEqual(pagina.context["periodo_selecionado"], periodo)
                self.assertEqual(pagina.context["natureza_filtro"], "all")
                self.assertContains(pagina, f'name="date_from" value="{inicio}"')
                self.assertContains(pagina, f'name="date_to" value="{fim}"')

    def test_renomear_atualizar_e_excluir_sao_operacoes_independentes(self):
        salvo = self.criar(nature="DESPESA", status="REALIZADO", group_card_invoices="1").json()["filtro"]
        url = salvo["url"]
        renomeado = self.client.post(url, {"acao": "renomear", "nome": "  Abastecimentos  ", "nature": "RECEITA"})
        self.assertEqual(renomeado.status_code, 200)
        self.assertEqual(renomeado.json()["filtro"]["nome"], "Abastecimentos")
        self.assertEqual(renomeado.json()["filtro"]["criterios"], salvo["criterios"])

        atualizado = self.client.post(url, {"acao": "atualizar", "status": "PREVISTO", "nome": "Outro nome"})
        self.assertEqual(atualizado.status_code, 200)
        self.assertEqual(atualizado.json()["filtro"]["nome"], "Abastecimentos")
        self.assertEqual(atualizado.json()["filtro"]["criterios"], {"status": "PREVISTO"})

        self.assertEqual(self.client.post(url, {"acao": "excluir"}).status_code, 200)
        self.assertFalse(FiltroLancamentos.objects.filter(usuario=self.usuario).exists())

    def test_isola_por_usuario_e_impede_nomes_duplicados_na_mesma_conta(self):
        salvo = self.criar().json()["filtro"]
        self.assertEqual(self.criar(nome=" Combustível ").status_code, 409)
        outro_salvo = self.criar(nome="Outra combinação").json()["filtro"]
        conflito = self.client.post(outro_salvo["url"], {"acao": "renomear", "nome": salvo["nome"]})
        self.assertEqual(conflito.status_code, 409)

        self.client.force_login(self.outro)
        pagina = self.client.get(reverse("eventos"), {"filtro_salvo": salvo["id"]})
        self.assertEqual(pagina.context["filtros_salvos"], [])
        self.assertEqual(pagina.context["filtro_salvo_selecionado"], "")
        self.assertNotIn("filtro_salvo=", pagina.context["filtros_query"])
        for acao in ("renomear", "atualizar", "excluir"):
            self.assertEqual(self.client.post(salvo["url"], {"acao": acao, "nome": "Alterado"}).status_code, 404)
        self.assertEqual(self.criar().status_code, 201)

    def test_valida_opcoes_cadastros_e_compatibilidade_de_conta_e_cartao(self):
        conta_diferente = Conta.objects.create(usuario=self.usuario, nome="Outra conta própria")
        for criterios in (
            {"account": self.outra_conta.pk}, {"account": conta_diferente.pk, "card": self.cartao.pk},
            {"category": self.pai.pk}, {"status": "CANCELADO"}, {"group_card_invoices": "sim"},
        ):
            with self.subTest(criterios=criterios):
                self.assertEqual(self.criar(**criterios).status_code, 400)
        self.assertFalse(FiltroLancamentos.objects.exists())

        cadastro_removido = Pessoa.objects.create(usuario=self.usuario, nome="Cadastro temporário")
        salvo = self.criar(person=cadastro_removido.pk).json()["filtro"]
        cadastro_removido.delete()
        pagina = self.client.get(reverse("eventos"))
        self.assertEqual(pagina.context["filtros_salvos"], [salvo])
        self.assertNotContains(pagina, "Cadastro temporário")

    def test_requer_login_post_e_csrf(self):
        anonimo = Client()
        self.assertEqual(anonimo.post(self.criar_url, {"acao": "criar", "nome": "Filtro"}).status_code, 302)
        self.assertEqual(self.client.get(self.criar_url).status_code, 405)
        protegido = Client(enforce_csrf_checks=True)
        protegido.force_login(self.usuario)
        dados = {"acao": "criar", "nome": "Filtro"}
        self.assertEqual(protegido.post(self.criar_url, dados).status_code, 403)
        pagina = protegido.get(reverse("eventos"))
        token = pagina.cookies["csrftoken"].value
        self.assertEqual(protegido.post(self.criar_url, dados, HTTP_X_CSRFTOKEN=token).status_code, 201)
