# Dossiê de Regras Financeiras

**Revisão documental** — 13/12/2026, com base no commit `79f799b`.
**Escopo** — Visão Geral, orçamentos, importações, lançamentos, cartões, faturas, categorização, API de previsões, notificações e PWA.
**Validação desta revisão** — leitura do código, templates, migrações e testes existentes. As execuções registradas em outubro permanecem no histórico da seção 22.

## 1. Objetivo do documento

Este documento consolida as regras financeiras identificadas no projeto Django `my-financeiro`. Ele distingue comportamento comprovado no código de comportamento parcial, não identificado, divergente ou recomendado. Não é uma especificação futura e não substitui os testes.

### Legenda de evidência

- **IMPLEMENTADO:** encontrado diretamente em código executável ou constraint.
- **PARCIAL:** existe, mas cobre apenas parte do cenário.
- **NÃO IDENTIFICADO:** não foi localizado código conclusivo.
- **DIVERGÊNCIA:** o comportamento atual difere da regra esperada/documentada.
- **RECOMENDAÇÃO:** melhoria sugerida; não está implementada.
- **CORRIGIDO:** risco ou divergência tratado pela implementação descrita neste documento.

## 2. Arquitetura relacionada ao domínio financeiro

### Stack e organização

- **Backend:** Django, ORM Django e templates server-rendered.
- **Banco:** PostgreSQL na configuração principal; SQLite pode ser selecionado por `DJANGO_USE_SQLITE=True` para validação local.
- **Frontend:** HTML/CSS/JavaScript embutido nos templates Django; não foi identificado um frontend React separado.
- **Aplicação:** projeto `my_financeiro`, app `financeiro`.
- **Camadas principais:** `financeiro/models.py` (persistência), `financeiro/forms.py` (entrada e validação), `financeiro/views.py`/`financeiro/urls.py` (HTTP), `financeiro/services/` (regras e consultas), `templates/` (apresentação), `financeiro/tests/` (Django TestCase).

### Fluxo geral

`template/formulário → view → service → ORM/repository implícito no service → banco`.

Não há uma camada `repository` nomeada; as consultas são feitas diretamente nos services e views. Os principais pontos são:

| Domínio | Arquivos principais |
|---|---|
| Contas e lançamentos | `financeiro/models.py`, `financeiro/services/lancamentos.py`, `financeiro/services/saldo_contas.py` |
| Cartões e faturas | `financeiro/services/cartoes_faturas.py`, `financeiro/services/fechamento_faturas.py` |
| Importação OFX/planilha | `financeiro/ofx.py`, `financeiro/services/importacao_ofx.py`, `financeiro/services/importacao_planilha.py` |
| Dashboard | `financeiro/services/dashboard.py`, `financeiro/views.py`, `templates/financeiro/dashboard.html` |
| Detalhamento do dashboard | `financeiro/services/detalhamento_dashboard.py`, `templates/financeiro/_dashboard_detalhamento.html` |
| Parcelas | `financeiro/services/cartoes_faturas.py`, `financeiro/services/parcelas_futuras.py` |
| Previsões e baixa | `financeiro/models.py` (`Titulo`, `Liquidacao`), `financeiro/services/titulos.py`, `financeiro/services/fechamento_faturas.py` |
| Classificação | `Categoria`, `RateioCategoria`, `RegraCategoria`, `financeiro/forms.py` |
| Orçamentos | `financeiro/services/orcamentos.py`, `financeiro/views.py`, `templates/financeiro/dashboard.html` |
| Cobertura dos gastos | `financeiro/services/cobertura_credito.py`, `financeiro/services/detalhamento_dashboard.py` |
| Integrações e previsões | `financeiro/api_views.py`, `financeiro/services/tokens_api.py`, `financeiro/services/previsoes.py` |
| Central de notificações | `financeiro/services/notificacoes.py`, comando `executar_central_notificacoes`, serviço `notificacoes` do Compose |
| PWA | `my_financeiro/pwa.py`, `pwa/service-worker.js`, `templates/pwa/` |

## 3. Modelo de dados

### Entidades e regras relevantes

| Entidade | Finalidade e relações |
|---|---|
| `Conta` | Conta corrente, poupança, carteira ou pagamento. Pertence ao usuário, possui saldo inicial, data de referência, limite de crédito e a opção `nao_compoe_dashboard`. |
| `Cartao` | Cartão de crédito; possui conta de pagamento padrão, limite, identificador externo, dia de fechamento e vencimento. |
| `Categoria` | Classifica receita, despesa ou transferência; pode ter pai, natureza, essencialidade e `computa_resultado`. |
| `Pessoa` | Beneficiário/pagador; nome único por usuário. |
| `EventoFinanceiro` | Fato financeiro lógico: natureza, descrição, data, vencimento, valor, pessoa, âmbito, situação e observação. |
| `RateioCategoria` | Liga evento a uma ou mais categorias com valor próprio. |
| `MovimentoConta` | Movimento efetivo de conta, com valor assinado, data efetiva, documento, histórico e chave de idempotência. |
| `SaldoContaPeriodo` | Cache mensal de entradas, saídas, saldo de fechamento e quantidade de movimentos. |
| `CompraCartao` | Compra original do cartão; liga evento, cartão, estabelecimento, valor total e quantidade de parcelas. |
| `ParcelaCartao` | Item de uma compra em uma fatura/ciclo, com número, total, valor, datas, categoria, pessoa e situação. |
| `Fatura` | Entidade persistida por cartão e ciclo `AAAA-MM`; armazena bruto, créditos, total próprio, transportado, exigido e status. |
| `SerieLancamentoRecorrente` | Vincula ocorrências materializadas de uma recorrência manual; registra usuário, quantidade e intervalo em meses. Cada evento da série possui `numero_recorrencia`. |
| `FechamentoFatura`/`ItemFechamentoFatura` | Snapshot versionado da composição no fechamento. |
| `Titulo` | Obrigação a pagar ou receber; pode apontar para conta, evento e fatura; mantém saldo aberto. |
| `Liquidacao` | Baixa total/parcial de título por movimento de conta, com origem, status e idempotência. |
| `ProgramacaoPagamento` | Reserva de pagamento futuro de um título; admite aplicação parcial. |
| `AplicacaoLiquidacaoProgramacao` | Valor de uma liquidação aplicado a uma programação. |
| `EvidenciaLiquidacao` | Prova de baixa por OFX de conta, OFX de cartão ou manual. |
| `SaldoTransportadoFatura` | Transporte de saldo aberto de uma fatura para outra do mesmo cartão. |
| `Importacao` | Lote OFX ou planilha, hash, adaptador, origem, destino, ciclo, período, saldo e totais. |
| `ItemImportacao` | Registro OFX ou de planilha normalizado, com conteúdo original, chave de conciliação, campos revisados, observação, ação, `revisado_em` e vínculos possíveis. |
| `VinculoTituloImportacao` | Reserva persistida de um título na conciliação manual múltipla de um item OFX de conta; registra o valor reservado e a liquidação efetivada na confirmação. |
| `RegraCategoria` / `RegraCategoriaCondicao` | Regra de categorização com prioridade, condições, operadores e combinador. O motor mantém compatibilidade com as regras legadas. |
| `Orcamento` | Limite mensal por categoria e âmbito, usado na tela de Orçamentos e no quadro de realizado e comprometimento da Visão Geral. |
| `TokenAcessoApi` | Token de integração por usuário, com prefixo, hash do segredo, indicação de revogação e registro de último uso. |
| `NotificacaoCentral` / `ExecucaoCentralNotificacao` | Notificação por usuário, tipo e data de referência. A execução é registrada por tipo e data, com estado e tentativas. |

### Enums principais

- `Situacao`: `REALIZADO`, `PREVISTO`, `PENDENTE`, `CANCELADO`.
- `NaturezaEvento`: `DESPESA`, `RECEITA`, `ESTORNO`, `PAGAMENTO_FATURA`, `TRANSFERENCIA`.
- `Ambito`: `PESSOAL`, `PROFISSIONAL`, `NAO_DEFINIDO`.
- `Fatura.Status`: `ABERTA`, `FECHADA`, `PAGA`, `PARCIAL`, `EM_CORRECAO`.
- `Titulo.Status`: `ABERTO`, `SUSPENSO`, `LIQUIDADO`.

**IMPLEMENTADO:** fatura, compra, parcela, título, liquidação e fechamento são entidades próprias; não é um modelo baseado apenas em lançamentos.

**IMPLEMENTADO:** a migration `0015_lancamentos_recorrentes` adiciona a série recorrente, os vínculos em `EventoFinanceiro` e a unicidade por série/número. A recorrência é exclusiva de lançamentos manuais; OFX e planilha não criam nem ampliam séries.

## 4. Lançamentos, contas e sinais

`EventoFinanceiro` é o registro lógico. Em conta, um evento realizado normalmente gera `MovimentoConta`; em cartão, gera `CompraCartao` e uma ou mais `ParcelaCartao`.

Em `financeiro/services/lancamentos.py`, `_valor_assinado` usa:

- despesa e pagamento de fatura: valor negativo;
- receita, estorno e transferência: valor positivo.

**IMPLEMENTADO:** o saldo de conta considera `MovimentoConta.valor` e somente eventos com situação `REALIZADO`. A data do saldo é `data_efetiva`, enquanto a listagem também exibe a data lógica do evento.

**PARCIAL:** `TRANSFERENCIA` existe como natureza, mas não foi identificada uma rotina específica que crie e vincule automaticamente os dois lados da transferência.

## 5. Fluxo completo de importação OFX

### Leitura e normalização

1. A view recebe o upload em `views.importar_ofx`.
2. `OFXParser.parse` (`financeiro/ofx.py`) decodifica bytes por encoding declarado, UTF-8, CP1252 ou Latin-1.
3. Tenta `ofxparse`; em falha usa parser tolerante.
4. Detecta conta ou cartão por estruturas `CREDITCARDMSGSRSV1`, `CCSTMTRS`, `CCACCTFROM` e `CCSTMTTRN`.
5. Extrai instituição, banco, identificador da conta, datas do statement, saldo, moeda e transações.
6. Transações carregam identificador/FITID, data, valor, descrição, tipo e documento.
7. `ContaOFXAdapter` e `CartaoOFXAdapter` validam a origem selecionada.
8. `criar_itens` cria `ItemImportacao` e preserva `registro_original`.
9. `natureza_sugerida` define a natureza inicial do item.
10. `_conciliar_item` verifica reimportações confirmadas, pagamentos de fatura e a regra estrita de pré-vínculo.
11. Para itens novos que continuam com a ação de criar, o motor aplica as regras de categorização elegíveis e usa o histórico recente para complementar categoria e âmbito.
12. O usuário pode manter, remover ou substituir a sugestão, procurar outro destino ou mudar a ação para criar/ignorar.
13. `confirmar_importacao` revalida os vínculos e executa a criação/vinculação em transação; ao final recalcula faturas e saldos. Uma falha reverte a confirmação e mantém o lote em revisão.

