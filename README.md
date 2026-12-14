# myAppFinanceiro

Aplicação web de gestão financeira pessoal e profissional, construída com Django, templates renderizados no servidor e PostgreSQL. O sistema reúne contas, cartões, faturas, lançamentos, previsões, importações e uma Visão Geral consolidada por usuário.

O [Dossiê de Regras Financeiras](DOSSIER_REGRAS_FINANCEIRAS.md) reúne as regras do sistema e aponta para o código e os testes que as sustentam.

## Funcionalidades atuais

### Visão Geral

- Intervalo inclusivo por data inicial e final, com mês corrente como padrão e compatibilidade com o parâmetro mensal legado.
- Receitas, despesas líquidas de estornos elegíveis, resultado, fluxo de caixa, saldo atual e saldo projetado.
- Base da análise por competência financeira, com as parcelas mensais, ou por data da compra, com o valor integral no cartão. A inclusão de previsões de conta na análise é opcional.
- Faturas confirmadas e projetadas, compromissos, limite comprometido dos cartões e posição por conta.
- Comparativo de receitas e despesas, matriz de 12 meses por categoria e subcategoria, categorias fora do resultado, cobertura dos gastos pela renda e pelo saldo inicial e simulador de economia.
- Detalhamento consultivo dos indicadores em modal, com ligação para a listagem de lançamentos filtrada.
- Controle para ocultar valores da página inteira. A preferência fica somente no `localStorage` do navegador e também cobre modal e simulador.

### Lançamentos, cartões e faturas

- Lançamentos de conta e cartão, realizados ou previstos, com categoria, pessoa, âmbito e observação.
- Compras parceladas e recorrências manuais em meses inteiros.
- Na recorrência, a primeira ocorrência mantém a situação escolhida e as futuras são materializadas como previstas. A propagação de edição preserva a agenda original.
- Exclusão opcional de ocorrências futuras apenas quando ainda são previstas e editáveis; realizados, importados, liquidados e faturas bloqueadas são preservados.
- Filtros combináveis, categorias hierárquicas, período inicial do mês corrente e agrupamento visual de cartão por fatura.
- Clonagem de lançamentos e pessoa em texto livre, sem criar cadastro silenciosamente.
- Fechamento, reabertura, pagamento parcial e transporte de saldo de fatura.
- Listagens de contas com saldos e de cartões com indicadores de limite. A opção de retirar uma conta da composição da Visão Geral fica no cadastro da conta.

### Orçamentos, regras e integrações

