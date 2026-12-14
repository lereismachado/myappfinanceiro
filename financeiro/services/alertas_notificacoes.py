from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from urllib.parse import urlencode

from django.db.models import Prefetch
from django.urls import reverse

from financeiro.models import (
    Ambito,
    Categoria,
    Conta,
    Fatura,
    Orcamento,
    ParcelaCartao,
    Situacao,
    Titulo,
)
from financeiro.services.dashboard import (
    ZERO,
    _categoria_superior,
    calcular_saldos_atuais,
    carregar_contribuicoes_dashboard,
)
from financeiro.services.orcamentos import enriquecer_orcamentos_com_realizado
from financeiro.services.previsoes import alocacoes_titulo, titulos_elegiveis_previsoes
from financeiro.services.saldo_contas import primeiro_dia_mes, proximo_mes
from financeiro.vencimentos_cartao import calcular_vencimento_ciclo, resolver_vencimento_fatura


ROTULOS_AMBITO = {
    Ambito.PESSOAL: "Pessoal",
    Ambito.PROFISSIONAL: "Profissional",
    Ambito.NAO_DEFINIDO: "Não definido",
}
ESSENCIALIDADES_CONTROLAVEIS = {
    Categoria.Essencialidade.ESTILO_VIDA,
    Categoria.Essencialidade.SUPERFLUO,
}


@dataclass(frozen=True)
class ItemAlerta:
    assunto: str
    grupo: str
    titulo: str
    detalhe: str
    url: str
    valores: dict[str, Decimal] = field(default_factory=dict)
    gatilho: str = "ativo"
    nivel: int = 1
    percentual: Decimal | None = None

    def conteudo(self) -> dict:
        item = {
            "assunto": self.assunto,
            "grupo": self.grupo,
            "titulo": self.titulo,
            "detalhe": self.detalhe,
            "url": self.url,
            "valores": [
                {"rotulo": rotulo, "valor": f"{valor:.2f}"}
                for rotulo, valor in self.valores.items()
            ],
        }
        if self.percentual is not None:
            item["percentual"] = f"{self.percentual:.2f}"
        return item


def _ambito(valor) -> str:
    return ROTULOS_AMBITO.get(valor, ROTULOS_AMBITO[Ambito.NAO_DEFINIDO])


def _data_br(valor: date) -> str:
    return valor.strftime("%d/%m/%Y")


def _url_fatura(fatura: Fatura) -> str:
    filtro = urlencode({"cycle": fatura.ciclo, "card": fatura.cartao_id, "invoice": fatura.pk})
    return f"{reverse('cartoes_faturas')}?{filtro}"


def _parcela_para_ambito(usuario, caminho="parcelas"):
    return Prefetch(
        caminho,
        queryset=ParcelaCartao.objects.filter(compra__usuario=usuario)
        .exclude(situacao=Situacao.CANCELADO)
        .select_related("compra__evento"),
        to_attr="parcelas_para_alertas",
    )


def _ambito_fatura(fatura: Fatura) -> str:
    ambitos = {_ambito(parcela.ambito_exibicao) for parcela in fatura.parcelas_para_alertas}
    if len(ambitos) > 1:
        return "Misto"
    return next(iter(ambitos), _ambito(Ambito.NAO_DEFINIDO))


def alertas_saldo_projetado(usuario, hoje: date) -> list[ItemAlerta]:
    contas = list(Conta.objects.filter(usuario=usuario, ativa=True))
    if not contas:
        return []
    saldos = calcular_saldos_atuais(usuario, contas, hoje)
    fim = hoje + timedelta(days=6)
    fluxo = defaultdict(lambda: ZERO)
    saidas = defaultdict(list)
    for titulo in titulos_elegiveis_previsoes(usuario):
        for alocacao in alocacoes_titulo(titulo):
            conta = alocacao["conta"]
            dia = alocacao["data"]
            if not conta or conta.pk not in saldos or not hoje <= dia <= fim:
                continue
            valor = alocacao["valor"]
            if titulo.tipo == Titulo.Tipo.RECEBER:
                fluxo[conta.pk, dia] += valor
            else:
                fluxo[conta.pk, dia] -= valor
                saidas[conta.pk].append((dia, titulo.descricao, valor))

    alertas = []
    for conta in contas:
        saldo = saldos[conta.pk]
        for deslocamento in range(7):
            dia = hoje + timedelta(days=deslocamento)
            saldo += fluxo[conta.pk, dia]
            if saldo >= ZERO:
                continue
            maiores_saidas = sorted(
                ((descricao, valor) for data, descricao, valor in saidas[conta.pk] if data <= dia),
                key=lambda saida: (-saida[1], saida[0]),
            )[:3]
            detalhe = f"Primeiro fechamento de dia com saldo negativo em {_data_br(dia)}."
            valores = {"Valor que pode faltar": -saldo, "Limite bancário (separado)": conta.limite_credito}
            for ordem, (descricao, valor) in enumerate(maiores_saidas, start=1):
                valores[f"{ordem}. Saída · {descricao}"] = valor
            alertas.append(ItemAlerta(
                assunto=str(conta.pk),
                grupo=_ambito(conta.ambito),
                titulo=conta.nome,
                detalhe=detalhe,
                url=f"{reverse('eventos')}?{urlencode({'account': conta.pk})}",
                valores=valores,
                nivel=2 if dia == hoje else 1,
            ))
            break
    return alertas