### Campos OFX efetivamente utilizados

`FITID`/identificador, `TRNTYPE`, `DTPOSTED`, `TRNAMT`, `MEMO`, `NAME`, `CHECKNUM`, `REFNUM`, `BANKID`, `ACCTID`, `ORG`/`FI`, `DTSTART`, `DTEND`, `DTASOF`, `BALAMT`, `CURDEF`. O parser de biblioteca também usa payee, routing number, account type, balance e currency quando disponíveis.

### Conta versus cartão

- **Conta** — preserva o sinal do movimento. Para operações comuns, débito é `DESPESA` e crédito é `RECEITA`. O motor de categorização mantém essa natureza, inclusive em regras de PIX. A identificação de pagamento de fatura tem tratamento próprio.
- **Cartão:** usa o ciclo informado no upload, identifica parcela por padrão `N/M` ou `N DE M` na descrição e cria/vincula parcelas. Quando existe `dia_fechamento`, a data da compra é comparada ao ciclo informado apenas para emitir aviso; o ciclo não é alterado automaticamente.
- **Bancos:** não há adaptadores específicos por instituição; há parser genérico e fallback tolerante.

**IMPLEMENTADO:** o ciclo do cartão continua sendo informado pelo usuário. A revisão OFX pode exibir aviso não bloqueante quando a data da transação sugere outro ciclo; `DTSTART`/`DTEND` não movem registros automaticamente.

## 6. Identificação, reimportação e duplicidade

`_chave_item` em `financeiro/services/importacao_ofx.py` produz um hash SHA-256. Origem, destino, ciclo e ocorrência sempre participam da chave. Quando existe FITID/identificador externo, ele é usado como identidade do item; sem identificador, a composição usa data, valor, documento e descrição normalizada. A ocorrência diferencia registros repetidos dentro do mesmo arquivo.

### Reimportação por chave/FITID

**IMPLEMENTADO:** a `chave_conciliacao` é confrontada com itens de lotes `CONFIRMADA` do usuário.

1. Se todos os registros anteriores possuem a mesma data, o mesmo valor e apontam para o mesmo resultado financeiro, o novo item fica `CONCILIADO` e reutiliza evento, movimento, título(s), parcela, evidência e classificação.
2. Se existe exatamente um registro anterior e a data ou o valor mudou, o item fica `DIVERGENTE`.
3. Se existem múltiplos registros anteriores e eles não satisfazem simultaneamente a igualdade de data/valor e de destino, o item fica `PENDENTE` e exige revisão.
4. Um pré-vínculo novo sugerido por data e valor permanece pendente até a revisão humana. O reconhecimento de um pagamento de fatura com evidência existente segue um fluxo próprio, descrito na seção 7.
5. Movimentos e parcelas consumidos por outra chave confirmada não são reutilizados silenciosamente.

O `hash_arquivo` identifica o conteúdo do lote para auditoria, mas não é único no modelo atual. A migration `0002_importacao_ofx_completa` removeu a constraint `uniq_importacao_usuario_hash` e manteve um índice por usuário/hash. Assim, o mesmo arquivo pode gerar um novo lote de auditoria, enquanto as chaves dos itens impedem a duplicação financeira.

**IMPLEMENTADO no banco:**

- `MovimentoConta(conta, chave_idempotencia)` único quando a chave não está vazia;
- `Liquidacao(titulo, chave_idempotencia)` único quando preenchida;
- `EvidenciaLiquidacao(usuario, tipo, chave)` única;
- `VinculoTituloImportacao(item, titulo)` único, com índices por item/título e título/liquidação para rastreabilidade da conciliação múltipla;
- `SaldoTransportadoFatura(titulo_origem, chave_idempotencia)` único;
- unicidades de fatura/ciclo, parcela/compra/número, série/número da recorrência e item/lote/posição.

### Cenários

| Cenário | Comportamento atual |
|---|---|
| A. Primeiro arquivo | Lote em revisão; confirmação cria ou vincula itens. |
| B. Mesmo arquivo | Novo lote de auditoria; itens já confirmados reutilizam os vínculos sem duplicar registros financeiros. |
| C. Outro arquivo com as mesmas transações | A chave de conciliação identifica as evidências já confirmadas. |
| D. Um destino novo exato | O vínculo é pré-selecionado, mas continua `PENDENTE` e editável. |
| E. Mais de um destino exato | A ação fica em vincular, sem escolha automática do destino. |
| F. Nenhum destino exato | `CRIAR/NOVO` é pré-selecionado; o usuário ainda pode pesquisar manualmente. |
| G. Um crédito/débito para vários títulos | Somente no OFX de conta, a revisão permite marcar títulos e confirma apenas com soma exata; um movimento gera uma liquidação por título. |

## 7. Busca manual, pré-vínculo e classificação

O sistema separa a sugestão automática estrita da busca manual mais ampla.

### Regra estrita de pré-vínculo

Para importação de conta, os destinos automáticos elegíveis são:

- título ativo e aberto, com tipo pagar/receber compatível, conta compatível, vencimento igual à data e saldo aberto igual ao valor absoluto; ou
- movimento da mesma conta e usuário, ainda não consumido, com data efetiva e valor assinado exatos.

Para cartão, a parcela precisa pertencer ao mesmo usuário, cartão e ciclo, estar `PREVISTO`, pertencer a fatura `ABERTA`, ter natureza compatível, ainda não ter sido consumida e possuir data e valor exatos. Quando o OFX informa `N/M`, número e total também devem coincidir. Na planilha, o número técnico inicial `1` não é tratado como marcador efetivo de parcela.

Resultados:

- um destino exato: `VINCULAR/PENDENTE`, com destino pré-selecionado;
- mais de um destino exato: `VINCULAR/PENDENTE`, sem escolha automática;
- nenhum destino exato: `CRIAR/NOVO` pré-selecionado.

A pré-seleção permanece editável. A confirmação revalida o destino e rejeita, por exemplo, parcela já realizada, fatura fechada ou destino consumido em outro vínculo.

O status `CONCILIADO` de um item durante a revisão indica que o destino já está identificado. Ele pode resultar de reimportação, de seleção manual ou do reconhecimento de um pagamento de fatura com evidência existente. A baixa, a realização de uma parcela prevista e as demais gravações financeiras pendentes acontecem ao confirmar o lote.

### Busca manual

`Buscar semelhantes` usa pontuação por valor, data, categoria, descrição e pessoa. Para cartão, esse escopo primeiro exige a mesma data e diferença de valor de no máximo um centavo; a pontuação ordena os candidatos restantes. `Buscar em todos` remove esse corte de semelhança, mas preserva as restrições estruturais.

Para parcelas, mesmo a busca ampla continua limitada a usuário, cartão, ciclo, situação `PREVISTO`, fatura `ABERTA`, natureza compatível e destino ainda disponível. Para conta, títulos continuam limitados a ativos/abertos, tipo compatível, saldo suficiente e conta selecionada ou ainda não definida; movimentos continuam limitados à mesma conta e usuário, sinal compatível e destino ainda não consumido.

### Conciliação manual de vários títulos por item OFX de conta

**IMPLEMENTADO:** exclusivamente na importação OFX de conta corrente, um item pode ser associado manualmente a dois ou mais títulos `ABERTO` compatíveis. Esse recurso não se aplica a movimento já realizado, parcela de cartão, OFX de cartão nem planilha.

Regras obrigatórias:

- os títulos pertencem ao mesmo usuário, têm tipo compatível com o sinal do item e pertencem à conta importada ou não possuem conta definida;
- cada título está ativo, `ABERTO` e com saldo positivo;
- a soma dos saldos abertos selecionados é exatamente igual ao valor absoluto do item OFX; não há baixa parcial, arredondamento ou saldo remanescente nesse fluxo;
- a seleção é sempre manual. A sugestão automática continua limitada a uma única correspondência exata por data e valor;
- a revisão exibe quantidade, total selecionado, valor do OFX e diferença, e não permite salvar enquanto a diferença não for zero.

Na confirmação, o lote, o item, a conta e todos os títulos são bloqueados e revalidados. O sistema cria ou reutiliza um único `MovimentoConta` idempotente do OFX e cria uma `Liquidacao` por título, com evidência individual. O título passa a `LIQUIDADO` quando sua totalidade é baixada; o `EventoFinanceiro` previsto de origem permanece `PREVISTO` como referência de planejamento.

Na reimportação pelo mesmo FITID/chave, os títulos e liquidações já conciliados são exibidos novamente sem criar novo movimento ou nova baixa. Ao desfazer o lote que criou a conciliação, as liquidações do grupo são removidas, os títulos são recalculados e o movimento importado é removido quando não estiver usado por outra importação confirmada.

### Classificação pelo histórico recente

A sugestão histórica é aplicada somente a itens `NOVO/CRIAR`. Para conta, examina movimentos realizados do mês-calendário anterior; para cartão, parcelas realizadas do ciclo anterior do mesmo cartão. Pagamentos de fatura, transferências e estornos são excluídos dessa inferência.

O sistema pode sugerir categoria quando ela está vazia e âmbito quando ele não foi informado explicitamente. Valores fornecidos na planilha são preservados pelo motor. As regras ativas são avaliadas antes do histórico. Descrição e valor exatos podem gerar sugestão quando a classificação histórica é inequívoca. Nos demais casos, é necessário um vencedor repetido, sem empate.

### Regras cadastradas e categoria do vínculo

O cadastro **Regras de categorização** permite criar, editar, duplicar e ativar ou inativar regras. O motor avalia condições com operadores de texto, valor e opções cadastradas, combina as condições conforme a configuração da regra e usa sua prioridade. Regras legadas continuam disponíveis para compatibilidade. Em OFX de conta, a natureza inicial é protegida durante a classificação. Categoria, pessoa e âmbito podem ser sugeridos conforme as regras do fluxo.

