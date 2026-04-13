# SSOT Of The Language Interface

Documento normativo para a fonte única de verdade da interface de linguagem do `agentx-cli`.

Objetivo:

- definir o que significa o módulo de planning/RL ser o SSOT da interface de linguagem
- fixar a semântica de `state_t`, `candidate_actions`, `action_t`, `reward_t`, `state_t+1` e `done`
- registrar como comandos diretos, comandos implícitos, skills e linguagem natural devem entrar no mesmo modelo
- registrar o contrato semântico de plugins que deve valer para todos os plugins
- deixar claro o que já está conforme e o que ainda não está conforme na base atual

## Princípio Central

O módulo de planning/RL é o SSOT da interface de linguagem.

Isso significa:

- todo turno do usuário deve ser interpretável como um passo dentro do mesmo sistema de estado, ação, execução e feedback
- toda interação relevante deve ser registrada no mesmo modelo de dados
- o planner é a fonte de verdade semântica para:
  - intenção
  - espaço de ação
  - ação escolhida
  - transição observada
  - feedback
  - dados de treino

Isso não significa:

- que toda interação precise chamar um LLM
- que toda ação precise passar por inferência cara
- que parser, help, autocomplete ou executor desapareçam

O SSOT é semântico e de registro, não um mandato de custo computacional.

## Regra Operacional

Toda interação deve gerar uma transição compatível com o mesmo modelo.

Classes de turno:

1. `natural_language`
2. `direct_command`
3. `focused_implicit_command`
4. `recorded_skill_step`
5. `plugin_natural_language`

Diferença entre elas:

- o modo de seleção da ação muda
- o custo e a necessidade de LLM mudam
- o formato da transição não muda

## O Que Sempre Precisa Existir

Para qualquer turno relevante, o sistema precisa ser capaz de registrar:

- `state_t`
- `candidate_actions`
- `action_t`
- `reward_t`
- `state_t_plus_1`
- `done`

Mesmo quando:

- o usuário já escolheu a ação
- a ação veio de `@focus`
- a ação veio de uma skill gravada
- a ação foi executada sem teacher model

## Semântica Canônica Da Transição

### `state_t`

`state_t` é a referência canônica ao histórico e estado da sessão até o instante da decisão.

Ele deve representar:

- o histórico do chat até o ponto exato em que a ação é escolhida
- o estado de foco e modo
- o estado operacional relevante da sessão
- o espaço de ação visível no instante `t`

Ele não deve ser:

- um resumo inventado ad hoc
- apenas uma string de intenção
- apenas um estado derivado de execução anterior

Na prática, `state_t` deve incluir pelo menos:

- `conversation_id`
- `chat_turn_id`
- `chat_message_index`
- `history_window_ref`
- `history_window_snapshot`
- `focus`
- `mode`
- `active_namespaces`
- `candidate_actions`
- `intent_inference_at_t`

## `candidate_actions`

`candidate_actions` é o espaço de ação disponível no instante `t`.

Ele deve refletir:

- namespaces ativos
- filtros por `focus`
- pesos e preferências por `mode`
- capacidades efetivamente disponíveis
- guardrails do plugin

Para cada tipo de turno:

### `natural_language`

`candidate_actions` vem do planner semântico.

### `direct_command`

`candidate_actions` continua existindo.
O fato de o usuário já ter escolhido a ação não elimina o espaço de ação daquele estado.

Nesse caso:

- o espaço pode ser filtrado pelos namespaces ativos
- a ação pedida pelo usuário deve estar contida nesse espaço

### `focused_implicit_command`

Mesmo princípio de `direct_command`, mas com espaço de ação já reduzido por `focus`.

### `recorded_skill_step`

O espaço de ação ainda existe, mas a escolha vem de uma demonstração do usuário.

## `action_t`

`action_t` é a ação efetivamente selecionada e executada.

Para `direct_command`:

- `action_t` é a ação que o usuário pediu

Para `focused_implicit_command`:

- `action_t` é a ação resolvida pelo foco/namespace implícito

Para `natural_language`:

- `action_t` é a ação escolhida pelo planner

Para `recorded_skill_step`:

- `action_t` é o step da skill gravada que foi executado

## Valor Da Ação

O sistema não deve assumir que uma ação escolhida diretamente pelo usuário tem valor `1.0` como verdade forte.

Para `direct_command`:

- a escolha é exógena ao planner
- ela deve ser registrada como escolhida pelo usuário
- o score/valor associado deve ser tratado com cautela

Diretriz:

- distinguir claramente:
  - `selected_by_user`
  - `policy_value_estimate`
  - `selection_confidence`

Se o sistema usar apenas um campo simplificado hoje, ele deve ser interpretado como fraco.

### Skills gravadas

Skills geradas por recording são uma exceção importante.

Elas devem ser tratadas como:

- sequência otimizada pelo usuário
- demonstração forte de preferência operacional

Diretriz:

- steps oriundos de skill gravada podem receber peso forte como demonstração
- isso não equivale automaticamente a valor Q verdadeiro
- é um sinal excelente para imitation/supervised warm start

## `reward_t`

`reward_t` deve ser a combinação do que se observa após a execução e do feedback disponível.

Ele pode ser incompleto inicialmente e refinado depois.

