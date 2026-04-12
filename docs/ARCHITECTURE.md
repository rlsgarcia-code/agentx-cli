# Architecture

## Overview

`agentx-cli` opera hoje com runtime único e engine principal em `src/agentx_cli/engine/`. O antigo `web-cli` foi assimilado como base da engine, mas o produto já não usa mais o namespace `app` nem depende de um runtime paralelo.

## Main Layers

### Engine

Responsável por:

- session runtime
- shell e renderer
- browser stack
- parser e executor de comandos
- estado da sessão
- integração principal com plugins

Entradas:

- `agentx_cli.cli`
- `agentx_cli.engine.bootstrap.run_agentx_cli`

### Plugin SDK

`src/agentx_plugin_sdk/` define:

- loader
- registry
- manifest/modelos
- contratos de plugin

O SDK hoje já suporta:

- namespace explícito por plugin
- namespaces secundários/aliases focáveis por plugin
- lista de comandos aceitos sob foco
- command dispatch
- hook de linguagem natural

### Official/Local Plugins

Plugins atuais em `plugins/`:

- `core_shell`
- `diffusion`
- `apple_graph`
- `server`

Estado:

- `core_shell`: plugin basal read-only para shell local
- `diffusion`: plugin thin HTTP integrado ao `unified_diffusion`
- `apple_graph`: plugin esquelético, ainda não concluído
- `server`: plugin SSH para servidor Linux remoto, com subpackage de streaming focável via namespace `streaming`

## Command Model

O CLI agora é organizado em três camadas:

### Global Commands

Poucos e estáveis:

- `@help`
- `@plugins ...`
- `@focus ...`
- `@mode ...`
- `@config ...`

### Namespaced Commands

Comandos de domínio precisam de namespace explícito quando não há foco:

- `@web.goto ...`
- `@web.click ...`
- `@shell.ls`
- `@diffusion.models`
- `@apple.health`
- `@server.help`
- `@server.overview`
- `@server.health`
- `@server.access`
- `@server.activity`
- `@server.inspect`
- `@server.check`
- `@server.backup`
- `@streaming.overview`
- `@streaming.health`
- `@streaming.runtime`
- `@streaming.compare`
- `@streaming.publish`
- `@streaming.recover`
- `@linux.help`
- `@linux.net.summary`
- `@linux.fs.read`
- `@linux.systemd.failed`
- `@streaming.help`

### Focused Commands

Quando o usuário trava um ou mais namespaces com `@focus` ou `@mode`, comandos curtos passam a ser resolvidos implicitamente.

Exemplos:

- `@focus web` -> `goto ...`, `click ...`, `search ...`
- `@focus shell` -> `ls`, `cat`, `ps`
- `@focus server` -> `overview`, `health`, `access`, `activity`, `storage`, `services`, `logs`, `inspect`, `check`, `backup`, `connect`, `run`
- `@focus streaming` -> `help`, `overview`, `health`, `logs`, `runtime`, `config`, `compare`, `publish`, `recover`, `release`, `restart`
- `@focus linux` -> `help`, `network`, `host-summary`, `net-summary`, `net-routes`, `net-dns`, `net-ping`, `net-curl`, `proc-top`, `ports`, `fs.read`, `systemd.failed`, `systemctl`, `ssh`
- `@mode research` -> `web,shell`
- `@mode image` -> `diffusion,shell`

Regras:

- fora de foco, usa namespace explícito
- com foco, o namespace pode ficar implícito
- plugins podem expor namespaces secundários sem se dividir em plugins separados
- `@use <namespace> ...` e `@with <namespace> ...` fazem override por rodada sem alterar `focus` nem `mode`
- `@next` expõe a lista curta de próximos passos sugeridos pelo planner, sem mostrar detalhes internos da policy
- `@plan accept` e `@plan reject` registram feedback explícito do usuário sobre o plano/passo sugerido
- `@plan stats` expõe um resumo operacional do backlog do planner, sem expor terminologia de treino ao usuário final
- `@plan export <arquivo.jsonl>` exporta um dataset JSONL do replay buffer, com estratégia `priority` ou `diverse` e limite opcional
- `@plan curate <diretorio>` gera um bundle versionado com `manifest.json` e `train.jsonl`, para consumo por worker offline de treino
- `@plan build <bundles_dir> <output_dir>` mescla bundles, deduplica amostras e gera corpus final versionado com `train.jsonl`, `validation.jsonl` e `manifest.json`
- `@plan format <corpus_dir> <output_dir>` deriva formatos-alvo específicos do corpus final, como `next_step`, `accept_reject` e `action_ranking`

### Plugin Context Flow

No desenho atual, o contexto de plugin é distribuído em duas trilhas diferentes:

1. Interface terminal e navegação do CLI
2. Interface de linguagem do agente

Fluxo atual no core:

- `prompt_suggestions()` do plugin entra no prompt profile e alimenta autocomplete e exemplos do terminal
- `prompt_tips()` do plugin entra no prompt profile e alimenta comentários curtos mostrados ao lado dos comandos
- `help_sections()` do plugin entra em `@help` e compõe a ajuda agregada do sistema
- `focus_commands()` e `focus_commands_for_namespace()` controlam quais aliases curtos ficam válidos durante `@focus`
- `execute_command()` recebe `PluginExecutionRequest` e executa o comando quando o usuário escolhe um namespace explícito ou um comando implícito em foco
- `handle_natural_language()` pode interceptar texto livre antes do LangGraph, retornando um `PluginRenderResult`

### O Que Realmente Chega Ao LLM

Hoje, o agente LangGraph recebe:

- histórico recente da conversa
- snapshot do browser/runtime web
- um `planning context` curto gerado internamente pelo core por turno
- resultado textual de comandos de plugin apenas se esse resultado já tiver sido registrado como mensagem na conversa

Hoje, o agente LangGraph não recebe de forma estruturada:

- `context_blocks()` dos plugins
- `tool_specs()` dos plugins
- `command_specs()` dos plugins
- configuração ativa do plugin
- namespaces/focos ativos como parte explícita do system prompt

Na prática isso significa:

- plugins afetam fortemente a UX do terminal
- plugins também podem influenciar o LLM via `planning context` interno derivado de catálogos semânticos e estado da sessão
- plugins podem responder diretamente a texto livre só se implementarem `handle_natural_language()`
- fora disso, o LLM principal ainda não consome automaticamente todo o contrato do plugin; ele recebe apenas o resumo curto que o core monta para aquele turno

### Limitação Atual

`context_blocks()` existe no SDK, mas no estado atual do engine não está conectado ao prompt do agente.

`tool_specs()` e `command_specs()` também não entram no prompt do modelo; hoje servem principalmente para:

- validação de conflitos no loader
- documentação implícita do contrato do plugin

O que existe agora no core é um planning engine interno:

- infere intenção por turno
- considera `focus`, `mode`, override por rodada e histórico recente
- usa catálogos semânticos de plugins quando disponíveis
- injeta um resumo curto como system context no LangGraph
- registra eventos em SQLite com `conversation_id`, `chat_turn_id` e `chat_message_index`
- separa persistência em `planning_turns`, `execution_events` e `feedback_events`, preservando `planning_replay_events` como trilha de compatibilidade
- materializa um `replay_buffer` derivado do backlog de execução + feedback, pronto para sampling de treino/policy
- classifica itens do replay buffer em buckets operacionais como `explicit_accept`, `explicit_reject`, `failure`, `drift`, `positive_follow` e `standard`
- suporta sampling por prioridade e sampling diversificado por bucket
- guarda no estado o passo sugerido atual para medir se o usuário segue ou não essa sugestão em rodadas posteriores
- usa pesos por namespace derivados de `@mode` para priorização interna do planner, sem reduzir a relevância dos outros namespaces presentes em `focus`