A categoria do destino vinculado preenche uma sugestão na revisão. Quando há vários títulos, a sugestão exige uma categoria única em comum. O usuário pode manter a categoria, escolher outra ou deixar **A classificar**. A confirmação aplica a categoria revisada à parcela ou aos eventos que o vínculo permite reclassificar. Ao substituir a categoria de um evento, o serviço recria o rateio com o valor integral na categoria escolhida. Se a categoria revisada estiver vazia e diferir da classificação atual, o serviço pode remover o rateio, conforme o destino. Essa revisão não altera o destino financeiro do item.

### Proteção de itens revisados

`ItemImportacao.revisado_em` protege o trabalho manual. A aplicação em massa valida lote e IDs, altera somente itens ainda não revisados, informa quantos foram preservados e falha sem gravações quando o escopo contém apenas itens revisados. A ação genérica `VINCULAR` não é aplicada em massa porque cada vínculo exige destino próprio. A edição individual de item revisado permanece disponível.

**IMPLEMENTADO:** baixa de título pode ser parcial; o saldo aberto não pode ser ultrapassado. A liquidação usa `Liquidacao`, não cria uma nova despesa para cada baixa.

## 8. Status e ciclo de vida

### Eventos e parcelas

- `REALIZADO`: entra no saldo de conta quando há movimento; entra na análise do dashboard quando natureza/categoria permitem.
- `PREVISTO`: gera `Titulo` quando aplicável, sem movimento efetivo. Uma parcela prevista entra na fatura projetada e pode compor a análise por competência quando vence no recorte.
- `PENDENTE`: existe como enum e bloqueia fechamento quando usado em parcela; não foi identificado fluxo completo de transição para evento de conta.
- `CANCELADO`: não compõe os totais confirmado ou projetado da fatura; permanece disponível para rastreabilidade da operação.

### Fatura e título

Fatura começa `ABERTA`, vai a `FECHADA` no fechamento, `PARCIAL` após baixa/transportes com saldo restante, `PAGA` quando o título é liquidado, e `EM_CORRECAO` quando reaberta com liquidações/transportes preservados. Título começa `ABERTO`, fica `LIQUIDADO` quando totalmente baixado, ou `SUSPENSO` em reabertura sem vínculos preservados.

## 9. Cartões, ciclos, parcelas e faturas

### Ciclo

O sistema usa a string `AAAA-MM` como ciclo. `proximo_ciclo` soma meses por índice calendário e continua sendo usado para as parcelas seguintes. O ciclo inicial continua sendo informado pelo usuário.

**IMPLEMENTADO** — `Fatura.ciclo` representa o mês esperado de vencimento ou pagamento. `aviso_ciclo_cartao` usa primeiro o mês do vencimento explícito. Sem essa referência, usa os dias cadastrados de fechamento e vencimento. Uma compra até o fechamento, inclusive, pertence ao fechamento daquele mês. Uma compra posterior usa o fechamento do mês seguinte. Se o vencimento daquele mês for posterior ao fechamento aplicável, esse é o mês esperado. Se o vencimento for no mesmo dia ou antes do fechamento, o ciclo esperado avança mais um mês.

Por exemplo, uma compra de 22/10/2026 em cartão com fechamento no dia 1 e vencimento no dia 9 sugere `11/2026`. Para a parcela 2/2 do mesmo exemplo, a estimativa pela data da compra sugere `12/2026`. O deslocamento de `N - 1` meses se aplica quando a estimativa usa a data da compra e há uma parcela `N/M`. Com vencimento explícito, vale o mês do próprio vencimento.

O aviso preserva o ciclo informado e permite gravar ou confirmar. Sem vencimento explícito e sem referência de fechamento, o aviso não é emitido. Os cálculos limitam dias inexistentes ao último dia do mês, com suporte à virada de ano. Ajustes por fim de semana, feriado ou calendário bancário estão fora do cálculo.

### Parcelamento

`criar_compra_cartao` cria um `EventoFinanceiro`, uma `CompraCartao` e N parcelas, uma em cada ciclo. No cadastro manual, divide o total em centavos e distribui o resto entre as primeiras parcelas. A primeira parcela recebe a situação informada e as demais começam `PREVISTO`. Na importação de planilha, a mesma rotina recebe o valor unitário e o repete em cada parcela, conforme a seção 31.

Na criação, `resolver_vencimento_fatura` usa o vencimento da fatura de cada ciclo. Se ele estiver ausente, calcula a data pelo ciclo e pelo dia de vencimento do cartão, limitado ao último dia do mês. A edição de parcela é individual. O fluxo de exclusão depende da origem do lançamento e do vínculo com a fatura.

**IMPLEMENTADO:** OFX de cartão reconhece parcela efetiva e pode conciliá-la com parcela prevista. Divergência de valor é rejeitada na validação automática, ficando para revisão.

### Fatura

`recalcular_fatura` mantém a composição operacional persistida: soma parcelas `REALIZADO`, despesas entram em `total_bruto`, estornos/receitas em `total_creditos`, e `total = bruto - créditos`. Transporte confirmado/incorporado é somado em `total_transportado`; `total_exigido = total + transportado`.

Na apresentação, `financeiro/services/cartoes_faturas.py::calcular_totais_parcelas` é a composição compartilhada pelo dashboard e pela tela de cartões:

- `total_confirmado`: somente parcelas `REALIZADO`;
- `total_projetado`: parcelas `REALIZADO`, `PREVISTO` e `PENDENTE`;
- ambos excluem `CANCELADO` e `PAGAMENTO_FATURA`;
- `ESTORNO` e `RECEITA` reduzem os dois totais;
- saldo transportado permanece separado e não é incorporado ao total projetado; compõe o saldo exigível operacional da fatura.

Fechamento exige que não existam parcelas `PREVISTO`/`PENDENTE`, cria snapshot e um único `Titulo` a pagar vinculado à fatura. Pagamento parcial é suportado por `Liquidacao`, `saldo_aberto` e status `PARCIAL`. Saldo aberto pode ser transportado para outra fatura do mesmo cartão, mediante ação explícita ou identificação de “saldo anterior” no OFX.

A tela de faturas diferencia os itens confirmados, previstos, pendentes e cancelados. Quando existem itens que impedem o fechamento, sinaliza as pendências e explica o bloqueio da ação.

**IMPLEMENTADO:** não foi identificada duplicação de despesa no fechamento; o pagamento é obrigação/liquidação e saída de conta. A alteração de apresentação não altera `Fatura.total`, `Fatura.total_exigido`, `Titulo.saldo_aberto` ou o fluxo de pagamento.

## 10. Pagamento de fatura: resultado versus caixa

O fluxo é:

`compra cartão → parcela/fatura → fechamento → título a pagar → movimento negativo na conta → liquidação`.

O pagamento manual cria evento `PAGAMENTO_FATURA` e movimento negativo. Na Visão Geral, `_criar_contribuicao_analitica` exclui `PAGAMENTO_FATURA` e `TRANSFERENCIA` do resultado. O movimento continua no fluxo e no saldo da conta.

**IMPLEMENTADO:** essa é a regra equivalente a `computaResultado = false` para pagamento de fatura, embora a categoria possa existir com esse campo falso. A exclusão do dashboard é pela natureza, portanto protege o caso mesmo se a categoria estiver ausente.

A listagem de lançamentos apresenta os movimentos de conta de pagamento de fatura e exclui itens de cartão dessa natureza. Cada indicador deve ser interpretado pela sua base de cálculo.

## 11. Categorias e `computa_resultado`

Categoria possui tipo (`DESPESA`, `RECEITA`, `TRANSFERENCIA`), natureza (`PESSOAL`, `EMPRESARIAL`, `AMBOS`), essencialidade e `computa_resultado`.

Na análise que compõe o resultado, um rateio com `computa_resultado=False` fica de fora. As despesas dessas categorias aparecem em visão consultiva, com detalhamento próprio e total separado na matriz mensal. Sem categoria, o valor pode entrar na análise como **A classificar** quando o filtro de natureza é `all`. Categorias filhas são agrupadas pela superior nos gastos por categoria. Essencialidade e natureza usam a categoria do rateio.

**IMPLEMENTADO:** `computa_resultado` controla receitas, despesas, créditos e resultado analítico. Categorias não computáveis não são somadas nesses indicadores.

**IMPLEMENTADO:** movimentos realizados continuam afetando integralmente saldo atual e fluxo de caixa, independentemente da categoria. Títulos futuros usam a proporção computável dos rateios; títulos 100% não computáveis ficam fora do saldo/fluxo projetado. Faturas e limites de cartão permanecem independentes da categoria.

## 12. Fluxo de caixa x resultado financeiro

| Conceito | Base atual |
|---|---|
| Resultado | Receitas menos despesas líquidas. Usa movimentos realizados de conta pela data do evento e, no cartão, parcelas mensais por competência ou o valor integral pela data da compra. Pode incluir títulos previstos elegíveis de conta quando a opção é ativada. Exclui pagamentos de fatura, transferências e categorias fora do resultado. |
| Fluxo de caixa | Movimentos realizados de conta por sinal; entradas positivas e saídas negativas, incluindo pagamento de fatura e demais movimentos. |
| Saldo atual | Saldo inicial + movimentos realizados até o fim do período. Usa `SaldoContaPeriodo` quando disponível. |
| Projeção | Saldo atual + títulos a receber previstos - títulos a pagar previstos, incluindo programação residual. |
| Obrigação do cartão | Fatura/título/parcelas e transportes; não é saída de conta até a liquidação. |

## 13. Composição dos indicadores do Dashboard

A Visão Geral é produzida por `financeiro/services/dashboard.py::consultar_dashboard`, chamado por `financeiro/views.py::dashboard`. O intervalo principal é inclusivo e usa `date_from` e `date_to`, aceitando `DD/MM/AAAA` e ISO. O mês corrente é o padrão e `period=AAAA-MM` permanece por compatibilidade. A evolução termina no mês da data final selecionada.

### Base da análise e previsões de conta