Mas a transição precisa permanecer consistente:

- execução
- feedback implícito
- feedback explícito
- resultado operacional

## `state_t_plus_1`

`state_t_plus_1` é o estado pós-execução.

Ele é obrigatório para o processo Markoviano de um passo.

Ele deve representar:

- o histórico do chat após a execução
- a resposta/resultado recebida
- o estado de sessão atualizado
- qualquer mudança relevante de planner

Ele não deve ser apenas:

- um `ref`
- um título de execução
- um payload mínimo sem ligação com o histórico pós-ação

Diretriz:

o sistema deve caminhar para um `state_t_plus_1` que seja tão bem definido quanto `state_t`.

## `done`

`done` não deve significar apenas erro de execução.

`done` deve representar terminalidade da unidade de trabalho relevante.

No domínio atual, isso precisa ser pensado em termos de:

- fim do passo
- fim da rodada do usuário
- fim do episódio operacional

Erro de execução pode contribuir para `done`, mas não deve ser a única interpretação.

## Origem Da Seleção

Toda ação escolhida deve carregar, explícita ou implicitamente, sua origem.

Modelo recomendado:

- `selection_origin = natural_language_policy`
- `selection_origin = user_direct`
- `selection_origin = focused_implicit`
- `selection_origin = user_recorded_skill`
- `selection_origin = plugin_nl`

Isso é necessário para:

- treinar corretamente
- não inflar confiança em ações que não foram escolhidas pela policy
- separar demonstração humana de decisão autônoma

## LLM Teacher E SSOT

O SSOT não exige teacher model em todo turno.

Regra:

- turnos inferenciais podem usar teacher model
- turnos diretos não precisam usar teacher model
- todos os turnos continuam entrando no mesmo modelo de transição

Em outras palavras:

- `natural_language` pode chamar LLM
- `direct_command` não precisa chamar LLM
- ambos precisam gerar a mesma estrutura de logging e replay

## Contrato Semântico De Plugins

O método de envio de contexto semântico de plugin faz parte do core engine do RL e deve ser SSOT para todos os plugins.

### Princípio

O planner não pode depender de convenções soltas por plugin.

O contrato semântico de plugin precisa ser:

- formal
- central
- comum a todos os plugins

### Contrato desejado

Todo plugin deve expor, por contrato do SDK:

1. `selection_descriptor()`
2. `use_case_catalog()`
3. `usage_context(...)`

Onde:

- `selection_descriptor()` ajuda a escolher o plugin/namespace
- `use_case_catalog()` define o espaço semântico de ações/casos de uso
- `usage_context(...)` define o contexto operacional detalhado depois da seleção

### Consequência

Esse contrato deve ser a base para:

- planner
- injeção de contexto no LLM
- suggestions/tips/help
- routing semântico

Ou seja:

o mesmo contrato precisa alimentar toda a interface de linguagem.

## O Que Não Deve Ser SSOT

As seguintes camadas podem continuar existindo, mas não podem definir a semântica sozinhas:

- parser de comandos
- executor de comandos
- help estático
- autocomplete
- prompt tips
- handlers ad hoc de plugin

Essas camadas devem derivar do SSOT, não competir com ele.

## Conformidade Atual

### Já conforme

- o planner já é o núcleo de logging para turnos de linguagem natural
- `planning_turns`, `execution_events`, `feedback_events` e `replay_buffer` já existem
- `selection_descriptor()` e `use_case_catalog()` já são usados pelo planner em prática
- `@use/@with` e `@focus/@mode` já entram no planning

### Ainda não conforme

1. comandos diretos e implícitos ainda não passam sempre por um `planning turn` canônico
2. `plugin.handle_natural_language()` ainda pode agir como roteador paralelo ao planner
3. o contrato semântico de plugin ainda não está formalizado no SDK para todos os plugins
4. `state_t_plus_1` ainda é mais pobre do que deveria
5. `done` ainda está fraco e muito acoplado a erro de execução
6. help/tips/suggestions ainda vivem parcialmente fora do contrato semântico do planner

## Regra Para Fixes E Ajustes

Qualquer ajuste futuro na interface de linguagem deve responder:

1. Isso preserva o planner como SSOT?
2. Isso gera transição compatível com o mesmo modelo?
3. Isso introduz custo de LLM desnecessário em turno direto?
4. Isso move semântica para fora do contrato central de plugins?
5. Isso empobrece `state_t` ou `state_t_plus_1`?

Se a resposta for sim para 3, 4 ou 5, o ajuste deve ser reconsiderado.

## Relação Com Outros Docs

- `docs/RL_IMPLEMENTATION_GUIDE.md`: guia amplo do que existe hoje
- `docs/ARCHITECTURE.md`: arquitetura implementada do runtime
- `docs/PROPOSAL_PLUGIN_PLANNING_POLICY.md`: visão de policy learning
- `docs/PROPOSAL_PLUGIN_LANGUAGE_CONTEXT.md`: proposta de contexto de plugin

## Status

Este documento é normativo para a direção arquitetural do SSOT da interface de linguagem.

Ele não afirma que toda a base já está conforme hoje.

Ele define:

- o modelo correto
- os limites do SSOT
- e os principais gaps de conformidade a serem resolvidos