- Orçamentos mensais por categoria e âmbito, com clonagem entre períodos e importação de despesas de outro mês como base para o planejamento. A Visão Geral apresenta o comprometimento do orçamento do mês e os alertas.
- Cadastro de regras de categorização com condições e prioridades para sugerir classificações.
- Área de Integrações para criar e revogar tokens de acesso. A consulta de previsões usa `POST /api/v1/previsoes/consulta/` com autenticação Bearer. O contrato está no [Dossiê](DOSSIER_REGRAS_FINANCEIRAS.md#33-api-de-previsões-e-central-de-notificações).
- Central de notificações com resumo diário das previsões, leitura, arquivamento e restauração. Os avisos complementares de caixa, vencimentos, orçamento, recebimentos, faturas e gastos semanais são ativados por configuração.

### Importação e conciliação

- OFX de conta corrente e cartão em duas fases: revisão e confirmação transacional.
- Planilhas XLSX/CSV para planejar lançamentos de cartão. No modelo da planilha, `valor_total` é o valor de cada parcela. Por exemplo, `429,00` com `quantidade_parcelas=3` gera três parcelas de R$ 429,00. No lançamento manual, o formulário divide o total da compra.
- Reimportação idempotente por chave/FITID, sem duplicar eventos, movimentos, parcelas ou liquidações.
- Pré-vínculo automático somente quando existe um único destino elegível com data e valor exatos. A sugestão continua editável e é revalidada na confirmação.
- Busca manual ampla por “Buscar em todos”, sem remover as restrições de usuário, cartão, ciclo, fatura aberta e destino ainda disponível.
- Em OFX de conta, um crédito ou débito pode conciliar manualmente vários títulos previstos quando a soma dos saldos selecionados é exatamente igual ao valor do extrato. A confirmação usa um único movimento de conta para o item e gera uma liquidação para cada título. O evento previsto de origem permanece como referência.
- Sugestão de categoria e âmbito pelo histórico recente, com precedência para regras e valores informados explicitamente.
- A categoria do destino vinculado é uma sugestão. Na revisão, ela pode ser mantida, substituída ou definida como **A classificar**. A categoria revisada é aplicada ao confirmar o lote.
- Alterações em massa preservam itens já revisados; a edição individual permanece disponível.
- Observações do usuário são preservadas. Os importadores não acrescentam textos técnicos automáticos à observação financeira.

### PWA

- Manifesto instalável, ícones, modo `standalone` e atalhos para Novo lançamento, Lançamentos e Cartões e faturas.
- Botão de instalação no layout autenticado e na tela de login, quando suportado pelo navegador.
- Service worker com escopo raiz e página de contingência sem conexão.
- Somente o shell público da PWA é armazenado: página offline, manifesto e ícones. Páginas autenticadas e dados financeiros não são disponibilizados para edição ou consulta offline.

## Regras importantes

- Pagamento de fatura afeta o caixa e o saldo da conta, mas não volta a entrar como despesa no resultado.
- `Fatura.ciclo` representa o mês esperado de vencimento/pagamento. O ciclo informado pelo usuário é preservado; divergências de data geram aviso, não realocação automática.
- Para o aviso de ciclo, um vencimento explícito define o mês esperado. Na ausência dele, o sistema identifica o fechamento aplicável à compra e sugere o mês desse fechamento quando o dia de vencimento é posterior ao fechamento. Nos demais casos, sugere o mês seguinte ao fechamento aplicável.
- OFX e planilha permanecem fora da recorrência manual.
- Valores previstos não movimentam o saldo atual. Parcelas previstas participam da fatura projetada, não da confirmada.

## Requisitos

- Python compatível com as dependências de `requirements.txt`.
- PostgreSQL para o ambiente principal.
- Variáveis de ambiente configuradas a partir de `.env.example`.
- Para instalação da PWA e funcionamento do service worker: HTTPS ou `localhost`.

## Configuração local

Copie o arquivo de exemplo e preencha as credenciais somente no `.env` local:

```powershell
Copy-Item .env.example .env
```

As principais variáveis são:

- `DJANGO_SECRET_KEY`
- `DJANGO_DEBUG`
- `DJANGO_ALLOWED_HOSTS`
- `DJANGO_CSRF_TRUSTED_ORIGINS`
- `DJANGO_SECURE_PROXY_SSL_HEADER`
- `DJANGO_USE_SQLITE`
- `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` e `POSTGRES_TEST_TEMPLATE`

O `.env.example` contém hosts e endereços próprios desta instalação. Ajuste-os ao ambiente de destino; `ALLOWED_HOSTS`, origem CSRF e protocolo precisam corresponder ao endereço realmente usado.

```text
POSTGRES_HOST=100.127.41.45
POSTGRES_PORT=5432
POSTGRES_DB=myappfinanceiro
POSTGRES_USER=postgres
POSTGRES_PASSWORD=preencher-no-arquivo-local
```

Não versione senhas ou outras credenciais reais.

Para preparar o ambiente virtual e instalar as dependências:

```powershell
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Para aplicar migrations e iniciar o servidor:

```powershell
& .\.venv\Scripts\python.exe manage.py migrate
& .\.venv\Scripts\python.exe manage.py runserver
```

O modo SQLite existe para verificações locais que não devem tocar no PostgreSQL configurado:

```powershell
$env:DJANGO_USE_SQLITE='True'
& .\.venv\Scripts\python.exe manage.py migrate
& .\.venv\Scripts\python.exe manage.py runserver
```

## Fluxo de importação

1. Acesse **Importação**.
2. Escolha OFX de conta, OFX de cartão ou planilha de compras futuras.
3. Para cartão, informe o cartão e o ciclo `AAAA-MM`.
4. Revise classificação, ação e eventual destino sugerido.
5. Use a busca manual quando a sugestão estrita não for suficiente. Em OFX de conta, podem ser marcados vários títulos previstos; a soma precisa fechar exatamente com o valor do item.
6. Confirme o lote. A gravação é transacional; uma falha reverte a confirmação e mantém o lote disponível para revisão.

Um pré-vínculo novo permanece em revisão até a confirmação. A reimportação pode reutilizar registros já confirmados e o pagamento de fatura tem um fluxo próprio de reconhecimento de evidência existente.

## Execução com Docker

O Compose contém o serviço web e o agendador da central de notificações. O PostgreSQL é externo e continua configurado pelas variáveis `POSTGRES_*` do `.env`.

```bash
docker compose build
docker compose up -d
docker compose ps
docker compose logs -f web
docker compose logs -f notificacoes
```

O serviço `web` executa `migrate --noinput` e `collectstatic --noinput` antes de iniciar o Gunicorn. O Compose publica a aplicação na porta `8099` do host. O serviço `notificacoes` executa separadamente e processa as previsões da data corrente a partir das `06:00`, no fuso `America/Cuiaba` configurado pelo Django. Se o serviço voltar mais tarde no mesmo dia, ele pode iniciar a execução daquele dia.

Para habilitar os seis avisos complementares, aguarde a aplicação da migração `0023_estado_alertas_notificacoes` pelo serviço web. Defina `CENTRAL_NOTIFICACOES_NOVOS_ALERTAS=True` no `.env` e recrie o serviço `notificacoes` para ler a configuração. O padrão é `False`. Voltar para `False` interrompe os novos disparos e preserva o histórico na Central.

Os valores declarados em `environment` no [Compose](docker-compose.yml) prevalecem sobre o `.env` em cada serviço. Em `web`, isso inclui `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS` e `DJANGO_SECURE_PROXY_SSL_HEADER`. Em `notificacoes`, inclui `DJANGO_DEBUG` e as configurações `CENTRAL_NOTIFICACOES_*` de horário, intervalos e tentativas. Para mudar a origem de acesso no Docker, ajuste também a configuração correspondente no serviço `web`.

Com o Compose em execução, para conferir o agendamento uma vez ou reprocessar deliberadamente a data atual, use o serviço de notificações.

```bash
docker compose exec notificacoes python manage.py executar_central_notificacoes --once
docker compose exec notificacoes python manage.py executar_central_notificacoes --once --forcar
```

Os endereços configurados nesta instalação são:

```text
http://100.127.41.45:8099
http://192.168.100.212:8099
```

Esses endereços não foram validados em runtime nesta revisão documental. As origens HTTP podem servir a aplicação, mas normalmente não constituem contexto seguro para instalar a PWA. Para instalação e service worker, use `localhost` ou a origem HTTPS configurada no proxy/Tailscale, por exemplo:

```text
https://srv-bd.tail638df2.ts.net
```

Para reconstruir as imagens e atualizar os serviços do projeto:

```bash
docker compose build --no-cache
docker compose up -d
```

Para encerrar os serviços do projeto:

```bash
docker compose down
```

O banco PostgreSQL externo não é removido por esses comandos. Os diretórios `media/` e `staticfiles/` permanecem no host.

## Verificação automatizada

Use o Python do ambiente virtual e execute as suítes sequencialmente, pois elas compartilham o banco de testes preservado. O exemplo abaixo ativa SQLite e aplica as migrations locais para não acessar o PostgreSQL configurado; remova essa variável somente quando quiser validar deliberadamente o banco de testes PostgreSQL do ambiente.

```powershell
$env:DJANGO_USE_SQLITE='True'
& .\.venv\Scripts\python.exe manage.py migrate
& .\.venv\Scripts\python.exe manage.py check
& .\.venv\Scripts\python.exe manage.py test financeiro.tests.test_dashboard --keepdb
& .\.venv\Scripts\python.exe manage.py test financeiro.tests.test_importacao_service financeiro.tests.test_importacao_planilha --keepdb
& .\.venv\Scripts\python.exe manage.py test financeiro.tests.test_lancamentos --keepdb
& .\.venv\Scripts\python.exe manage.py test financeiro.tests.test_pwa --keepdb
& .\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
& .\.venv\Scripts\python.exe manage.py showmigrations financeiro
```

Para executar todas as suítes do app de uma vez, use `manage.py test financeiro.tests --keepdb` no mesmo ambiente. Para verificações focadas em orçamentos, integração e notificações, use os módulos `test_orcamentos_realizado`, `test_api_previsoes` e `test_notificacoes` do pacote `financeiro.tests`.

O repositório contém migrações do app `financeiro` até `0023_estado_alertas_notificacoes`. A renomeação do índice de `SaldoContaPeriodo` está na migração `0019`. Use `showmigrations financeiro` para consultar o estado do banco selecionado. O [registro de verificação de 19/10/2026](DOSSIER_REGRAS_FINANCEIRAS.md#registro-de-verificação-de-19102026) preserva o resultado histórico de 258 testes e a correção da expectativa textual em Lançamentos.

## Documentação

- [Dossiê de Regras Financeiras](DOSSIER_REGRAS_FINANCEIRAS.md) — regras atuais, evidências e limites de validação.
- [Diagnóstico e projeto inicial](docs/historico/diagnostico-e-projeto-financeiro.md) — estudo dos extratos originais e registro da proposta e da prévia do MVP.
- [Primeira entrega do MVP](PR.md) — registro histórico da entrega inicial.
