# RL Implementation Guide

Documento principal para entender a estrutura de RL/planning já implementada no `agentx-cli`.

Escopo deste guia:

- fluxo conceitual do runtime até o replay buffer
- onde os modelos de linguagem são usados hoje
- abstrações centrais do planner e do pipeline offline
- mapeamento do ciclo de vida Markoviano (`state_t`, `action_t`, `reward_t`, `next_state_t`, `done`)
- como inspecionar o sistema no cockpit RL Ops e no CLI

Status:

- o sistema já é funcional com planning interno, persistência, replay buffer e pipeline offline de dados
- o runtime ainda depende de LLMs caros para a camada principal de raciocínio e resposta
- a policy barata treinada ainda não substitui o teacher model no runtime

## Leitura Recomendada

Se você quer a visão mais completa hoje, comece por este arquivo e depois complemente com:

- `docs/SSOT_LANGUAGE_INTERFACE.md`: definição normativa do SSOT da interface de linguagem
- `docs/ARCHITECTURE.md`: estado implementado do runtime, plugins e planning
- `docs/PROPOSAL_PLUGIN_PLANNING_POLICY.md`: visão de médio prazo para policy learning
- `docs/TESTING_AND_RL_OPS.md`: testes, runner oficial e integração com o cockpit
- `docs/PROPOSAL_RL_OPS_COCKPIT.md`: visão de produto do cockpit

## Resumo Executivo

O `agentx-cli` hoje executa um ciclo híbrido:

1. o usuário interage por linguagem natural, comandos explícitos, `@focus`, `@mode` ou `@use/@with`
2. o core cria um `PlanningDecision` por turno
3. esse planning gera um `planning context` curto
4. esse contexto é injetado no prompt do LLM principal
5. a resposta do agente ou a execução de comandos é registrada como `execution_event`
6. feedback explícito e implícito é registrado como `feedback_event`
7. o backlog é materializado em `replay_buffer`
8. o replay buffer pode ser exportado, curado, convertido em corpus e formatado em datasets de treino
9. o cockpit RL Ops permite observar tudo isso por `dashboard`, `replay buffer`, `runs`, `episodes`, `datasets` e `tests`

## Arquitetura Conceitual

### Camadas

1. `Runtime`
   Entrada do usuário, parser, execução de comandos e chamada do agente.

2. `Planning`
   Inferência heurística de intenção, ranking de ações candidatas e sugestão do próximo passo.

3. `Execution Logging`
   Registro estruturado de planejamento, execução e feedback em SQLite.

4. `Replay Materialization`
   Conversão de eventos de execução e feedback em transições treináveis.

5. `Offline Data Pipeline`
   Export, curation, build de corpus e formatting de datasets-alvo.

6. `RL Ops Cockpit`
   Observabilidade, jobs operacionais, inspeção de runs/episodes/replay/tests.

## Fluxo Conceitual

```mermaid
flowchart TD
    A["User input"] --> B["Browser strategy"]
    B --> C["PlanningEngine.plan_turn"]
    C --> D["PlanningDecision + planning context"]
    D --> E["LLM runtime (LangGraph)"]
    B --> F["Plugin NL handler or explicit command execution"]
    E --> G["Response / tool execution"]
    F --> G
    G --> H["record_execution"]
    H --> I["record_feedback (implicit/explicit)"]
    I --> J["process_replay_backlog"]
    J --> K["replay_buffer"]
    K --> L["export / curate / build / format"]
    K --> M["RL Ops cockpit"]
```

## Onde Os LLMs São Usados

Hoje os modelos de linguagem são usados principalmente na engine LangGraph.

### Construção do modelo

Arquivo:

- `src/agentx_cli/engine/agent_graph.py:603`

Pontos relevantes:

- `AgentXLangGraphAgent._build_model()` constrói `ChatOpenAI`
- o modelo vem de `OPENAI_MODEL`, com default `gpt-4.1-mini`
- se `OPENAI_API_KEY` não existir, o runtime cai para o modo sem modelo