- **Competência financeira** (`analysis_basis=competence`, padrão) — no cartão, reconhece as parcelas pelo vencimento no intervalo. A consulta analítica não impõe a situação `REALIZADO`. Parcelas previstas, pendentes e canceladas ainda presentes no recorte podem contribuir, conforme a natureza e a categoria. O indicador de fatura confirmada aplica um filtro próprio por situação. Na conta, a competência usa a data do evento.
- **Data da compra** (`analysis_basis=purchase`) — no cartão, reconhece o valor integral da compra pela data original, sem repetir a compra a cada parcela. Quando o total é estimado, o detalhamento indica a estimativa. A conta continua sendo analisada pela data do evento.
- **Previsões de conta** (`include_account_forecasts=1`) — inclui na análise os títulos ativos e abertos com saldo positivo, vinculados a um evento `PREVISTO` e às contas do recorte. O intervalo usa a data do lançamento do evento. Quando há rateios, a contribuição distribui o saldo aberto proporcionalmente. A opção vem desativada. Saldo atual e caixa realizado seguem os movimentos efetivos.

Os pontos de atenção e comparações de resumo usam o intervalo imediatamente anterior de mesma duração para períodos parciais e o mês anterior para um mês completo. O painel **Comparativo de receitas e despesas** recua o intervalo selecionado em um mês-calendário. Na base por compra, o painel é apresentado como **Receitas versus gastos assumidos**.

| Indicador | Fonte e fórmula | Previsto | Filtros |
|---|---|---|---|
| Receitas | Contribuições com natureza `RECEITA`, em valor absoluto. | Conforme as fontes da base da análise. | intervalo, conta, cartão, origem, natureza, base da análise e categoria computável. |
| Despesas | Despesas brutas menos estornos elegíveis de despesas. `resumo.despesas` representa o valor líquido. | Conforme as fontes da base da análise. | mesmos filtros. |
| Créditos analíticos | Estornos com categoria do tipo `DESPESA` e `computa_resultado=True`. | Conforme as fontes da base da análise. | mesmos filtros. |
| Resultado | `receitas - despesas líquidas`. | Conforme as fontes da base da análise. | mesmos filtros. |
| Entradas/Saídas | `_fluxo_movimentos` sobre `MovimentoConta` realizado; sinal do movimento. | Não | período e conta; selecionar somente um cartão não restringe as contas nem o caixa. |
| Saldo atual | `_saldo_contas`/`saldo_conta_ate`; saldo inicial + movimentos até `fim`. | Não | contas selecionadas. |
| Saldo projetado | saldo atual + recebimentos previstos - saídas previstas. | Sim | contas e período de previsão. |
| Fatura confirmada | `calcular_totais_parcelas` sobre parcelas cujo vencimento está no intervalo selecionado; somente `REALIZADO`, com cancelados e pagamentos de fatura excluídos e créditos reduzindo o valor. | Não | cartão e intervalo de vencimento. |
| Fatura projetada | `calcular_totais_parcelas` sobre parcelas do mesmo recorte com situação `REALIZADO`, `PREVISTO` ou `PENDENTE`, com a mesma exclusão de cancelados/pagamentos e abatimento de créditos. `faturaAtual` permanece compatível e representa este valor. | Sim | cartão e intervalo de vencimento. |
| Gastos por categoria | Categorias superiores, com percentuais sobre despesas líquidas positivas. Despesas fora do resultado têm aba consultiva. | Conforme a análise. | Categoria computável ou consultiva, intervalo, origem, natureza e base da análise. |
| Composição por essencialidade | Soma por `ESSENCIAL`, `NECESSARIO_VARIAVEL`, `PROFISSIONAL`, `ESTILO_VIDA`, `SUPERFLUO`, `FINANCEIRO`. | Conforme a análise. | mesmos filtros da análise computável. |
| Distribuição por natureza | Soma `PESSOAL`, `EMPRESARIAL`, `AMBOS`. | Conforme a análise. | mesmos filtros da análise computável. |
| Gastos controláveis | Soma `ESTILO_VIDA + SUPERFLUO` e percentual sobre despesas líquidas. | Conforme a análise. | mesmos filtros da análise computável. |
| Simulador | Primeiros 10 gastos positivos por categoria, com cenário inicial de 20% de economia mensal e projeção anual. | Conforme a análise. | depende das categorias atuais. |
| Compromissos | títulos ativos com saldo aberto nos próximos 7/30 dias. | Sim | contas e datas correntes. |
| Pontos de atenção | Alertas de orçamento e sinais da análise, como aumento de categoria, proporção de controláveis e encargos. | Conforme o indicador de origem. | orçamento do mês e comparação com o período anterior. |
| Evolução | Seis ciclos de receita, despesa e resultado, terminando no mês de referência. | Conforme a análise. | mesmos filtros da análise computável. |
| Matriz mensal por categoria | Doze meses até o mês de referência, com categorias e subcategorias, variações mensais e totais computável, consultivo e analisado. | Conforme a análise. | contexto dos filtros e base da análise. |
| Cobertura dos gastos do mês | Compara receitas com saídas e obrigações de conta e com o valor integral das compras de cartão. Apura cobertura pela renda e com saldo inicial, além da primeira dependência e do déficit máximo. | Separa realizados e previstos segundo a regra própria do indicador. | Recorte da Visão Geral e data da compra para o cartão. |
| Orçamento do mês | Limite, realizado, comprometimento e alertas por categoria no mês completo da data final. | Usa as contribuições de cartão da base escolhida. As previsões de conta não entram. | Base da análise e composição das contas da Visão Geral. |
| Limite de cartão | Faturas abertas usam parcelas válidas, créditos/estornos, transportes do destino e estimativas futuras; fechadas, parciais ou em correção usam saldo aberto de título ativo, positivo e não liquidado. Faturas pagas e títulos liquidados/inativos não comprometem limite. | Sim | cartões filtrados; mês corrente como ciclo base, independentemente do intervalo principal. |

### Observações do dashboard

- Dashboard e tela de cartões usam a mesma fórmula em `calcular_totais_parcelas`. Os valores coincidem quando recebem o mesmo conjunto temporal de parcelas; o dashboard recorta por vencimento no intervalo, enquanto a tela de cartões consulta a igualdade de `Fatura.ciclo`.
- `resumo.faturaAtual` e `metricas.fatura` continuam disponíveis para compatibilidade e representam explicitamente o total projetado.
- O dashboard também expõe `faturaConfirmada`/`faturaProjetada` e `compromissos.fatura_confirmada`/`fatura_projetada` para apresentação separada.
- O filtro de conta restringe cartões pela `conta_pagamento_padrao`; isso não significa que a compra ocorreu na conta. A relação não é invertida: selecionar somente um cartão não filtra as contas usadas no saldo ou no fluxo de caixa.
- A composição analítica ignora pagamentos/transferências por natureza e ignora categorias não computáveis, mas o fluxo de caixa não aplica essa exclusão.
- `NEUTRO` não está em `ESSENCIALIDADES_COMPOSICAO`; portanto não aparece como bloco da composição, embora categorias neutras possam existir.
- A mesma despesa líquida alimenta KPIs, categorias, essencialidade, natureza, gastos controláveis, percentuais, comparação, evolução e detalhamento. Fluxo de caixa, saldo, fatura e limite preservam suas bases próprias.
- No limite, estimativas já materializadas são eliminadas pela chave `(compra_id, numero)`. O percentual financeiro pode exceder 100%, mas a largura visual da barra é limitada a 100%.
- O painel de posição por conta calcula seu saldo atual até a data de hoje, mesmo quando o intervalo principal é histórico. Suas previsões usam o fim do intervalo selecionado como horizonte; o limite de cartão permanece ancorado no mês corrente.
- A opção `Conta.nao_compoe_dashboard` retira a conta da seleção e dos cálculos de conta da Visão Geral, inclusive no realizado do quadro de orçamento desse painel. Cartões seguem as regras próprias do filtro e da conta padrão de pagamento. A conta continua disponível nos cadastros e fluxos de lançamentos e importações.
- Na listagem de contas, o saldo atual é apurado até hoje e a projeção usa o fim do mês corrente. A listagem de cartões apresenta indicadores de limite do ciclo atual.

### Orçamentos

A tela **Orçamentos** cadastra limites por mês, categoria e âmbito, mostra o valor apresentado como realizado e oferece clonagem entre meses e importação de despesas do período como ponto de partida para o orçamento. O cálculo dessa tela usa competência financeira. A clonagem e a importação oferecem prévia e dois modos. O modo completo substitui os orçamentos do mês de destino. O modo parcial preserva os existentes e cria as combinações de categoria e âmbito que faltam.

O quadro **Orçamento do mês** na Visão Geral usa o mês completo da data final, mesmo com um intervalo parcial. O valor apresentado como realizado de cartão usa as contribuições da base escolhida, com as regras de elegibilidade descritas acima. Na conta, usa movimentos realizados pela data do lançamento. Os filtros de conta, cartão, origem, natureza e inclusão de previsões usados na análise principal não alteram esse quadro. A opção de composição da conta é aplicada nesse contexto. Os links de detalhamento preservam a base escolhida.

### Cobertura dos gastos do mês

A cobertura usa o valor integral das compras elegíveis no cartão pela data original, inclusive se parceladas ou cobradas em ciclos futuros. Classifica cada compra como realizada ou prevista. Trata os pagamentos de fatura como compromissos anteriores, desconsidera transferências próprias e abate estornos conforme as regras do indicador. Seu detalhamento mostra a composição e a evolução diária, com a origem dos valores e a identificação de estimativas.

### Detalhamento dos indicadores

Os indicadores com detalhamento abrem um modal consultivo. Entre eles estão essencialidade, categoria superior, subcategoria, natureza, gastos controláveis, cobertura dos gastos e categorias do orçamento. Conforme o indicador, o modal preserva a base da análise e a opção de previsões, consolida rateios e estornos, mostra as observações e oferece ligação para a listagem de lançamentos. A edição e a exclusão ficam na listagem.

O endpoint exige autenticação e isolamento por usuário. Indicador inválido ou categoria pertencente a outro usuário é rejeitado.

### Ocultação visual de valores

A Visão Geral possui controle para ocultar valores monetários e percentuais da página inteira. A preferência é armazenada somente no navegador, em `localStorage`, com a chave `my-financeiro.dashboard.values-hidden`; não há persistência em banco nem sincronização entre dispositivos.

