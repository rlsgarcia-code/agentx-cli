# PROPOSAL: RL Ops Cockpit

Status: proposta de produto e interface, não implementada.

Regra de uso:

- este documento não altera o comportamento atual do sistema
- o sistema não deve seguir esta proposta automaticamente
- esta proposta só deve orientar implementação futura se o usuário pedir explicitamente

## Objetivo

Definir uma aplicação web para operação, inspeção e preparação do módulo de RL do `agentx-cli`, usando a infraestrutura que já existe hoje no core:

- `planning_turns`
- `execution_events`
- `feedback_events`
- `replay_buffer`
- bundles curados
- corpora versionados
- targets formatados

A ideia não é uma tela “de treino”, mas um cockpit de RL Ops com foco em:

- controle do pipeline
- rastreabilidade
- qualidade de dados
- produtividade operacional
- preparação de políticas baratas futuras

## Situação Atual

Hoje o sistema já tem backend suficiente para sustentar a primeira versão do cockpit:

- planning interno por turno
- sugestão de próximo passo
- feedback explícito e implícito
- replay buffer persistido
- exportação JSONL
- curadoria de bundles
- build de corpus `train/validation`
- formatação de targets para:
  - `next_step`
  - `accept_reject`
  - `action_ranking`

O que ainda não existe é a aplicação web de RL Ops para operar isso com produtividade.

## Princípios De Produto

- interface minimalista, clara e densa
- tons leves, contraste controlado, pouco ruído visual
- foco em tabelas, timelines, diffs e drill-down
- quase nada de decoração
- cor usada só para estado
- rastreabilidade acima de marketing
- o operador precisa chegar do sintoma ao dado-fonte em poucos cliques

## Direção Visual

Tese visual:

- laboratório técnico claro
- aparência de bancada operacional
- silenciosa, precisa e focada

Paleta sugerida:

- fundo: off-white frio
- superfícies: branco e cinza muito leve
- texto: grafite
- acento principal: azul ardósia
- estados:
  - verde suave: saudável
  - âmbar seco: atenção
  - vermelho queimado: falha
  - azul: em execução
  - lilás acinzentado: snapshot/versionamento

Tipografia sugerida:

- UI: `IBM Plex Sans` ou `Geist Sans`
- dados/ids/tabelas: `IBM Plex Mono`

Regras:

- bordas finas
- sombras mínimas
- cards apenas quando representam uma entidade
- preferência por layout e divisão, não por mosaico de cards

## Sitemap

Menu lateral proposto:

- `Dashboard`
- `Ingestão`
- `Replay Buffer`
- `Planning Runs`
- `Datasets`
- `Avaliação`
- `Admin`

Barra superior fixa:

- ambiente
- buffer atual
- bundle mais recente
- corpus mais recente
- target set mais recente
- run ativo
- status dos workers
- alertas
- ação primária: `Novo Run`

Painel direito colapsável:

- detalhes da entidade selecionada
- linhagem
- ações rápidas
- links relacionados

## Telas

### 1. Dashboard

Objetivo:

- mostrar o estado do pipeline inteiro em menos de 10 segundos

Blocos:

- KPIs:
  - eventos ingeridos hoje
  - transições válidas
  - itens no replay buffer
  - último bundle curado
  - último corpus construído
  - último target formatado
  - taxa de rejeição
  - reward médio recente
- gráficos:
  - ingestão por hora
  - crescimento do replay buffer
  - distribuição por bucket
  - distribuição por feedback
  - reward médio por janela
  - skew temporal
- eventos recentes:
  - export
  - curate
  - build
  - format
  - falha de job
  - alerta de drift

Wireframe textual:

```text
+---------------------------------------------------------------+
| Env | Buffer | Bundle | Corpus | Targets | Run | Workers      |
+---------------------------------------------------------------+
| KPIs row                                                      |
+-----------------------------+---------------------------------+
| Ingest / Buffer charts      | Reward / Feedback charts        |
+-----------------------------+---------------------------------+
| Recent events                                                ->|
+---------------------------------------------------------------+
```

### 2. Ingestão

Objetivo:

- controlar o dado bruto antes de virar transição de RL

Subáreas:

- `Fontes`
- `Lotes`
- `Quarentena`
- `Transformação`

Entidades principais:

- raw event
- lote
- parser
- transição gerada
- descarte/quarentena

Wireframe textual:

```text
+-------------------+-------------------------------------------+
| Sources           | Table: batches / events                  |
| - app             | filters: source, schema, time, status    |
| - batch           |                                           |
| - streaming       | selected row -> right inspector           |
+-------------------+-------------------------------------------+
```

### 3. Replay Buffer

Objetivo:

- tratar o buffer como dataset versionado e auditável

Abas:

- `Overview`
- `Transitions`
- `Episodes`
- `Quality`
- `Retention`
- `Snapshots`

Entidade central:

- `transition_id`

Campos visíveis:

- `conversation_id`
- `chat_turn_id`
- `chat_message_index`
- `intent_inference_at_t`
- `action`
- `reward`
- `done`
- `priority`
- `priority_bucket`
- `feedback_kind`
- `source_kind`

Drill-down obrigatório:

`Transition -> Planning turn -> Execution -> Feedback -> Bundle -> Corpus -> Target dataset`

Wireframe textual:

```text
+---------------------------------------------------------------+
| Buffer: version / size / policy / overwrite / time window     |
+---------------------------------------------------------------+
| Tabs: Overview | Transitions | Episodes | Quality | ...       |
+---------------------------------------------------------------+
| table or chart area                                   | info  |
|                                                        | pane  |
+---------------------------------------------------------------+
```