Referência:

- `src/agentx_cli/engine/agent_graph.py:603-608`

### Planning com LLM

O LLM é usado para interpretar intenção e decidir a próxima ação no grafo principal.

Referência:

- `src/agentx_cli/engine/agent_graph.py:209-250`

Pontos:

- `_plan_with_model()` usa `SYSTEM_PROMPT`
- adiciona `INTENT_PROMPT`
- injeta `state.planning.current_system_context` como mensagem `system`
- envia histórico recente + snapshot do browser + objetivo atual
- pede saída estruturada em `AgentIntent`

### Resposta final com LLM

O LLM também é usado para redigir a resposta final ao usuário.

Referência:

- `src/agentx_cli/engine/agent_graph.py:253-285`

Pontos:

- `_answer_with_model()` usa `SYSTEM_PROMPT`
- adiciona `FINAL_RESPONSE_PROMPT`
- injeta `state.planning.current_system_context`
- usa histórico recente + snapshot do runtime

### Prompts base

Arquivo:

- `src/agentx_cli/engine/prompts.py:1`

Esse arquivo contém:

- `SYSTEM_PROMPT`
- `INTENT_PROMPT`
- `FINAL_RESPONSE_PROMPT`

## Onde O Planning Entra No Runtime

### Instanciação do planner

Arquivo:

- `src/agentx_cli/engine/browser_strategy/agentx_browser_strategy.py:118-121`

O `AgentXBrowserStrategy` cria um `PlanningEngine` e injeta o resolvedor de pesos por `mode`.

### Turno de linguagem natural

Arquivo:

- `src/agentx_cli/engine/browser_strategy/agentx_browser_strategy.py:298-339`

Fluxo:

1. `run_natural_language()` expande paths
2. chama `self.planning.plan_turn(...)`
3. tenta `handle_natural_language()` de plugins
4. se o plugin não consumir, chama `self._get_agent().run_turn(...)`
5. registra execução com `self.planning.record_execution(...)`
6. anexa `Próximo passo sugerido:` quando houver sugestão forte

### Suggestion UI

Arquivo:

- `src/agentx_cli/engine/browser_strategy/agentx_browser_strategy.py:1234-1254`

É aqui que o sistema decide mostrar:

- `Próximo passo sugerido:`
- `use: @algum.comando`

### Controles operacionais do planner

Arquivo:

- `src/agentx_cli/engine/browser_strategy/agentx_browser_strategy.py:912-1232`

Controles principais:

- `@next`
- `@plan stats`
- `@plan accept`
- `@plan reject`
- `@plan export`
- `@plan curate`
- `@plan build`
- `@plan format`

## Abstrações Relevantes

### Estado da sessão

Arquivo:

- `src/agentx_cli/engine/schema/planning.py:9-26`

Classe:

- `PlanningState`

Campos importantes:

- `session_id`
- `conversation_id`
- `chat_turn_counter`
- `round_override_namespace`
- `current_system_context`
- `last_intent_inference`
- `last_suggested_action_id`
- `last_suggested_namespace`
- `last_candidate_actions`
- `last_planning_event_id`
- `last_execution_event_id`
- `last_feedback_event_id`

### Contratos internos do planner

Arquivo:

- `src/agentx_cli/engine/planning/models.py:7-115`

Classes principais:

- `PluginSelectionDescriptor`
- `PluginUseCase`
- `PlanningActionCandidate`
- `PlanningDecision`
- `PlanningReplayEvent`
- `ReplayBufferItem`

Essas classes são a melhor forma de entender a modelagem interna do módulo.

### Engine do planner

Arquivo:

- `src/agentx_cli/engine/planning/engine.py:24-349`

Responsabilidades:

- inferir namespaces relevantes
- inferir intenção textual
- ranquear ações candidatas por catálogo semântico
- construir `planning context`
- registrar planning, execution e feedback
- expor sampling/export/curation/build/format

### Store do planner

