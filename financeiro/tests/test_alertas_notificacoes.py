from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.db import connections
from django.test import TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from django.urls import reverse
from django.utils import timezone

from financeiro.models import (
    Ambito, Cartao, Categoria, Conta, EstadoAlertaNotificacao, EventoFinanceiro,
    ExecucaoCentralNotificacao, Fatura, MovimentoConta, NaturezaEvento, NotificacaoCentral,
    Orcamento, ParcelaCartao, ProgramacaoPagamento, RateioCategoria, Situacao, Titulo,
)
from financeiro.services.alertas_notificacoes import (
    alertas_comprometimento_orcamento,
    alertas_fechamentos_bloqueados,
    alertas_recebimentos_atrasados,
    alertas_saldo_projetado,
    alertas_vencimentos,
    resumo_semanal_gastos,
)
from financeiro.services.cartoes_faturas import criar_compra_cartao
from financeiro.services.notificacoes import executar_ciclo_notificacoes, processar_alertas_usuario


HOJE = date(2026, 3, 2)
TIPO = NotificacaoCentral.Tipo
FUSO = ZoneInfo("America/Cuiaba")


@override_settings(CENTRAL_NOTIFICACOES_NOVOS_ALERTAS=True)
class AlertasNotificacoesTests(TestCase):
    def setUp(self):
        self.usuario = get_user_model().objects.create_user(username="alertas")
        self.conta = Conta.objects.create(
            usuario=self.usuario, nome="Conta pessoal", saldo_inicial=100,
            limite_credito=500, ambito=Ambito.PESSOAL,
        )
        self.categoria = Categoria.objects.create(usuario=self.usuario, nome="Alimentação")
        self.cartao = Cartao.objects.create(
            usuario=self.usuario, nome="Principal", conta_pagamento_padrao=self.conta,
            dia_fechamento=31, dia_vencimento=5,
        )

    def titulo(self, data, valor, *, descricao="Conta", receber=False, ambito=Ambito.PESSOAL):
        evento = EventoFinanceiro.objects.create(
            usuario=self.usuario, descricao=descricao, data=data, vencimento=data,
            valor=valor, ambito=ambito, situacao=Situacao.PREVISTO,
            natureza=NaturezaEvento.RECEITA if receber else NaturezaEvento.DESPESA,
        )
        return Titulo.objects.create(
            usuario=self.usuario, evento=evento, conta=self.conta, descricao=descricao,
            vencimento=data, valor_original=valor, saldo_aberto=valor,
            tipo=Titulo.Tipo.RECEBER if receber else Titulo.Tipo.PAGAR,
        )

    def movimento(self, data, valor, *, ambito=Ambito.PESSOAL, categoria=None):
        evento = EventoFinanceiro.objects.create(
            usuario=self.usuario, descricao="Despesa", data=data, valor=valor,
            ambito=ambito, situacao=Situacao.REALIZADO, natureza=NaturezaEvento.DESPESA,
        )
        if categoria:
            RateioCategoria.objects.create(evento=evento, categoria=categoria, valor=valor)
        return MovimentoConta.objects.create(conta=self.conta, evento=evento, data_efetiva=data, valor=-valor)

    def compra(self, data, ciclo, *, valor=100, quantidade=1, situacao=Situacao.PREVISTO):
        return criar_compra_cartao(self.usuario, {
            "cartao": self.cartao, "quantidade_parcelas": quantidade, "valor": Decimal(valor),
            "ciclo": ciclo, "data_original": data, "descricao": "Compra",
            "natureza": NaturezaEvento.DESPESA, "situacao": situacao, "ambito": Ambito.PESSOAL,
            "categoria": self.categoria, "pessoa": None,
        })

    def test_saldo_projeta_por_conta_sem_limite_recebimentos_vencidos_ou_fora_da_janela(self):
        Conta.objects.create(usuario=self.usuario, nome="Outra conta", saldo_inicial=1000)
        self.movimento(HOJE, 20)
        self.titulo(HOJE - timedelta(days=1), 900, receber=True)
        self.titulo(HOJE - timedelta(days=1), 600)
        self.titulo(HOJE + timedelta(days=7), 1000)
        titulo = self.titulo(HOJE + timedelta(days=6), 150, descricao="Energia")
        ProgramacaoPagamento.objects.create(
            titulo=titulo, conta=self.conta, data_programada=HOJE + timedelta(days=2),
            valor_programado=110, valor_realizado=10,
        )

        [alerta] = alertas_saldo_projetado(self.usuario, HOJE)

        self.assertEqual(alerta.grupo, "Pessoal")
        self.assertIn("04/03/2026", alerta.detalhe)
        self.assertEqual(alerta.valores["Valor que pode faltar"], Decimal("20.00"))
        self.assertEqual(alerta.valores["Limite bancário (separado)"], Decimal("500.00"))

    def test_vencimentos_separam_programacao_residual_fatura_mista_e_horizonte(self):
        titulo = self.titulo(HOJE + timedelta(days=3), 100, ambito=Ambito.PROFISSIONAL)
        programacao = ProgramacaoPagamento.objects.create(
            titulo=titulo, conta=self.conta, data_programada=HOJE + timedelta(days=1),
            valor_programado=70, valor_realizado=10,
        )
        self.titulo(HOJE, 400)
        self.titulo(HOJE + timedelta(days=4), 700)
        compra = self.compra(HOJE, "2026-03", situacao=Situacao.REALIZADO)
        parcela = compra.parcelas.get()
        outra = self.compra(HOJE, "2026-03", situacao=Situacao.REALIZADO).parcelas.get()
        outra.ambito = Ambito.PROFISSIONAL
        outra.save(update_fields=["ambito"])
        fatura = parcela.fatura
        fatura.status = Fatura.Status.FECHADA
        fatura.vencimento = parcela.vencimento
        fatura.save(update_fields=["status", "vencimento"])
        titulo_fatura = Titulo.objects.create(
            usuario=self.usuario, fatura=fatura, tipo=Titulo.Tipo.PAGAR, conta=self.conta,
            descricao="Fatura", vencimento=fatura.vencimento, valor_original=200, saldo_aberto=200,
        )

        por_assunto = {item.assunto: item for item in alertas_vencimentos(self.usuario, HOJE)}
        self.assertEqual(len(por_assunto), 3)
        programado = por_assunto[f"{titulo.pk}:{programacao.pk}"]
        self.assertEqual(programado.grupo, "Profissional")
        self.assertEqual(programado.valores["Valor em aberto"], Decimal("60.00"))
        self.assertEqual(por_assunto[f"{titulo.pk}:residual"].valores["Valor em aberto"], Decimal("40.00"))
        self.assertEqual(por_assunto[f"{titulo_fatura.pk}:residual"].grupo, "Misto")

    def test_orcamento_competencia_inclui_parcela_prevista_e_refaz_aviso_ao_cruzar_limite(self):
        Orcamento.objects.create(
            usuario=self.usuario, categoria=self.categoria, limite=100, mes="2026-03",
            ambito=Ambito.PESSOAL,
        )
        compra = self.compra(date(2026, 2, 20), "2026-03", valor=89)
        self.assertEqual(alertas_comprometimento_orcamento(self.usuario, HOJE), [])
        compra.parcelas.update(valor=90)
        tipo = TIPO.ORCAMENTO_COMPROMETIDO
        self.assertEqual(processar_alertas_usuario(self.usuario, HOJE, tipo=tipo), "criada")
        notificacao = NotificacaoCentral.objects.get(tipo=tipo)
        self.assertEqual(notificacao.conteudo["itens"][0]["percentual"], "90.00")
        notificacao.lida_em = notificacao.arquivada_em = timezone.now()
        notificacao.save(update_fields=["lida_em", "arquivada_em"])
        compra.parcelas.update(valor=99)
        self.assertEqual(processar_alertas_usuario(self.usuario, HOJE, tipo=tipo), "sem_resultado")
        notificacao.refresh_from_db()
        self.assertIsNotNone(notificacao.arquivada_em)
        compra.parcelas.update(valor=100)
        self.assertEqual(processar_alertas_usuario(self.usuario, HOJE, tipo=tipo), "atualizada")
        self.assertEqual(
            processar_alertas_usuario(self.usuario, HOJE + timedelta(days=1), tipo=tipo), "sem_resultado",
        )
        notificacao.refresh_from_db()
        self.assertEqual(notificacao.conteudo["itens"][0]["percentual"], "100.00")
        self.assertIsNone(notificacao.arquivada_em)

    def test_atraso_usa_saldo_vencido_e_permite_novo_aviso_depois_de_resolver(self):
        titulo = self.titulo(HOJE - timedelta(days=2), 100, receber=True, ambito=Ambito.PROFISSIONAL)
        ProgramacaoPagamento.objects.create(
            titulo=titulo, conta=self.conta, data_programada=HOJE + timedelta(days=4), valor_programado=70,
        )
        [alerta] = alertas_recebimentos_atrasados(self.usuario, HOJE)
        self.assertEqual(alerta.valores["Valor vencido em aberto"], Decimal("30.00"))
        self.assertEqual(alerta.grupo, "Profissional")
        tipo = TIPO.RECEBIMENTO_ATRASADO
        self.assertEqual(processar_alertas_usuario(self.usuario, HOJE, tipo=tipo), "criada")
        Titulo.objects.filter(pk=titulo.pk).update(saldo_aberto=0, status=Titulo.Status.LIQUIDADO)
        self.assertEqual(processar_alertas_usuario(self.usuario, HOJE + timedelta(days=1), tipo=tipo), "sem_resultado")
        self.assertEqual(EstadoAlertaNotificacao.objects.get(tipo=tipo).gatilho, "")
        Titulo.objects.filter(pk=titulo.pk).update(saldo_aberto=100, status=Titulo.Status.ABERTO)
        self.assertEqual(processar_alertas_usuario(self.usuario, HOJE + timedelta(days=2), tipo=tipo), "criada")
        self.assertEqual(NotificacaoCentral.objects.filter(tipo=tipo).count(), 2)

    def test_fechamento_no_mes_anterior_limita_dia_e_ignora_cancelada(self):
        compra = self.compra(date(2026, 2, 20), "2026-03")
        [alerta] = alertas_fechamentos_bloqueados(self.usuario, date(2026, 2, 26))
        self.assertIn("28/02/2026", alerta.detalhe)
        self.assertIn("1 pendência", alerta.detalhe)
        self.assertIn(f"invoice={compra.parcelas.get().fatura_id}", alerta.url)
        self.assertEqual(alertas_fechamentos_bloqueados(self.usuario, date(2026, 2, 25)), [])
        compra.parcelas.update(situacao=Situacao.CANCELADO)
        self.assertEqual(alertas_fechamentos_bloqueados(self.usuario, date(2026, 2, 28)), [])

    def test_resumo_semanal_compara_periodos_e_separa_ambitos_e_parcelas_realizadas(self):
        self.movimento(HOJE - timedelta(days=10), 15, categoria=self.categoria)
        self.movimento(HOJE - timedelta(days=3), 45, categoria=self.categoria)
        self.movimento(HOJE - timedelta(days=4), 70, ambito=Ambito.PROFISSIONAL)
        self.movimento(HOJE - timedelta(days=5), 20, ambito=Ambito.NAO_DEFINIDO)
        self.movimento(HOJE, 800, categoria=self.categoria)
        cartao_anterior = Cartao.objects.create(usuario=self.usuario, nome="Semanal", dia_vencimento=25)
        self.cartao = cartao_anterior
        self.compra(HOJE - timedelta(days=6), "2026-02", valor=50, situacao=Situacao.REALIZADO)
        self.compra(HOJE - timedelta(days=6), "2026-02", valor=900)
        for situacao in (Situacao.PENDENTE, Situacao.CANCELADO):
            compra = self.compra(HOJE - timedelta(days=6), "2026-02", valor=900)
            compra.parcelas.update(situacao=situacao)

        por_ambito = {item.grupo: item for item in resumo_semanal_gastos(self.usuario, HOJE)}
        self.assertEqual(por_ambito["Pessoal"].valores["Gastos líquidos da semana"], Decimal("95.00"))
        self.assertEqual(por_ambito["Pessoal"].valores["1. Aumento em Alimentação"], Decimal("80.00"))
        self.assertEqual(por_ambito["Profissional"].valores["A classificar"], Decimal("70.00"))
        self.assertEqual(por_ambito["Não definido"].valores["A classificar"], Decimal("20.00"))
        self.client.force_login(self.usuario)
        resposta = self.client.get(por_ambito["Profissional"].url)
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual([linha.ambito for linha in resposta.context["linhas"]], ["Profissional"])

    def test_agendador_semanal_recupera_a_semana_vigente_sem_repetir(self):
        self.movimento(HOJE - timedelta(days=3), 100)
        quarta = datetime(2026, 3, 4, 6, tzinfo=FUSO)
        self.assertIsNone(executar_ciclo_notificacoes(tipo=TIPO.RESUMO_SEMANAL, agora=quarta - timedelta(minutes=1)))
        execucao = executar_ciclo_notificacoes(tipo=TIPO.RESUMO_SEMANAL, agora=quarta)
        self.assertEqual(execucao.data_referencia, HOJE)
        self.assertEqual(execucao.notificacoes_criadas, 1)
        self.assertIsNone(executar_ciclo_notificacoes(tipo=TIPO.RESUMO_SEMANAL, agora=quarta + timedelta(days=1)))
        executar_ciclo_notificacoes(tipo=TIPO.RESUMO_SEMANAL, agora=quarta + timedelta(days=1), forcar=True)
        self.assertEqual(NotificacaoCentral.objects.filter(tipo=TIPO.RESUMO_SEMANAL).count(), 1)

    @override_settings(CENTRAL_NOTIFICACOES_NOVOS_ALERTAS=False)
    def test_flag_desativada_preserva_o_resumo_diario(self):
        self.titulo(HOJE, 100)
        agora = datetime(2026, 3, 2, 6, tzinfo=FUSO)
        self.assertIsNone(executar_ciclo_notificacoes(tipo=TIPO.SALDO_PROJETADO, agora=agora, forcar=True))
        executar_ciclo_notificacoes(agora=agora)
        self.assertEqual(list(ExecucaoCentralNotificacao.objects.values_list("tipo", flat=True)), [TIPO.PREVISAO_DIARIA])

    def test_central_entrega_conteudo_antigo_e_novo_somente_ao_proprietario(self):
        self.titulo(HOJE, 120)
        agora = datetime(2026, 3, 2, 6, tzinfo=FUSO)
        executar_ciclo_notificacoes(agora=agora)
        executar_ciclo_notificacoes(tipo=TIPO.SALDO_PROJETADO, agora=agora)
        outro = get_user_model().objects.create_user(username="outra_conta")
        self.client.force_login(outro)
        self.assertEqual(self.client.get(reverse("notificacoes_central")).json()["notificacoes"], [])
        self.client.force_login(self.usuario)
        resposta = self.client.get(reverse("notificacoes_central")).json()
        por_tipo = {item["tipo"]: item["conteudo"] for item in resposta["notificacoes"]}
        self.assertEqual(resposta["naoLidas"], 2)
        self.assertIn("contas", por_tipo[TIPO.PREVISAO_DIARIA])
        self.assertTrue(por_tipo[TIPO.SALDO_PROJETADO]["itens"][0]["url"].startswith("/"))

    def test_tipos_tem_execucoes_e_tentativas_independentes(self):
        self.titulo(HOJE + timedelta(days=2), 150)
        agora = datetime(2026, 3, 2, 6, tzinfo=FUSO)

        def falhar(usuario, dia):
            raise ValueError("falha simulada")

        with patch.dict("financeiro.services.notificacoes.GERADORES_ALERTAS", {TIPO.SALDO_PROJETADO: falhar}):
            execucao = executar_ciclo_notificacoes(tipo=TIPO.SALDO_PROJETADO, agora=agora)
            self.assertEqual(execucao.status, ExecucaoCentralNotificacao.Status.ERRO)
            self.assertEqual(execucao.proxima_tentativa_em, agora + timedelta(minutes=15))
        sucesso = executar_ciclo_notificacoes(tipo=TIPO.VENCIMENTOS_PROXIMOS, agora=agora)
        self.assertEqual(sucesso.status, ExecucaoCentralNotificacao.Status.SUCESSO)
        self.assertEqual(sucesso.notificacoes_criadas, 1)


class ConcorrenciaAlertasNotificacoesTests(TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    def test_duas_avaliacoes_do_mesmo_assunto_emitem_um_unico_aviso(self):
        usuario = get_user_model().objects.create_user(username="concorrencia")
        Conta.objects.create(usuario=usuario, nome="Em risco", saldo_inicial=-100)
        inicio = Barrier(2)

        def processar():
            try:
                inicio.wait(timeout=10)
                return processar_alertas_usuario(usuario, HOJE, tipo=TIPO.SALDO_PROJETADO)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            futuros = [executor.submit(processar) for _ in range(2)]
            resultados = [futuro.result(timeout=15) for futuro in futuros]

        self.assertCountEqual(resultados, ["criada", "sem_resultado"])
        self.assertEqual(NotificacaoCentral.objects.filter(usuario=usuario).count(), 1)
        self.assertEqual(EstadoAlertaNotificacao.objects.filter(usuario=usuario).count(), 1)