### 4. Planning Runs

Objetivo:

- observar o comportamento online do planner antes da policy barata

Blocos:

- sugestão por turno
- taxa de follow-through
- aceitação vs rejeição
- distribuição de ações sugeridas
- drift entre intenção e ação executada
- comparação entre heurística e policy futura

Tabela principal:

- run/session id
- namespace dominante
- action bucket
- accept rate
- reject rate
- avg suggested value
- drift rate

### 5. Datasets

Objetivo:

- controlar os artefatos offline

Subáreas:

- `Replay Exports`
- `Curated Bundles`
- `Training Corpora`
- `Formatted Targets`

Cada entidade deve mostrar:

- id/versão
- origem
- estratégia
- contagem de itens
- bucket counts
- reward stats
- arquivos gerados
- timestamp

Wireframe textual:

```text
+--------------------+------------------------------------------+
| dataset classes    | table: versions / manifests / metrics    |
| - exports          |                                          |
| - bundles          | selected item -> lineage + files         |
| - corpora          |                                          |
| - targets          |                                          |
+--------------------+------------------------------------------+
```

### 6. Avaliação

Objetivo:

- comparar datasets e, futuramente, políticas

Fase inicial:

- comparar corpora
- comparar target sets
- comparar bucket distributions
- comparar feedback distributions

Fase futura:

- comparar teacher vs student
- comparar políticas baratas entre si
- comparar reward e estabilidade

### 7. Admin

Objetivo:

- controlar schemas, retenção, storage e execução

Módulos:

- schemas
- parsers
- regras de validação
- retenção do replay buffer
- parâmetros de curate/build/format
- storage
- workers
- permissões

## Componentes Compartilhados

Componentes recomendados:

- `GlobalContextBar`
- `EntityTable`
- `InspectorPane`
- `LineageGraph`
- `TimelineViewer`
- `DiffViewer`
- `MetricStrip`
- `DatasetManifestViewer`
- `SamplingPreview`
- `AlertsRail`

## Linhagem

A aplicação deve ter um grafo explícito de linhagem:

`Raw Event -> Planning Turn -> Execution -> Feedback -> Replay Item -> Bundle -> Corpus -> Target Dataset`

Esse grafo precisa ser navegável e aparecer no inspector lateral.

## Modelo De Informação

### Raw Event

- `raw_id`
- `source`
- `timestamp`
- `schema_version`
- `payload`
- `validation_status`

### Planning Turn

- `event_id`
- `conversation_id`
- `chat_turn_id`
- `chat_message_index`
- `intent_inference_at_t`
- `candidate_actions`
- `chosen_action`
- `chosen_action_value`

### Execution Event

- `event_id`
- `planning_event_id`
- `executed_action`
- `execution_result`
- `reward`
- `done`

### Feedback Event

- `event_id`
- `execution_event_id`
- `feedback_kind`
- `reward`

### Replay Item

- `replay_id`
- `priority`
- `priority_bucket`
- `state_t`
- `action_t`
- `reward_t`
- `next_state_t`

### Dataset Bundle

- `version`
- `manifest_path`
- `dataset_path`
- `bucket_counts`
- `reward_stats`

### Training Corpus

- `version`
- `train_path`
- `validation_path`
- `source_bundle_count`

### Target Dataset

- `version`
- `task`
- `train_path`
- `validation_path`

## Fluxos Principais

### Fluxo 1: Evento até target dataset

1. dado entra em ingestão
2. vira planning/execution/feedback
3. replay buffer materializa a transição
4. operador inspeciona qualidade
5. gera bundle curado
6. gera corpus
7. gera targets `next_step`, `accept_reject`, `action_ranking`

### Fluxo 2: Debug de degradação

1. rejeição sobe ou drift aumenta
2. operador abre dashboard
3. segue para replay buffer
4. inspeciona transições e buckets
5. segue para corpus/target usado
6. identifica skew ou erro de construção
7. reconstrói o pipeline com nova estratégia

### Fluxo 3: Auditoria

1. target dataset parece bom
2. usuário segue a linhagem
3. confirma:
  - buffer
  - corpus
  - target
  - feedback
  - origem conversacional

## MVP

Eu começaria com 4 telas:

- `Dashboard`
- `Replay Buffer`
- `Datasets`
- `Planning Runs`

Isso já cobre o estado real do backend atual.

## Fases De Implementação

### Fase 1

- shell da aplicação
- navegação global
- dashboard básica
- replay buffer explorer
- datasets explorer

### Fase 2

- lineage graph
- quarantine/ingestão
- planning runs
- compare drawer

### Fase 3

- avaliação comparativa
- alertas avançados
- admin completo
- time travel

## Stack Recomendada

Frontend:

- Next.js
- React
- TypeScript
- Tailwind
- TanStack Table
- Recharts ou Visx

Backend:

- API por domínio
- jobs assíncronos para curate/build/format
- storage local na fase inicial
- object storage se escalar

## Integração Com O Estado Atual Do Projeto

A proposta deve se apoiar diretamente no que já existe no core:

- tabelas SQLite e artefatos versionados
- comandos `@plan stats`
- `@plan export`
- `@plan curate`
- `@plan build`
- `@plan format`

Ou seja:

- a aplicação web não precisa inventar um backend novo do zero
- ela deve começar como um cockpit sobre a infraestrutura já implementada