Arquivo:

- `src/agentx_cli/engine/planning/store.py:10-663`

Responsabilidades:

- criar tabelas SQLite
- gravar planning/execution/feedback
- materializar `replay_buffer`
- priorizar amostras
- exportar dataset JSONL
- limpar o buffer

### Catálogo semântico dos plugins

Exemplo concreto:

- `plugins/server/plugin.py:310`
- `plugins/server/plugin.py:341`
- `plugins/server/plugin.py:764`

Pontos:

- `selection_descriptor()`
- `use_case_catalog()`
- `handle_natural_language()`

Isso mostra como plugins entram no ranking semântico do planner.

## Mapeamento Do Processo Markoviano

O sistema já produz uma transição próxima de RL clássico, ainda que o domínio seja conversacional e orientado a planning.

### `state_t`

Materializado em:

- `src/agentx_cli/engine/planning/store.py:353-369`

Hoje inclui:

- `conversation_id`
- `chat_turn_id`
- `chat_message_index`
- `intent_inference_at_t`
- `focused_namespaces`
- `mode_name`
- `mode_namespace_weights`
- `active_plugins`
- `active_namespaces`
- `candidate_actions`
- `chosen_action`
- `chosen_action_value`
- `history_window_ref`
- `history_window_snapshot`

### `action_t`

Materializado em:

- `src/agentx_cli/engine/planning/store.py:370`

Origem:

- `executed_action` registrado em `execution_events`

Na prática, é a ação realmente tomada, não apenas a sugerida.

### `reward_t`

Materializado em:

- `src/agentx_cli/engine/planning/store.py:375`

Hoje ele é composto por:

- reward base de execução
- mais reward de feedback

Origens:

- `PlanningEngine.record_execution()` em `src/agentx_cli/engine/planning/engine.py:116-156`
- `PlanningEngine.record_feedback()` em `src/agentx_cli/engine/planning/engine.py:179-227`

Heurística atual:

- execução `ok` tende a contribuir positivamente
- execução com erro tende a contribuir negativamente
- seguir sugestão anterior adiciona reward implícita
- `user_accept` e `user_reject` alteram o replay com pesos maiores

### `next_state_t`

Materializado em:

- `src/agentx_cli/engine/planning/store.py:384-389`

Hoje inclui:

- `planning_next_state_ref`
- `execution_next_state_ref`
- `execution_result`
- `feedback_payload`

### `done`

Materializado em:

- `src/agentx_cli/engine/planning/store.py:376`

Origem:

- `execution_events.done`

Hoje é uma aproximação operacional de terminalidade:

- falha relevante
- encerramento de passo
- ou fim de unidade de execução observada

Ainda não é uma definição formal de episódio MDP completo.

## Como O Replay Buffer É Construído

### Tabelas base

Arquivo:

- `src/agentx_cli/engine/planning/store.py:20-142`

Tabelas:

- `planning_turns`
- `execution_events`
- `feedback_events`
- `replay_buffer`
- `planning_replay_events`

### Materialização

Arquivo:

- `src/agentx_cli/engine/planning/store.py:303-422`

O `process_replay_backlog()`:

1. lê `execution_events`
2. tenta juntar com `planning_turns`
3. tenta juntar com o último `feedback_event` da execução
4. constrói `state_t`
5. constrói `action_t`
6. calcula `reward_t`
7. constrói `next_state_t`
8. define `done`
9. calcula bucket e prioridade
10. persiste em `replay_buffer`

### Priorização

Arquivo:

- `src/agentx_cli/engine/planning/store.py:552-574`

Buckets atuais:

- `explicit_reject`
- `explicit_accept`
- `failure`
- `drift`
- `positive_follow`
- `standard`

## Pipeline Offline

### Export

Arquivos:

- `src/agentx_cli/engine/planning/engine.py:293-301`
- `src/agentx_cli/engine/planning/store.py:490-533`

Saída:

- JSONL com transições do replay buffer

### Curadoria