O mascaramento é reaplicado ao modal carregado dinamicamente e aos cálculos do simulador. Textos, percentuais, tooltips e atributos ARIA numéricos são ocultados, enquanto cores, barras e proporções permanecem visíveis. Trata-se de privacidade visual, não de controle de acesso ou criptografia. Se o armazenamento local estiver indisponível, o dashboard continua funcionando, mas a preferência pode não persistir.

## 14. Previsões, realizados e recorrência manual

Ao criar um lançamento de conta previsto, `criar_lancamento` registra um evento `PREVISTO` e um `Titulo`, sem movimento de conta. O título pode entrar na projeção de caixa e, quando o usuário ativa **Previsões de conta**, na análise da Visão Geral. O saldo atual usa os movimentos realizados.

Quando um OFX é vinculado ao título, `_confirmar_vinculo_titulo` cria o evento realizado/movimento e chama `liquidar_titulo`; pode copiar rateios proporcionalmente. O título mantém saldo aberto em baixa parcial.

Parcela prevista é realizada no vínculo de OFX de cartão, atualizando situação e valor. A fatura é recalculada.

### Recorrência implementada

A recorrência disponível é manual e materializada no momento da criação. Não é um agendador que cria registros posteriormente em segundo plano.

O usuário informa quantidade de ocorrências e intervalo em meses inteiros. O sistema cria eventos independentes ligados pela mesma `SerieLancamentoRecorrente`:

- a primeira ocorrência mantém a situação escolhida;
- as ocorrências seguintes são criadas como `PREVISTO`;
- cada ocorrência mantém o valor integral;
- datas, vencimentos e ciclos avançam pelo intervalo informado;
- recorrência de conta com mais de uma ocorrência exige vencimento;
- no cartão, cada ocorrência é uma compra independente, não uma parcela de uma única compra.

Ao editar uma ocorrência, o usuário pode alterar somente ela ou replicar os campos permitidos para as futuras ainda previstas. A opção “Manter agenda original” preserva data, vencimento, ciclo e situação de cada ocorrência.

A exclusão opcional de futuros atinge somente ocorrências posteriores `PREVISTO` e editáveis. São preservados lançamentos realizados, importados, títulos liquidados/programados e compras em faturas bloqueadas. OFX e planilha permanecem fora da recorrência.

As ocorrências são materializadas na criação manual. O agendador da Central de notificações, descrito na seção 33, consulta previsões já existentes.

### Observações de lançamentos e importações

A observação informada pelo usuário percorre os fluxos de conta, cartão, OFX e planilha. Na listagem de lançamentos e no detalhamento do dashboard ela é exibida integralmente em linha adicional, preservando quebras de linha e omitindo o bloco quando vazia.

Os importadores não acrescentam mais textos técnicos como `Importado do lote #N.` ou `Compra futura importada de planilha.`. Uma chave `observacao` explicitamente vazia permanece vazia; somente a ausência da chave pode acionar um fallback legado.

A migration de dados `0014_remover_observacoes_automaticas_importacao` remove somente o marcador automático e seu sufixo, preserva o texto revisado anterior ao marcador e esvazia observações que continham apenas o texto técnico. A remoção histórica não possui reversão automática.

### Clonagem e pessoa em texto livre

A ação de clonar abre um novo formulário preenchido a partir do lançamento de origem, mas não grava nada antes da confirmação. Data e vencimento são limpos para nova escolha; em cartão, a referência copiada corresponde a uma compra de uma parcela, sem duplicar silenciosamente todo o parcelamento original. O novo lançamento é independente do anterior.

O formulário aceita selecionar uma `Pessoa` do próprio usuário ou manter apenas `pessoa_nome_livre`. Texto livre é salvo no lançamento e nas parcelas aplicáveis, sem criar silenciosamente um cadastro de pessoa. Se o texto continuar igual à pessoa selecionada na lista, o vínculo cadastrado é preservado e o campo livre é limpo; se o usuário alterar o texto, prevalece o nome livre.

## 15. Estornos, créditos e valores negativos

No cartão, estorno é natureza `ESTORNO` e reduz a fatura por `total_creditos`; receita também é tratada como crédito em várias somas. OFX positivo é associado a estorno no vínculo de parcela, enquanto débito negativo é associado a despesa. O parser preserva o sinal original.

**NÃO IDENTIFICADO:** regra específica de vínculo automático de estorno a uma compra original; o código trata o crédito no total e na natureza, mas não localiza uma associação obrigatória por compra.

## 16. Datas, filtros e agrupamento

- `EventoFinanceiro.data`: data lógica/competência exibida.
- `MovimentoConta.data_efetiva`: data usada para caixa, saldo e filtro de movimentos realizados.
- `EventoFinanceiro.vencimento`/`Titulo.vencimento`: previsão/obrigação.
- `CompraCartao.data_compra`/`ParcelaCartao.data_original`: data de compra exibida.
- `ParcelaCartao.vencimento`: vencimento da parcela; não define sozinho o ciclo.
- `Fatura.ciclo`: chave do ciclo e filtro de fatura/dashboard de cartão.
- `Importacao.data_*`: metadados do arquivo.

Na Visão Geral, a análise de conta usa `EventoFinanceiro.data` e saldo e caixa usam `MovimentoConta.data_efetiva`. No cartão, a base analítica determina o uso do vencimento da parcela ou da data original da compra. A interface exibe intervalo, conta, cartão, Base da análise e Previsões de conta. Origem e natureza são parâmetros aceitos no backend, inclusive em links de detalhamento.

### Filtros da página de lançamentos

Na primeira abertura, quando `date_from` e `date_to` não foram enviados, o sistema preenche o primeiro e o último dia do mês atual. Datas submetidas pelo usuário, inclusive valores explicitamente vazios, não são substituídas pelo padrão.

- período mensal em conta: filtra por `EventoFinanceiro.data`;
- intervalo explícito em conta: filtra pela data do evento;
- período mensal em cartão: exige igualdade com `Fatura.ciclo`;
- intervalo explícito em cartão: filtra pelo vencimento da parcela;
- a tabela exibe separadamente a data original da compra e o vencimento da fatura/parcela.

Os filtros podem combinar conta, cartão, origem, categoria, categoria superior, natureza do lançamento, natureza/essencialidade da categoria, `computa_resultado`, pessoa, situação e busca textual. “Categoria superior” lista somente categorias sem pai; “Categoria” lista categorias com pai usando `Filha (Pai)`. Selecionar uma superior inclui seus descendentes. A propriedade/isolamento por usuário é aplicada nas consultas principais.

### Agrupamento visual por fatura

A opção de agrupar lançamentos de cartão por fatura é exclusivamente visual e executada depois dos filtros:

- linhas de conta permanecem individuais;
- linhas de cartão são agrupadas por `fatura_id`;
- faturas e ciclos diferentes não são misturados;
- a linha consolidada mostra cartão, ciclo, vencimento, status, quantidade e total filtrado;
- ações individuais de editar, clonar ou excluir não são apresentadas;
- desligar a opção restaura as linhas analíticas.

Os totalizadores são calculados antes da consolidação; portanto, o agrupamento não altera valores financeiros. O vencimento persistido da fatura é usado sempre que estiver preenchido, independentemente do status; na ausência dele, o sistema calcula a data pelo ciclo e pelo dia de vencimento do cartão.

## 17. Regras no frontend

Forms e templates aplicam validações de entrada: cartão exige cartão; pagamento de fatura exige conta, cartão, ciclo e situação realizado; parcelamento só aceita despesa e limita quantidade; filtros e opções de ciclo são apresentados no template. Templates exibem totais, sinal, marcadores de parcela e ações conforme o contexto.

**IMPLEMENTADO:** os totais de composição de fatura usados no dashboard e na tela de cartões foram centralizados no backend em `calcular_totais_parcelas`; os templates apenas exibem os valores e rótulos recebidos.

**IMPLEMENTADO:** divergências de data/ciclo são exibidas como aviso no formulário de compra manual e na revisão OFX. O aviso não é erro de validação, não muda o status do item e não impede confirmação/gravação.

**IMPLEMENTADO:** o layout registra a PWA, oferece instalação quando o navegador disponibiliza `beforeinstallprompt` e mantém o mesmo loading de navegação/formulários nas telas autenticadas e no login. A presença do botão não garante que a instalação esteja disponível: isso depende do navegador e de contexto seguro.

## 18. Regras no backend

As regras principais estão em:

- `financeiro/services/importacao_ofx.py`: fingerprint, classificação, candidatos, pré-vínculo, confirmação, desfazimento, criação de eventos/parcelas e recálculo de fatura.
- `financeiro/services/importacao_planilha.py`: leitura XLSX/CSV, planejamento de compras, duplicidade e reaproveitamento do pipeline de revisão.
- `financeiro/services/fechamento_faturas.py`: fechamento, título, programação, baixa, pagamento manual, transporte e reabertura.
- `financeiro/services/cartoes_faturas.py`: compra parcelada, distribuição de centavos, ciclo informado e edição de parcela.
- `financeiro/services/dashboard.py`: resultado líquido, caixa, projeções, categorias, essenciais, economia, alertas, limites e leitura do total projetado compartilhado.
- `financeiro/services/detalhamento_dashboard.py`: composição consultiva dos indicadores e ligação com lançamentos filtrados.
- `financeiro/services/orcamentos.py` e `financeiro/services/cobertura_credito.py`: realizado e alertas de orçamento, cobertura pela renda e pelo saldo inicial.
- `financeiro/services/regras_categoria.py`: condições, prioridade, aplicação das regras de categorização e sugestões manuais.
- `financeiro/api_views.py`, `financeiro/services/previsoes.py`, `financeiro/services/tokens_api.py` e `financeiro/services/notificacoes.py`: consulta autenticada e processamento das previsões diárias.
- `financeiro/services/cartoes_faturas.py::calcular_totais_parcelas`: composição confirmada/projetada de fatura.
- `financeiro/services/cartoes_faturas.py::aviso_ciclo_cartao`: validação informativa da data contra o fechamento.
- `financeiro/services/saldo_contas.py`: reprocessamento mensal e saldo por data.
- `financeiro/services/lancamentos.py`: criação, recorrência, edição, exclusão segura, filtros, agrupamento e assinatura de valores.
- `my_financeiro/pwa.py` e `pwa/service-worker.js`: manifesto, ícones, service worker e fallback offline.
- `financeiro/models.py`: enums, relações e constraints.

## 19. Regras no banco

