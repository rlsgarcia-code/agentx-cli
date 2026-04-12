# PROPOSAL: Plugin Planning, Step Suggestion, and Policy Learning

Status: proposta de arquitetura parcialmente implementada no core.

Regra de uso:

- este documento não altera o comportamento atual do sistema
- o sistema não deve seguir esta proposta automaticamente
- esta proposta só deve orientar implementação futura se o usuário pedir explicitamente

Leitura correta deste status:

- partes relevantes desta proposta já foram materializadas no core
- o sistema hoje já é funcional com planning interno, step suggestion, replay logging e pipeline offline de dados
- o runtime ainda depende de LLMs caros para a camada principal de raciocínio e resposta
- a política barata de substituição ainda não foi treinada nem colocada em produção

## Estado Atual De Implementação

Hoje já existe no sistema:

- planning interno por turno no core
- sugestão discreta de próximo passo para linguagem natural
- override por rodada com `@use` e `@with`
- feedback explícito com `@plan accept` e `@plan reject`
- persistência estruturada em SQLite com:
  - `planning_turns`
  - `execution_events`
  - `feedback_events`
  - `replay_buffer`
  - `planning_replay_events` por compatibilidade
- replay buffer materializado com priorização e buckets semânticos
- exportação JSONL do replay buffer
- curadoria de bundles versionados
- construção de corpus final `train/validation`
- formatação de datasets-alvo para:
  - `next_step`
  - `accept_reject`
  - `action_ranking`

Em outras palavras:

- o sistema já salva os dados na estrutura necessária para treinamento futuro de políticas de substituição
- o sistema ainda não usa essas políticas no lugar do LLM caro

## O Que Ainda Falta

Ainda não existe:

- treinamento real da policy barata
- avaliação offline/online da policy treinada
- política de execução plugada no runtime substituindo ou complementando o LLM caro
- roteador de decisão entre policy barata e teacher model caro
- loop explícito de teacher/student com upgrade incremental de policy
- calibração formal de reward, exploração e fallback em produção

Objetivo:

- modelar planning implícito para uso de plugins orientados a caso de uso
- sugerir ao usuário apenas o próximo passo, mantendo o plano completo interno
- registrar interações e execuções para treino futuro de policy
- permitir teacher/student setup, com modelo caro explorando e política barata aprendendo depois

## Princípios

- `planning`, `execution` e `learning` existem sempre, inclusive em `direct use`
- o usuário não deve ver termos como RL, reward, Q-value, replay buffer ou policy
- `direct use` continua existindo e deve ser tratado como dado valioso de como o usuário trabalha
- `focus` define um conjunto de namespaces relevantes, não uma hierarquia rígida de primário/secundário
- `mode` pode carregar pesos de prioridade por namespace
- plugins devem expor semântica orientada a caso de uso, não apenas comandos low level
- o sistema deve mostrar ao usuário só o necessário:
  - próximo passo sugerido
  - opcionalmente os próximos dois passos
- o plano interno pode mudar a cada passo

## Modelo Conceitual

Separar 4 blocos internos:

1. `selection context`
2. `usage context`
3. `planning state`
4. `execution trace`

### 1. Selection Context

Ajuda o sistema a decidir qual plugin ou namespace faz mais sentido para o job atual.

Cada plugin deve ter um descritivo forte de seleção, por exemplo:

- `purpose`
- `use_when`
- `avoid_when`
- `example_requests`
- `available_use_cases`

Esse bloco deve ser curto e comparável entre plugins.

### 2. Usage Context

Entra depois que o sistema já escolheu o plugin ou conjunto de namespaces relevantes.

Deve trazer:

- modelo operacional do plugin
- ações seguras
- ações que exigem confirmação
- fluxos comuns
- guardrails

### 3. Planning State

É o estado interno do plano implícito.

Campos propostos:

- `conversation_id`
- `chat_turn_id`
- `chat_message_index`
- `history_window_ref`
- `goal_summary`
- `intent_inference`
- `focused_namespaces`
- `mode_name`
- `mode_namespace_weights`
- `active_plugins`
- `candidate_use_cases`
- `candidate_actions`
- `chosen_action`
- `chosen_action_value`
- `recent_steps`
- `recent_results`
- `risk_level`
- `user_validation_state`

### 4. Execution Trace

É o registro factual do que foi sugerido, aceito, executado e observado.

## Override E Steering

Três mecanismos distintos:

### A. Direct Use

Exemplos:

- `@server.overview`
- `@streaming.publish`
- `@linux.net.summary`

Isso não é override. É uso direto e explícito.

Mesmo assim o sistema deve:

- inferir o caso de uso
- construir um plano implícito
- registrar o step como ação escolhida

### B. Override Por Rodada

Exemplos:

- `@use streaming ...`
- `@with streaming ...`

Semântica:

- vale apenas para aquela rodada
- não altera `focus`
- não altera `mode`
- força o roteamento preferencial para aquele namespace ou plugin

### C. Steering De Sessão

Exemplos:

- `@focus server,linux,streaming`
- `@mode research`

Semântica:

- `focus` define o conjunto relevante da sessão
- `mode` define o perfil de trabalho e pode carregar pesos por namespace

## Catálogo Semântico Por Plugin

Cada plugin deve ter um catálogo de use cases.

Esse catálogo deve representar:

- uma tarefa simples
- ou uma sequência operacional típica

Exemplo no plugin `server`:

- verificar saúde geral do host
- investigar problema de acesso
- investigar lentidão
- inspecionar configuração
- investigar falha de serviço
- publicar streaming
- recuperar streaming

Cada item deve conter:

- `use_case_id`
- `summary`
- `when_to_use`
- `typical_steps`
- `success_signals`
- `failure_signals`
- `guardrails`

## Planning Implícito

O usuário não precisa ver o plano completo.

O sistema:

1. lê o histórico do chat
2. infere a intenção atual
3. escolhe o caso de uso mais promissor
4. estima o valor das próximas ações candidatas
5. apresenta só o próximo passo

Opcionalmente, se o usuário pedir:

- mostra os próximos 2 passos

O plano completo continua interno e adaptativo.

## Interface Do Usuário

A UI deve permanecer simples.

Exemplo de resposta:

- `Próximo passo sugerido: verificar a saúde do streaming`

ou:

- `Próximo passo sugerido: comparar a configuração local com a remota`

O usuário pode então:

- aceitar implicitamente
- aceitar explicitamente
- rejeitar o próximo passo
- pedir outro próximo passo
- pedir os próximos dois passos
- usar um comando direto
- usar `@use` ou `@with`

## Feedback Do Usuário

O sistema deve diferenciar:

- aceitação do próximo passo
- rejeição do próximo passo
- aceitação do plano sugerido
- rejeição do plano sugerido
- edição/correção da direção
- override manual

Esse feedback é sinal de treino, mas permanece oculto da UI.

## Valor De Ação

Internamente, cada ação candidata pode ter um valor estimado.

Exemplos de ações candidatas:

- `server.health.check_overview`
- `server.access.inspect_paths`
- `server.services.inspect_failures`
- `streaming.compare_config`
- `streaming.publish_release`
- `linux.net.inspect_routes`

Importante:

- a ação candidata não precisa ser idêntica ao comando final
- uma ação semântica pode compilar para um ou mais comandos concretos

## Replay Buffer

O sistema deve manter um backlog processável de experiências, em formato próximo de replay buffer.

Esse backlog deve incluir também `direct use`.

### O Que Cada Item Deve Salvar

Campos mínimos:

- `event_id`
- `session_id`
- `conversation_id`
- `chat_turn_id`
- `chat_message_index`
- `history_window_ref`
- `history_window_snapshot`
- `intent_inference_at_t`
- `intent_confidence`
- `focused_namespaces`
- `mode_name`
- `mode_namespace_weights`
- `active_plugins`
- `candidate_use_cases`
- `candidate_actions`
- `chosen_action`
- `chosen_action_value`
- `executed_action`
- `execution_result`
- `user_feedback`
- `reward`
- `next_state_ref`
- `done`
- `teacher_model`
- `student_policy_version`