Arquivos:

- `src/agentx_cli/engine/planning/engine.py:308-316`
- `src/agentx_cli/engine/planning/curator.py:16-101`

Saída:

- bundle versionado com `train.jsonl` e `manifest.json`

### Build de corpus

Arquivos:

- `src/agentx_cli/engine/planning/engine.py:323-333`
- `src/agentx_cli/engine/planning/worker.py:11-174`

Saída:

- corpus versionado com `train.jsonl`, `validation.jsonl` e `manifest.json`

### Formatting de targets

Arquivos:

- `src/agentx_cli/engine/planning/engine.py:342-349`
- `src/agentx_cli/engine/planning/formatter.py:12-114`

Targets atuais:

- `next_step`
- `accept_reject`
- `action_ranking`

## Como Visualizar O Ciclo No Cockpit

### Serviço de dados

Arquivo:

- `src/agentx_cli/rl_ops/data.py`

Entradas principais:

- `dashboard()` em `src/agentx_cli/rl_ops/data.py:21`
- `replay_buffer()` em `src/agentx_cli/rl_ops/data.py:98`
- `datasets()` em `src/agentx_cli/rl_ops/data.py:171`
- `planning_runs()` em `src/agentx_cli/rl_ops/data.py:326`
- `episodes()` em `src/agentx_cli/rl_ops/data.py:371`
- `planning_run_detail()` em `src/agentx_cli/rl_ops/data.py:431`
- `episode_detail()` em `src/agentx_cli/rl_ops/data.py:535`

### Servidor do cockpit

Arquivo:

- `src/agentx_cli/rl_ops/server.py:227-255`

O `run_server()`:

- resolve o banco
- instancia `RlOpsDataService`
- instancia `PlanningEngine`
- sobe o servidor HTTP

### Como enxergar o ciclo Markoviano na UI

A forma mais útil hoje é:

1. abrir `Replay Buffer`
2. entrar em uma transição
3. inspecionar:
   - `intent_inference_at_t`
   - `state_t`
   - `action_t`
   - `reward_t`
   - `next_state_t`
   - `feedback_event`

Depois, complementar com:

4. `Runs`
   Para ver a progressão por `conversation_id`

5. `Episodes`
   Para ver a rodada completa agregada por conversa

6. `Datasets`
   Para acompanhar export, bundle, corpus e targets formatados

## Como Visualizar Pelo CLI

Controles úteis:

- `@next`
- `@next 2`
- `@plan stats`
- `@plan accept`
- `@plan reject`
- `@plan export ...`
- `@plan curate ...`
- `@plan build ...`
- `@plan format ...`

Esses comandos mostram o planner em operação sem expor terminologia interna de RL ao usuário final.

## Onde O Sistema Ainda Depende De LLM Caro

Hoje a dependência principal está aqui:

- `src/agentx_cli/engine/agent_graph.py:232-249`
- `src/agentx_cli/engine/agent_graph.py:267-285`
- `src/agentx_cli/engine/agent_graph.py:603-608`

Em termos práticos:

- o teacher model ainda é quem interpreta intenção no grafo principal
- o teacher model ainda é quem redige a resposta final
- o planner já prepara o contexto e coleta os dados
- mas a policy barata treinada ainda não foi plugada como substituta

## O Que Falta

Ainda não existe no runtime:

- trainer barato efetivo
- policy treinada em produção
- orquestração teacher/student no tempo de execução
- avaliação offline/online formal da policy
- política de fallback entre modelo caro e policy barata

## Documento Principal

Se a sua pergunta for:

- "onde está a visão mais completa da RL implementada?"

Resposta:

- use este arquivo como documento principal

Se a sua pergunta for:

- "o que já está implementado no runtime?"

Complemento:

- `docs/ARCHITECTURE.md`

Se a sua pergunta for:

- "qual é a visão de médio prazo de policy learning?"

Complemento:

- `docs/PROPOSAL_PLUGIN_PLANNING_POLICY.md`