Há foreign keys com `PROTECT`, `CASCADE` ou `SET` conforme entidade; constraints únicas para fatura/ciclo, parcela, rateio, título por fatura, série/número recorrente, idempotência e evidência. Não foram identificados triggers ou procedures de banco. A maior parte da regra de negócio está no Python.

O app `financeiro` tem migrações versionadas de `0001` a `0023`.

| Migração | Mudança registrada |
|---|---|
| `0014` | Limpeza de observações automáticas antigas da importação. |
| `0015` | Persistência das séries de recorrência manual. |
| `0016` | Vínculo persistido de vários títulos a um item de importação. |
| `0017` e `0018` | Cadastro de regras com condições, migração das regras legadas e atualização dos rótulos do motor. |
| `0019` | Renomeação do índice de `SaldoContaPeriodo`. |
| `0020` | Opção de retirar uma conta da composição da Visão Geral. |
| `0021` | Tokens de acesso à API. |
| `0022` | Notificações e controle de execução da Central. |
| `0023` | Tipos complementares de aviso e estado por usuário, tipo e assunto. |

Para verificar quais migrações foram aplicadas, consulte `showmigrations financeiro` no ambiente correspondente. A lista acima descreve os arquivos versionados.

## 20. Matriz de impacto atual

| Evento | Saldo conta | Receita | Despesa | Fatura | Fluxo caixa | Resultado |
|---|---:|---:|---:|---:|---:|---:|
| Receita recebida | Sim | Sim | Não | Não | Entrada | Sim |
| Despesa em conta | Sim | Não | Sim | Não | Saída | Sim se categoria computável |
| Compra cartão | Não | Conforme a natureza | Conforme a base da análise | Sim | Não imediato | Pela parcela por competência ou pelo valor integral na data da compra, conforme a elegibilidade da categoria |
| Parcela prevista | Não | Conforme a natureza e a base | Pode entrar por competência | Somente na projeção | Não | Pode entrar na análise de cartão conforme a base |
| Pagamento de fatura | Sim | Não | Não no dashboard | Reduz título | Saída | Não |
| Transferência própria | Depende do movimento | Não | Não no dashboard | Não | Sim | Não no dashboard |
| Saque | Sim | Não | Depende da categoria/natureza | Não | Saída | Depende; não há rotina patrimonial específica identificada |
| Estorno cartão | Não | Não | Reduz a despesa líquida quando elegível | Reduz por crédito | Não imediato | Melhora o resultado quando ligado a categoria de despesa computável |
| Lançamento previsto de conta | Não | Pode entrar na análise opcional | Pode entrar na análise opcional | Conforme vínculo com fatura | Apenas projetado | Pode entrar com **Previsões de conta** e título elegível |
| Empréstimo | Depende do evento lançado | Depende | Depende | Não identificada | Depende | Depende da natureza/categoria |
| Tarifa bancária | Sim se movimento | Não | Sim se classificada | Não | Saída | Sim se `computa_resultado=True` |

## 21. Matriz `computa_resultado`

| Operação | Tipo | Recomendado | Impacta saldo | Impacta resultado atual |
|---|---|---:|---:|---:|
| Receita normal | RECEITA | Sim | Sim quando realizada | Sim |
| Despesa normal | DESPESA | Sim | Sim em conta / não no momento da compra cartão | Sim |
| Compra cartão | DESPESA | Sim | Não imediato | Conforme a base da análise e a categoria computável |
| Pagamento fatura | PAGAMENTO_FATURA | Não | Sim | Não |
| Transferência própria | TRANSFERENCIA | Não | Sim nos lados | Não |
| Saque | DESPESA/TRANSFERENCIA conforme cadastro | Não | Sim | Depende da implementação/categoria |
| Juros | DESPESA | Sim | Sim | Sim |
| Tarifa | DESPESA | Depende | Sim | Depende da categoria |
| Ajuste de saldo | Não identificado como operação própria | Não | Depende | Não deveria duplicar resultado |

As colunas “Recomendado” são orientação de domínio, não afirmação de que exista uma configuração automática para cada operação.

## 22. Testes e cobertura atual

As suítes de `financeiro/tests/` incluem parser de OFX, importação e reimportação, conciliação, cartão e fatura, fechamento e pagamentos, parcelas futuras, lançamentos, categorias, pessoas, menu e formatação.

Há testes para parcelamento unitário de planilha, categoria revisada em vínculo, natureza do OFX pelo sinal, regras de categorização, base da análise, previsões de conta, cobertura dos gastos, realizado de orçamento, composição da Visão Geral e indicadores dos cadastros. As suítes também cobrem API de previsões, Central de notificações, PWA, migração de observações e isolamento por usuário.

### Registro de verificação de 19/10/2026

- `manage.py check`: aprovado, sem problemas.
- `manage.py test financeiro.tests --keepdb`: 258 testes aprovados.
- a expectativa textual do modal de lançamentos foi reconciliada com a orientação atual sobre lançamento único, compra parcelada e recorrência.
- `showmigrations financeiro`: migrations `0001` a `0015` aplicadas.
- `git diff --check`: sem erro de whitespace nos arquivos rastreados; apenas avisos LF/CRLF.

Os resultados acima pertencem à execução registrada em outubro. A seção 19 descreve a cadeia atual de migrações versionadas e a seção 28 indica o alcance da revisão de dezembro.

## 23. Inconsistências e riscos identificados

### ALTO — Mesmo conceito de fatura usava fórmulas diferentes — CORRIGIDO

O dashboard e a tela de faturas agora usam `calcular_totais_parcelas`. O usuário distingue fatura confirmada e projetada; previsões não são apresentadas como confirmadas. `faturaAtual` continua compatível, mas representa explicitamente o total projetado.

### ALTO — Dias de fechamento/vencimento não participavam do ciclo — TRATADO SEM REALOCAÇÃO

`Fatura.ciclo` representa o mês esperado de vencimento ou pagamento. A seção 9 descreve a regra atual, com vencimento explícito como primeira referência e cálculo pelos dias de fechamento e vencimento quando necessário. O aviso preserva o ciclo escolhido.

### RESOLVIDO — Reimportação do mesmo arquivo

A migration `0002_importacao_ofx_completa` removeu a unicidade por usuário/hash. O mesmo arquivo pode criar outro lote, e a `chave_conciliacao` reutiliza vínculos confirmados sem duplicar eventos ou movimentos. Os testes atuais de importação cobrem reenvios sucessivos.

### MÉDIO — `computa_resultado` não é regra universal

Dashboard aplica a flag, mas saldo, fatura, limites e algumas consultas seguem natureza/situação próprias. Impacto: usuário pode interpretar “não computa” como exclusão de todo indicador.

### MÉDIO — Transferência e saque sem fluxo patrimonial completo identificado

Há enums/categorias, mas não foi encontrada rotina que crie automaticamente dois lados de transferência ou uma carteira vinculada para saque. Impacto: risco de caixa/resultados manuais inconsistentes.

### BAIXO — Ausência de adaptadores por banco

Parser genérico e fallback suportam estruturas OFX, mas não há regra específica por banco. Impacto: variações de descrição, parcelamento ou sinais podem exigir revisão manual.

## 24. Funcionalidades ainda não identificadas ou fora do escopo

- Ajuste automático de vencimento para fins de semana/feriados.
- Agendador que crie novas ocorrências recorrentes em segundo plano; a recorrência manual materializada já está implementada.
- Rotina automática de transferência patrimonial entre contas.
- Associação conclusiva de estorno à compra original.
- Conciliação automática de um destino novo sem revisão humana.

Recorrência manual, pagamento parcial, transporte de saldo, fechamento versionado, baixa parcial e importação de compras futuras estão implementados e não devem continuar descritos como evoluções futuras.

## 25. Dívida técnica relacionada às regras financeiras

- A composição de apresentação da fatura foi centralizada, mas o cálculo operacional persistido/fechamento continua em `fechamento_faturas.py` e `recalcular_fatura`; são conceitos distintos e devem permanecer documentados.
- Os ciclos seguintes são calculados por soma de meses. Para o aviso de ciclo, a estimativa usa o vencimento explícito ou os dias cadastrados de fechamento e vencimento, preservando o ciclo escolhido.
- Resultado é centralizado no dashboard, mas outras telas possuem somas próprias.
- A camada de persistência está espalhada em services/views, sem repository explícito.
- `SaldoContaPeriodo` é cache materializado que exige reprocessamento após alteração/exclusão de movimentos.
- O comportamento de mesmo arquivo OFX depende de hash para rastreabilidade, chave por item e vínculos de evidência; o hash não é mais uma restrição única.
- A PWA depende de HTTPS/localhost; o Compose não fornece terminação TLS por si só.

## 26. Rastreabilidade resumida