def alertas_vencimentos(usuario, hoje: date) -> list[ItemAlerta]:
    fim = hoje + timedelta(days=3)
    titulos = titulos_elegiveis_previsoes(usuario).filter(tipo=Titulo.Tipo.PAGAR)
    titulos = titulos.prefetch_related(_parcela_para_ambito(usuario, "fatura__parcelas"))
    alertas = []
    for titulo in titulos:
        for alocacao in alocacoes_titulo(titulo):
            dia = alocacao["data"]
            if not hoje < dia <= fim:
                continue
            programacao = alocacao["programacao_id"]
            conta = alocacao["conta"]
            conta_nome = conta.nome if conta and conta.usuario_id == usuario.pk else "Sem conta definida"
            situacao = "Programado para pagamento" if programacao else "Saldo sem programação"
            alertas.append(ItemAlerta(
                assunto=f"{titulo.pk}:{programacao or 'residual'}",
                grupo=_ambito_fatura(titulo.fatura) if titulo.fatura_id else _ambito(titulo.evento.ambito),
                titulo=titulo.descricao,
                detalhe=f"{situacao} · {_data_br(dia)} · {conta_nome}",
                url=_url_fatura(titulo.fatura) if titulo.fatura_id else reverse("evento_editar", args=[titulo.evento_id]),
                valores={"Valor em aberto": alocacao["valor"]},
                gatilho=dia.isoformat(),
            ))
    return alertas


def alertas_comprometimento_orcamento(usuario, hoje: date) -> list[ItemAlerta]:
    mes = hoje.strftime("%Y-%m")
    orcamentos = list(
        Orcamento.objects.filter(usuario=usuario, mes=mes)
        .select_related("categoria", "categoria__categoria_pai")
        .order_by("categoria__nome", "ambito", "pk")
    )
    enriquecer_orcamentos_com_realizado(usuario, orcamentos)
    alertas = []
    for orcamento in orcamentos:
        percentual = orcamento.percentual_realizado
        if percentual is None or percentual < 90:
            continue
        saldo = orcamento.limite - orcamento.realizado
        restante = "Excedente" if saldo < ZERO else "Disponível no orçamento"
        descricao = "Limite atingido ou ultrapassado" if percentual >= 100 else "Próximo do limite"
        alertas.append(ItemAlerta(
            assunto=f"{mes}:{orcamento.categoria_id}:{orcamento.ambito}",
            grupo=_ambito(orcamento.ambito),
            titulo=orcamento.categoria.rotulo_com_pai,
            detalhe=f"{descricao} · competência · {hoje:%m/%Y}",
            url=orcamento.lancamentos_url,
            valores={"Limite": orcamento.limite, "Comprometido": orcamento.realizado, restante: abs(saldo)},
            nivel=2 if percentual >= 100 else 1,
            percentual=percentual,
        ))
    return alertas


def alertas_recebimentos_atrasados(usuario, hoje: date) -> list[ItemAlerta]:
    titulos = titulos_elegiveis_previsoes(usuario).filter(tipo=Titulo.Tipo.RECEBER, fatura__isnull=True)
    alertas = []
    for titulo in titulos:
        vencidos = [alocacao for alocacao in alocacoes_titulo(titulo) if alocacao["data"] < hoje]
        if not vencidos:
            continue
        primeira_data = min(alocacao["data"] for alocacao in vencidos)
        dias = (hoje - primeira_data).days
        alertas.append(ItemAlerta(
            assunto=str(titulo.pk),
            grupo=_ambito(titulo.evento.ambito),
            titulo=titulo.descricao,
            detalhe=f"Recebimento esperado em {_data_br(primeira_data)} · {dias} {'dia' if dias == 1 else 'dias'} em atraso",
            url=reverse("evento_editar", args=[titulo.evento_id]),
            valores={"Valor vencido em aberto": sum((alocacao["valor"] for alocacao in vencidos), ZERO)},
        ))
    return alertas