### Consequência Para O Plugin Server

No `server` isso significa:

- `@server`, `@streaming` e `@linux` ficam bem descobríveis via autocomplete, tips e help
- `@use streaming ...` pode forçar o roteamento por uma rodada sem mexer na sessão inteira
- os comandos explícitos funcionam bem
- `@focus server`, `@focus streaming` e `@focus linux` melhoram bastante a ergonomia do terminal
- o modelo passa a receber um resumo curto do plano sugerido e dos namespaces relevantes
- a UI pode mostrar um bloco curto de `Próximo passo sugerido:` quando o planner encontra uma ação semanticamente forte
- mas ele ainda não consome automaticamente `context_blocks()` ou o contrato completo do plugin

### Avaliação Crítica

O desenho atual é bom para:

- CLI namespace-driven
- descoberta de comandos
- execução determinística de comandos de domínio
- instrumentação de planning e replay logging para evolução futura de policy

O desenho atual é fraco para:

- grounding semântico de plugins dentro da camada de linguagem
- uso de contexto persistente de plugin no planejamento do agente
- delegação natural de intenção humana para capacidades de plugin sem comando explícito
- aprendizado de política ainda heurístico, não treinado

### Próxima Evolução Recomendada

Para fazer plugins participarem de verdade da interface de linguagem, a evolução mais importante é:

- injetar `context_blocks()` dos plugins ativos e focados no prompt do agente

Depois disso, a segunda evolução seria:

- expor ao agente um resumo leve de `command_specs()` dos plugins ativos/focados

E, por último:

- deixar `handle_natural_language()` ser complementar, não o único caminho para plugins responderem a linguagem natural
- se houver ambiguidade entre namespaces focados, a engine exige namespace explícito

## Browser Command Policy

Browser commands agora usam apenas `@web.*`.

Comandos legados removidos:

- `@goto`
- `@search`
- `@click`
- `@type`
- `@press`
- `@scroll`
- `@back`
- `@extract`
- `@elements`
- `@url`
- `@title`

Substituição oficial:

- `@goto` -> `@web.goto`
- `@click` -> `@web.click`
- etc.

## Basal Capabilities

Capacidades tratadas como basais pela engine:

- `/` e `/path` para navegação/attachment
- `core_shell` como plugin default-on

`core_shell` continua removível por opt-out via `@plugins disable core_shell`, mas faz parte do baseline do produto.

### Slash File Surface

O `/` não é plugin. É parte do funcionamento core da engine.

Comportamento atual:

- completion inline no prompt para arquivos e diretórios
- suporte a referências embutidas em texto, como `resuma /README.md`
- fallback navigator pós-Enter para navegação e seleção por índice
- attachment de arquivo ao contexto como `[file:... Ntokens]`

### Sandbox Root

O slash usa um root lógico de sandbox.

Fontes de configuração:

- `workspace.sandbox_root` em `agentx_cli.toml`
- `AGENTX_CLI_SANDBOX_DIR`
- `SANDBOX_DIR`
- `.env` na raiz do projeto

Regra:

- `/` deve partir do sandbox configurado
- a navegação não deve escapar desse root

## NL Routing

O runtime da engine usa:

- command parsing para comandos explícitos
- resolução implícita via foco
- hook de NL por plugin
- agent principal como fallback

Com namespaces focados, plugins focados ganham prioridade no roteamento de linguagem natural.

## Repository Layout

```text
agentx-cli/
  src/
    agentx_cli/
      cli.py
      config.py
      engine/
    agentx_plugin_sdk/
  plugins/
    core_shell/
    diffusion/
    apple_graph/
    server/
  tests/
  docs/
```

## Next Architectural Steps

1. Integrar `apple_graph` com o mesmo modelo thin adotado em `diffusion`.
2. Melhorar autocomplete e prompt awareness com base no foco ativo.
3. Integrar `excel_workspace` sem quebrar o espaço global de comandos.