| Regra | Evidência |
|---|---|
| Fatura persistida por cartão/ciclo | `financeiro/models.py::Fatura`, constraint `uniq_fatura_cartao_ciclo` |
| Compra em N parcelas | `financeiro/services/cartoes_faturas.py::criar_compra_cartao` |
| Parcela futura | `financeiro/services/parcelas_futuras.py::contribuicoes_futuras` |
| OFX tolerante | `financeiro/ofx.py::OFXParser.parse`, `_parse_tolerant` |
| Reimportação | `financeiro/services/importacao_ofx.py::_chave_item`, `_conciliar_item`, `_copiar_titulos_multiplos_reimportados` |
| Pré-vínculo estrito | `financeiro/services/importacao_ofx.py::sugerir_vinculo_confiavel`, `_candidatos_vinculo_confiavel` |
| Busca manual ampla | `financeiro/services/importacao_ofx.py::buscar_candidatos_vinculo`, `escopo=TODOS` |
| Conciliação múltipla de títulos | `VinculoTituloImportacao`, `sincronizar_titulos_multiplos`, `_confirmar_vinculos_multiplos_titulo` |
| Classificação histórica | `preparar_contexto_classificacao`, `aplicar_sugestao_classificacao` |
| Conciliação de parcela | `financeiro/services/importacao_ofx.py::_confirmar_vinculo_parcela` |
| Proteção de revisados | `financeiro/services/importacao_ofx.py::aplicar_alteracoes_lote`, `ItemImportacao.revisado_em` |
| Fechamento | `financeiro/services/fechamento_faturas.py::fechar_fatura` |
| Pagamento parcial | `conciliar_pagamento`, `_atualizar_titulo` |
| Transporte | `criar_transporte`, `_confirmar_item_cartao` |
| Totais confirmado/projetado | `financeiro/services/cartoes_faturas.py::calcular_totais_parcelas`, consumido por `consultar_cartoes_faturas` e `financeiro/services/dashboard.py` |
| Aviso de ciclo | `financeiro/services/cartoes_faturas.py::aviso_ciclo_cartao`, `LancamentoForm`, `CompraCartaoForm` e `financeiro/views.py::importacao_revisao` |
| Resultado e base da análise | `financeiro/services/dashboard.py::gerar_contribuicoes_analiticas`, `carregar_contribuicoes_dashboard` |
| Despesas líquidas | `financeiro/services/dashboard.py::_despesas_liquidas` |
| Intervalo inclusivo | `financeiro/services/dashboard.py::_intervalo_dashboard` |
| Detalhamento consultivo | `financeiro/services/detalhamento_dashboard.py::consultar_detalhamento_dashboard` |
| Limite comprometido | `financeiro/services/dashboard.py::_limites_cartoes` |
| Privacidade visual | `templates/financeiro/dashboard.html::applyValuesVisibility` |
| Saldo | `financeiro/services/saldo_contas.py::reprocessar_saldo_conta`, `financeiro/services/dashboard.py::_saldo_contas` |
| Gastos controláveis | `dashboard::consultar_dashboard`, `_pontos_atencao` |
| Previsões de conta na análise | `financeiro/services/dashboard.py::_titulos_previstos_conta`, parâmetro `include_account_forecasts` |
| Cobertura dos gastos | `financeiro/services/cobertura_credito.py::consultar_cobertura_credito` |
| Orçamento da Visão Geral | `financeiro/services/orcamentos.py::resumir_orcamento_dashboard`, `alertas_orcamento_dashboard` |
| Contas que compõem a Visão Geral | `financeiro/services/filtros_financeiros.py::resolver_filtros_financeiros`, `Conta.nao_compoe_dashboard` |
| Motor de regras | `financeiro/services/regras_categoria.py::avaliar_e_aplicar_regra`, `RegraCategoriaCondicao` |
| Categoria revisada do vínculo | `financeiro/services/importacao_ofx.py::_substituir_categoria_evento_revisado`, `_substituir_categoria_parcela_revisada` |
| API e notificações de previsões | `financeiro/api_views.py::consultar_previsoes_view`, `financeiro/services/previsoes.py::consultar_previsoes`, `financeiro/services/notificacoes.py::executar_ciclo_notificacoes` |
| Recorrência manual | `financeiro/services/lancamentos.py::criar_lancamentos_recorrentes`, `replicar_edicao_recorrencia` |
| Agrupamento por fatura | `financeiro/services/lancamentos.py::_agrupar_linhas_cartao_por_fatura` |
| Clonagem de lançamento | `financeiro/views.py::dados_clonagem_lancamento`, `lancamento_clonar` |
| Pessoa em texto livre | `financeiro/forms.py::LancamentoForm`, `EventoFinanceiro.pessoa_nome_livre`, `ParcelaCartao.pessoa_nome_livre` |
| Limpeza de observações | `financeiro/migrations/0014_remover_observacoes_automaticas_importacao.py` |
| PWA | `my_financeiro/pwa.py`, `pwa/service-worker.js`, `templates/pwa/` |

## 27. Glossário

- **Evento:** fato financeiro lógico.
- **Movimento:** representação efetiva do evento em uma conta.
- **Compra:** registro pai de uma operação no cartão.
- **Parcela:** cobrança de uma compra em determinado ciclo.
- **Fatura:** obrigação consolidada do cartão por ciclo.
- **Título:** valor a pagar/receber, previsto ou aberto.
- **Liquidação:** baixa total ou parcial de um título.
- **Conciliação:** vínculo entre OFX e registro existente/criado.
- **Chave de conciliação:** hash determinístico do item OFX e do contexto.
- **Pré-vínculo:** destino novo sugerido para revisão; não equivale a uma conciliação confirmada.
- **Série recorrente:** conjunto de ocorrências independentes materializadas na criação manual.
- **`computa_resultado`:** flag da categoria usada pelo dashboard para incluir/excluir o rateio do resultado.
- **Saldo transportado:** obrigação remanescente levada de uma fatura para outra.
- **PWA:** instalação web com manifesto e service worker; neste projeto não significa acesso aos dados financeiros offline.

## 28. Limitações e estado da entrega

A revisão de 13/12/2026 foi estática. Ela registra o comportamento encontrado no código, as migrações versionadas e os cenários dos testes existentes.

O estado das migrações aplicadas, a execução das suítes, o acesso à API em ambiente publicado, a execução efetiva do agendador, o Docker, o PostgreSQL, o proxy HTTPS e os fluxos em navegador e PWA ficaram fora desta verificação. A seção 22 preserva o resultado da execução histórica.

## 29. Registro da implementação de fatura e ciclo — 08/10/2026

### Regras consolidadas

1. `Fatura confirmada` representa somente parcelas realizadas, descontando cancelamentos, pagamentos de fatura e créditos/estornos.
2. `Fatura projetada` representa parcelas realizadas, previstas e pendentes, com as mesmas exclusões e abatimentos.
3. `Saldo transportado` permanece separado da projeção e participa apenas do `Saldo exigível` operacional.
4. `faturaAtual` permanece disponível por compatibilidade e agora significa `total_projetado`.
5. O dia de fechamento é validado de forma informativa; não altera o ciclo escolhido, o status da importação ou a confirmação.
6. O aviso estima o ciclo de vencimento sem realocar a compra. O cálculo atual considera os dias cadastrados de fechamento e vencimento, conforme a seção 9.
7. Não são aplicados ajustes de fim de semana, feriado ou calendário bancário.

### Interfaces atualizadas

- Dashboard: exibe `Fatura confirmada` e `Fatura projetada`.
- Cartões e faturas: exibe `Fatura confirmada`, `Fatura projetada`, `Saldo transportado` e `Saldo exigível` quando há painel de fatura.
- Compra manual: mostra aviso de ciclo sem bloquear a gravação.
- Revisão OFX: mostra aviso por item, inclusive após atualização AJAX, sem marcar o item como divergente por causa do ciclo.

### Compatibilidade preservada

- Este ajuste específico de fatura/ciclo não exigiu migration ou alteração de schema. Evoluções posteriores do projeto incluíram as migrations descritas na seção 19.
- Nenhum endpoint público foi alterado.
- `Fatura.total`, `Fatura.total_exigido`, `Titulo.saldo_aberto`, saldo, resultado financeiro e pagamento de fatura mantêm o comportamento operacional existente.
- Compras históricas não foram migradas nem realocadas.

## 30. Matriz formal do `computa_resultado` — 08/10/2026

A matriz registrada em 08/10 foi reconciliada abaixo com a aplicação atual de `computa_resultado` no dashboard.

| Operação | Resultado analítico | Saldo atual | Fluxo realizado | Saldo projetado | Fatura/limite |
|---|---:|---:|---:|---:|---:|
| Movimento realizado computável | Entra | Integral | Integral | Já refletido no saldo | Conforme regra da operação |
| Movimento realizado não computável | Não entra | Integral | Integral | Já refletido no saldo | Conforme regra da operação |
| Título futuro computável | Não realizado | Não | Não | Integral | Conforme regra da operação |
| Título futuro não computável | Não realizado | Não | Não | Não entra | Conforme regra da operação |
| Título futuro com rateio misto | Não realizado | Não | Não | Apenas proporção computável | Conforme regra da operação |
| Título futuro sem categoria/rateio | Não realizado | Não | Não | Integral | Conforme regra da operação |
| Compra/parcela de cartão | Entra conforme categoria/rateio computável | Não afeta conta imediatamente | Não afeta caixa imediatamente | Conforme fatura/título | Integral, independentemente da categoria |
| Estorno de cartão | Reduz despesa quando ligado a categoria de despesa computável | Conforme eventual movimento | Conforme eventual movimento | Conforme fatura/título | Reduz fatura, independentemente da categoria |

### Decisões registradas naquele ajuste e situação atual

- Transferências e saques serão tratados por categoria, sem rotina específica nesta etapa.
- Não será implementada associação automática de estorno à compra original.
- O ajuste de 08/10 não alterou a reimportação OFX; o comportamento atual, incluindo novo lote de auditoria sem duplicidade financeira, está consolidado na seção 6.
- A recorrência, adiada no ajuste de 08/10, foi implementada para lançamentos manuais pela migração `0015_lancamentos_recorrentes`. O quadro de orçamento foi acrescentado posteriormente à Visão Geral e está descrito na seção 13.
- A ausência de alteração de modelo, migration, schema ou endpoint referia-se somente à matriz formal de 08/10; não descreve as evoluções posteriores.

## 31. Importação por planilha de cartão e conciliação posterior via OFX

### Finalidade

Compras realizadas durante o ciclo do cartão podem ser registradas antes do fechamento da fatura, mesmo quando a operadora ainda não disponibilizou o OFX. A planilha cria a previsão; o OFX posterior confirma a parcela efetivamente lançada.

### Origem e rastreabilidade

- A planilha usa o pipeline existente de `Importacao` e `ItemImportacao`.
- O adaptador do lote é `cartao_planilha`; não há tabela específica para planilhas.
- O lote possui um cartão e um ciclo inicial selecionados na tela.
- A planilha aceita XLSX e CSV, com uma linha por compra.
- A linha original permanece em `registro_original`, com chave determinística para detecção de duplicidade.
- O status `PLANEJADO` identifica uma compra futura incorporada ao sistema, sem significar que houve conciliação OFX.

### Modelo de planilha

| Coluna | Obrigatória | Regra |
|---|---:|---|
| `descricao` | Sim | Descrição ou estabelecimento, limitada ao tamanho do lançamento |
| `data_compra` | Sim | `DD/MM/AAAA`, `AAAA-MM-DD` ou data nativa XLSX |
| `valor_total` | Sim | Valor unitário de cada parcela, aceitando formato brasileiro. Deve ser diferente de zero. |
| `quantidade_parcelas` | Sim | Quantidade inteira positiva de parcelas. |
| `categoria` | Não | Categoria ativa existente do usuário |
| `pessoa` | Não | Pessoa ativa existente do usuário |
| `ambito` | Não | Âmbito existente; vazio usa `NAO_DEFINIDO` |
| `observacao` | Não | Texto complementar |