def _fechamento_previsto(fatura: Fatura) -> date:
    vencimento = resolver_vencimento_fatura(fatura)
    dia = fatura.cartao.dia_fechamento
    fechamento = calcular_vencimento_ciclo(fatura.ciclo, dia)
    if fechamento >= vencimento:
        mes_anterior = primeiro_dia_mes(vencimento) - timedelta(days=1)
        fechamento = calcular_vencimento_ciclo(mes_anterior.strftime("%Y-%m"), dia)
    return fechamento


def alertas_fechamentos_bloqueados(usuario, hoje: date) -> list[ItemAlerta]:
    ultimo_dia_janela = hoje + timedelta(days=2)
    ciclos = {
        mes.strftime("%Y-%m")
        for dia in (hoje, ultimo_dia_janela)
        for mes in (dia, proximo_mes(dia))
    }
    faturas = (
        Fatura.objects.filter(
            usuario=usuario,
            cartao__usuario=usuario,
            cartao__dia_fechamento__range=(1, 31),
            status__in=[Fatura.Status.ABERTA, Fatura.Status.EM_CORRECAO],
            ciclo__in=ciclos,
        )
        .select_related("cartao")
        .prefetch_related(_parcela_para_ambito(usuario))
    )
    alertas = []
    for fatura in faturas:
        fechamento = _fechamento_previsto(fatura)
        if not fechamento - timedelta(days=2) <= hoje <= fechamento:
            continue
        pendencias = sum(
            parcela.situacao in {Situacao.PREVISTO, Situacao.PENDENTE}
            for parcela in fatura.parcelas_para_alertas
        )
        if pendencias:
            alertas.append(ItemAlerta(
                assunto=str(fatura.pk),
                grupo=_ambito_fatura(fatura),
                titulo=f"{fatura.cartao.nome} · {fatura.ciclo}",
                detalhe=f"Fechamento previsto para {_data_br(fechamento)} · {pendencias} {'pendência' if pendencias == 1 else 'pendências'}",
                url=_url_fatura(fatura),
                gatilho=fechamento.isoformat(),
            ))
    return alertas


def resumo_semanal_gastos(usuario, segunda: date) -> list[ItemAlerta]:
    inicio = segunda - timedelta(days=7)
    fim = segunda - timedelta(days=1)
    dados = carregar_contribuicoes_dashboard(
        usuario,
        date_from=(inicio - timedelta(days=7)).isoformat(),
        date_to=fim.isoformat(),
        analysis_basis="competence",
        somente_parcelas_realizadas=True,
    )
    gastos = defaultdict(lambda: defaultdict(lambda: ZERO))
    totais = defaultdict(lambda: ZERO)
    controlaveis = defaultdict(lambda: ZERO)
    nomes = {None: "A classificar"}
    for contribuicao in dados["contribuicoes"]:
        valor = contribuicao.valor_indicador
        if valor == ZERO:
            continue
        registro = contribuicao.registro
        ambito = registro.evento.ambito if contribuicao.origem == "CONTA" else registro.ambito_exibicao
        categoria = _categoria_superior(contribuicao.categoria, dados["categorias"])
        categoria_id = categoria.pk if categoria else None
        if categoria:
            nomes[categoria_id] = categoria.nome
        periodo = contribuicao.data_analise >= inicio
        gastos[ambito, periodo][categoria_id] += valor
        totais[ambito, periodo] += valor
        if periodo and contribuicao.categoria and contribuicao.categoria.essencialidade in ESSENCIALIDADES_CONTROLAVEIS:
            controlaveis[ambito] += valor

    itens = []
    for ambito in ROTULOS_AMBITO:
        atual = gastos[ambito, True]
        anterior = gastos[ambito, False]
        if not atual and not anterior:
            continue
        aumentos = sorted(
            ((pk, valor - anterior.get(pk, ZERO)) for pk, valor in atual.items() if pk is not None),
            key=lambda item: (-item[1], nomes[item[0]], item[0]),
        )
        valores = {
            "Gastos líquidos da semana": totais[ambito, True],
            "Gastos líquidos da semana anterior": totais[ambito, False],
            "Gastos controláveis": controlaveis[ambito],
            "A classificar": atual.get(None, ZERO),
        }
        for ordem, (pk, aumento) in enumerate(aumentos[:3], start=1):
            if aumento <= ZERO:
                break
            valores[f"{ordem}. Aumento em {nomes[pk]}"] = aumento
        filtro = urlencode({
            "date_from": inicio.isoformat(), "date_to": fim.isoformat(),
            "status": Situacao.REALIZADO, "analysis_scope": ambito,
        })
        itens.append(ItemAlerta(
            assunto=str(ambito),
            grupo=_ambito(ambito),
            titulo=f"{_data_br(inicio)} a {_data_br(fim)}",
            detalhe="Comparação com a semana anterior · competência · lançamentos realizados",
            url=f"{reverse('eventos')}?{filtro}",
            valores=valores,
        ))
    return itens