### Ponto Exato Do Chat

É obrigatório salvar:

- `conversation_id`
- o ponto exato do chat em que a intenção foi medida

Esse ponto pode ser representado por:

- `chat_turn_id`
- `chat_message_index`

Opcionalmente:

- `message_id`, se o sistema tiver ids estáveis por mensagem

Sem isso, o dado de treino perde rastreabilidade temporal.

## Processamento Do Backlog

O backlog não deve ser tratado como log passivo apenas.

Deve existir um fluxo que:

1. lê eventos novos
2. filtra eventos válidos para treino
3. calcula ou recalcula reward
4. normaliza representações
5. decide o que entra no replay buffer ativo
6. amostra lotes para treino

Status atual:

- implementado de forma funcional
- já existe backlog processável
- já existe replay buffer ativo
- já existe exportação e curadoria
- ainda não existe o trainer/policy runner final

### Critérios De Inclusão

Entram preferencialmente:

- interações com intenção clara
- passos efetivamente executados
- feedback explícito do usuário
- casos concluídos
- casos corrigidos por override do usuário

Podem ser excluídos ou rebaixados:

- eventos ambíguos
- execuções incompletas
- sessões corrompidas
- passos sem contexto suficiente

### Replay Buffer Ativo

Campos conceituais por transição:

- `state_t`
- `action_t`
- `reward_t`
- `state_t_plus_1`
- `done`
- `metadata`

### Sampling

O sistema pode usar:

- amostragem uniforme
- prioridade por novidade
- prioridade por erro
- prioridade por feedback explícito do usuário
- prioridade por custo do teacher model

## Reward Oculto

O usuário não deve ver terminologia de reward.

Internamente, sinais possíveis:

- aceitou sugestão
- rejeitou sugestão
- corrigiu direção
- pediu próximos passos
- concluiu o job
- falhou
- precisou escalar para modelo caro
- resolveu com política barata

## Teacher / Student

Médio prazo:

- teacher: modelo caro explora cenários, planeja e executa
- student: política barata aprende com o backlog

Subproblemas de aprendizado:

1. inferência de intenção
2. seleção de caso de uso
3. ranking de ações candidatas
4. previsão de aceitação do próximo passo

## Papel De `focus` E `mode`

### Focus

`focus` define quais namespaces importam para a sessão.

Todos os namespaces em `focus` devem ser tratados como relevantes.

O planner escolhe ações dentro desse conjunto, sem impor uma estrutura fixa de primário/secundário.

### Mode

`mode` pode definir pesos por namespace.

Exemplo conceitual:

- `ops`: `server=1.0`, `streaming=0.9`, `linux=0.7`
- `research`: `web=1.0`, `shell=0.8`

Esses pesos influenciam ranking, não autorização.

## Segurança

Mesmo com planning avançado:

- ações destrutivas continuam exigindo confirmação explícita
- contexto e valor estimado não equivalem a autorização
- o sistema não deve inferir confirmação do usuário

## Implementação Incremental Recomendada

1. adicionar catálogo semântico por plugin
2. adicionar `@use` e `@with` como override por rodada
3. adicionar `planning_state` interno
4. registrar cada step em storage com referência de conversa e ponto do chat
5. criar pipeline de backlog para replay buffer
6. depois treinar política barata com dados do teacher

## Fora Do Escopo Nesta Proposta

- alterar automaticamente o runtime atual
- expor terminologia de RL ao usuário
- tornar o plano completo obrigatório na UI
- congelar o plano completo entre passos

## Observação Final

Este documento é apenas uma proposta de estudo.

Ele não deve ser tratado como especificação ativa, política do sistema, nem instrução operacional padrão.

Qualquer implementação derivada deste documento deve acontecer apenas se o usuário pedir explicitamente.