Cartão e ciclo inicial são informados no lote. Uma linha com valor positivo é classificada inicialmente como despesa. Uma linha negativa é classificada inicialmente como estorno. A descrição reconhecida como `PAGAMENTO DEBITO EM CONTA` segue o fluxo de pagamento de fatura, sem criar parcela. O modelo da planilha não tem uma coluna para indicar transferência.

### Criação das previsões

Quando uma compra ou estorno novo da planilha é criado na confirmação do lote, o serviço executa estes passos.

1. É criado um evento `PREVISTO` com a natureza revisada.
2. É criada uma `CompraCartao` com o valor total e a chave determinística.
3. Todas as `ParcelaCartao` são criadas como `PREVISTO`, inclusive a primeira.
4. O primeiro ciclo é o informado no lote; os seguintes usam `proximo_ciclo`.
5. Cada parcela recebe o valor unitário informado. O total da compra é o valor unitário multiplicado pela quantidade e recebe a indicação de estimativa quando há mais de uma parcela.

Por exemplo, `valor_total=429,00` e `quantidade_parcelas=3` geram três parcelas de R$ 429,00 e uma compra de R$ 1.287,00. O lançamento manual continua dividindo o total informado, incluindo a distribuição dos centavos quando necessário.

Duplicidades por cartão, descrição normalizada, data, valor unitário informado e quantidade de parcelas recebem a ação inicial **Ignorar** na revisão. O usuário pode escolher criar explicitamente.

### Pré-vínculo e conciliação OFX atuais

O pré-vínculo automático usa a regra estrita compartilhada pelo fluxo de importação:

- mesma data e mesmo valor;
- destino disponível e pertencente ao usuário/contexto correto;
- para cartão, parcela do cartão e ciclo selecionados;
- quando o OFX informa `N/M`, mesma parcela e mesmo total;
- somente um candidato exato permite preencher o destino sugerido.

Mesmo com um único candidato, a correspondência não é confirmada automaticamente. O item fica `PENDENTE`, com ação `VINCULAR`, e o usuário pode manter, trocar ou remover a sugestão antes de confirmar o lote. Havendo mais de um candidato exato, nenhum destino é pré-selecionado; sem candidato, a ação inicial é criar um novo lançamento.

A busca manual é deliberadamente mais ampla. Para cartão, o escopo `Sugestões` exige a mesma data e tolera diferença de até um centavo no valor antes de ordenar por pontuação; `Buscar em todos` remove esse corte e recupera as parcelas estruturalmente elegíveis do ciclo para permitir escolha humana. Pontuação, descrição, categoria, pessoa e `N/M` ajudam a ordenar e explicar a lista, mas não substituem a regra estrita do pré-vínculo automático.

Antes da confirmação do OFX, a parcela planejada continua `PREVISTO`. Depois da confirmação do vínculo OFX, passa a `REALIZADO`, recebe o valor efetivo e tem a fatura recalculada. O item do lote mantém os vínculos com o evento e a parcela para rastreabilidade. A disponibilidade do destino é revalidada no backend.

Ao vincular uma linha de planilha diretamente a uma parcela prevista já existente, a confirmação pode aplicar a categoria revisada e mantém a parcela prevista. A realização da parcela no fluxo de conciliação ocorre no OFX de cartão.

Reimportações de evidências já confirmadas reutilizam os vínculos pela chave de conciliação e não criam novos efeitos financeiros. O ciclo informado pelo usuário não é alterado automaticamente: aviso de fechamento não desloca compras históricas ou planejadas.

### Interfaces e compatibilidade

- A tela de importação possui fluxo separado para OFX e planilha de compras futuras.
- Há modelo CSV para download; XLSX e CSV são aceitos no upload.
- A revisão de importação permanece compartilhada entre as duas origens.
- A importação por planilha reutiliza `Importacao`, `ItemImportacao`, `adaptador`, `registro_original` e o status textual `PLANEJADO`. A API de previsões é uma integração distinta, descrita na seção 33.
- `Fatura`, `CompraCartao`, `ParcelaCartao`, fechamento e limite de cartão preservam suas regras atuais.

### Testes registrados

Os testes existentes cobrem leitura XLSX/CSV, multiplicação do valor unitário, valores negativos, pagamento identificado pela descrição, validação de categoria, parcelamento entre anos, duplicidade, pré-vínculo estrito, ambiguidade, busca ampla, troca manual do destino e aplicação da categoria na confirmação. Em 16/10/2026, as suítes de serviço de importação e planilha somaram 71 testes aprovados naquela execução.

## 32. PWA e contingência offline — 14/10/2026

### Instalação e identidade

O projeto expõe `manifest.webmanifest`, ícones de 180, 192 e 512 pixels e um service worker no escopo raiz. O manifesto usa modo `standalone` e oferece atalhos para novo lançamento, lançamentos e cartões/faturas. O frontend exibe a ação de instalação apenas quando o navegador fornece `beforeinstallprompt`.

Service workers e instalação dependem de contexto seguro. Em desenvolvimento, `localhost` é aceito; em acesso por IP ou domínio, deve ser usada uma origem HTTPS válida. O `docker-compose.yml` publica a aplicação, mas não termina TLS por si só.

### Política de cache

O cache é intencionalmente restrito ao shell público seguro:

- página `/offline/`;
- manifesto;
- ícones da aplicação.

Navegações usam estratégia de rede com fallback para a página offline. Telas autenticadas, respostas financeiras, formulários e dados do usuário não são armazenados para consulta ou edição offline. Também não existe fila de sincronização, escrita offline, push ou replicação posterior de lançamentos.

### Atualização e limites da evidência

Ao ativar uma nova versão, o service worker remove caches antigos com o prefixo da aplicação e assume os clientes abertos. Os seis testes automatizados da PWA validam rotas, manifesto, ícones, registro básico e a presença da lógica de fallback no JavaScript servido, mas não simulam uma queda real de conexão nem comprovam instalação, atualização do service worker ou compatibilidade específica de navegador/dispositivo.

Essa implementação não altera modelos financeiros, banco de dados ou regras de cálculo.

## 33. API de previsões e Central de notificações

### Consulta de previsões

A aplicação expõe `POST /api/v1/previsoes/consulta/`. Envie `Content-Type: application/json` e `Authorization: Bearer <token>`. A área **Integrações** exibe o segredo na criação e permite revogar os tokens do usuário. A API consulta as previsões do proprietário do token.

```json
{
  "dataConsulta": "2026-12-13",
  "diasConsulta": 7
}
```

`dataConsulta` usa o formato `AAAA-MM-DD`. `diasConsulta` é um inteiro de 0 a 365. A data final é a data inicial somada à quantidade de dias. Os dois limites são inclusivos, portanto `0` consulta somente o dia informado.

A consulta inclui títulos ativos, abertos e com saldo positivo. Para previsões de conta, inclui eventos previstos de despesa, receita ou estorno. Para cartão, inclui títulos de faturas fechadas ou parciais. O saldo ainda programado usa a conta e a data programadas, limitado pelo saldo aberto do título. O saldo residual usa a conta do título e seu vencimento.

A resposta tem `ok`, `periodo`, `totais` e `contas`. Cada grupo contém os itens e seus totais de receitas, despesas e saldo previsto. Itens sem conta entram no grupo **Sem conta definida**. Os valores monetários são strings decimais com duas casas. A API retorna `400` para conteúdo ou parâmetros inválidos, `401` para token ausente, inválido ou revogado e `405` para método diferente de POST. Os erros contêm `ok: false` e um objeto `erro` com `codigo` e `mensagem`.

### Central de notificações

O agendador consulta as previsões do dia para cada usuário ativo e registra uma notificação por usuário, tipo e data de referência quando há conteúdo. Uma reexecução com o mesmo conteúdo preserva a notificação. Conteúdo alterado atualiza o aviso e o marca como não lido. Se as previsões desaparecerem, o aviso existente pode ser arquivado automaticamente. A Central oferece leitura, marcação de todos como lidos, arquivamento e restauração.

O serviço `notificacoes` do Compose executa o comando `executar_central_notificacoes`. A configuração versionada verifica a cada 60 segundos a partir do horário de referência de 06:00 no fuso do Django, com até três tentativas automáticas e intervalo de 15 minutos entre tentativas em caso de erro. A verificação antes do horário aguarda a janela do dia. O controle por tipo e data evita duplicar uma execução concluída, e o bloqueio temporário protege contra execuções simultâneas. O parâmetro `--once` verifica o agendamento uma vez. `--once --forcar` permite reprocessar a data corrente, sujeito ao bloqueio de uma execução em andamento.

### Avisos complementares

As rotinas complementares usam o mesmo agendador com controle independente por tipo e data. É necessário habilitar `CENTRAL_NOTIFICACOES_NOVOS_ALERTAS` após aplicar a migração `0023`. Os alertas operacionais usam a data corrente. O resumo usa a segunda-feira da semana vigente como referência e pode ser entregue mais tarde na mesma semana se o serviço esteve indisponível.

| Aviso | Critério |
|---|---|
| Risco de saldo negativo | Primeiro fechamento de dia negativo por conta ativa, de hoje até seis dias à frente, com saldo realizado e previsões vigentes. O limite bancário é exibido separadamente. |
| Contas e faturas a vencer | Saldo em aberto de amanhã até três dias à frente. Usa a data programada para a parte programada e o vencimento para o residual. |
| Orçamento comprometido | Faixas de 90% e 100%, calculadas por competência, categoria e âmbito no mês corrente. |
| Recebimentos em atraso | Saldo de recebimentos ativos e abertos com data prevista anterior à data corrente. |
| Fatura com fechamento bloqueado | Da antevéspera ao dia do fechamento previsto, para faturas abertas ou em correção com parcelas previstas ou pendentes. |
| Resumo semanal | Compara duas semanas completas por competência e âmbito, usando lançamentos e parcelas realizados elegíveis. Mostra gastos líquidos, controláveis, a classificar e até três categorias com aumento. |

O estado dos avisos operacionais evita publicar novamente a mesma condição em dias consecutivos. Uma condição encerrada pode gerar novo aviso quando retornar. Uma mudança relevante pode reabrir o cartão da data corrente, e reprocessamentos sem mudança preservam sua leitura e seu arquivamento. O resumo semanal usa um único cartão por usuário e semana de referência.
