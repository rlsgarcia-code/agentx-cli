# PROPOSAL: Plugin Language Context Injection

Status: proposta de arquitetura parcialmente implementada de forma reduzida.

Regra de uso:

- este documento não altera o comportamento atual do sistema
- o sistema não deve seguir esta proposta automaticamente
- esta proposta só deve orientar implementação futura se o usuário pedir explicitamente

Leitura correta deste status:

- o sistema já injeta um `planning context` curto no prompt do modelo
- esse contexto já leva em conta `focus`, `mode`, override por rodada e catálogo semântico de plugins
- a proposta completa deste documento ainda não está implementada
- ainda não existe injeção estruturada completa de `context_blocks()`, `command_specs()` ou um contrato formal de `PluginLanguageContext`

## Estado Atual De Implementação

Hoje já existe:

- `planning context` dinâmico por turno, injetado no prompt do agente
- uso de catálogo semântico de plugins para sugerir próximo passo
- influência de `focus`, `mode` e `@use/@with` na seleção de contexto
- priorização prática do plugin/namespace mais relevante para o turno

Hoje ainda não existe:

- API formal `PluginLanguageContextRequest`
- API formal `PluginLanguageContext`
- expansão estruturada de namespace primário + secundários por contrato do SDK
- uso direto de `context_blocks()` no prompt do modelo
- uso estruturado de `tool_specs()` e `command_specs()` no prompt do modelo

Objetivo:

- planejar uma mecânica de injeção de contexto de plugins na interface de linguagem
- respeitar `focus`, `mode` e o caso geral
- reduzir poluição de prompt e roteamento incorreto

## Problema Atual

No desenho atual:

- plugins entram bem na UX do terminal
- plugins entram em `help`, `autocomplete`, `tips` e `focus`
- plugins não entram de forma estruturada no prompt do LLM

Na prática:

- o usuário descobre e executa bem `@server.overview`, `@streaming.publish` e `@linux.net.summary`
- mas uma frase livre como `diagnostique o servidor` não ganha grounding automático do plugin só porque ele está ativo

## Princípios

- `focus` explícito tem precedência máxima
- `mode` é contexto de trabalho, não substituto de `focus`
- só um namespace deve ser expandido por turno
- os demais namespaces devem entrar apenas como resumo curto
- contexto de plugin nunca deve autorizar ação destrutiva
- o core deve controlar orçamento e precedência, não o plugin

## Modelo Proposto

Por turno, o core monta 4 camadas:

1. `primary context`
2. `secondary context`
3. `ambient context`
4. `recent evidence`

### 1. Primary Context

Só um namespace pode ser primário por turno.

Ordem de seleção:

1. namespace explicitamente mencionado na mensagem
2. primeiro namespace do `focus`
3. primeiro namespace do `mode`
4. classificador simples por intenção/palavras-chave
5. nenhum, se continuar ambíguo

### 2. Secondary Context

Até 2 namespaces adicionais podem entrar como resumo curto.

Origem:

- namespaces restantes do `focus`
- namespaces restantes do `mode`

### 3. Ambient Context

Resumo mínimo dos plugins ativos não priorizados.

Formato:

- uma linha por plugin ou namespace
- sem catálogo de comandos

### 4. Recent Evidence

Entram apenas resultados recentes que sejam:

- do mesmo namespace primário
- do turno imediatamente anterior ou ainda claramente relevantes

Não entram:

- resultados antigos irrelevantes
- dumps longos de comandos
- conteúdo técnico sem relação com a pergunta atual

## Regras De Precedência

- `focus` manual vence `mode`
- `mode` só expande contexto se não houver `focus` explícito
- menção explícita do usuário pode superar o `focus` para aquele turno, se a intenção for inequívoca
- namespaces não priorizados devem ficar compactos

## Stress Test E Ajustes

### Caso 1: focus múltiplo

Exemplo:

- `@focus web,streaming`

Regra:

- para autocomplete e comandos implícitos, ambos continuam válidos
- para o LLM, apenas o primeiro vira `primary`
- os demais viram `secondary`

### Caso 2: mode + focus

Exemplo:

- `@mode research`
- depois `@focus streaming`

Regra:

- `focus` eclipsa `mode` para contexto expandido
- o `mode` pode continuar influenciando UX da sessão, mas não deve dominar o prompt

### Caso 3: plugins barulhentos

Risco:

- um plugin pode gerar contexto excessivo

Regra:

- o core define `char_budget`
- o plugin devolve blocos curtos
- o core corta o excesso

### Caso 4: plugins parecidos

Exemplo:

- `server`, `docker`, `k8s`, `cloud`

Regra:

- o prompt não deve listar tudo em detalhe
- só o namespace primário entra expandido

### Caso 5: linguagem natural ambígua

Exemplo:

- `veja se está tudo saudável`

Regra:

- se não houver foco, não assumir namespace forte cedo demais
- usar contexto geral compacto
- deixar o classificador ou o plugin NLP resolver depois

### Caso 6: foco técnico vs intenção humana

Exemplo:

- `@focus linux`
- usuário: `publique a nova versão`

Regra:

- intenção explícita pode promover `streaming` a primário nesse turno
- `linux` continua como secundário

## API Proposta

Manter compatibilidade com `context_blocks()`, mas introduzir interface estruturada.

### Request

`PluginLanguageContextRequest`

Campos propostos:

- `latest_user_message`
- `active_namespaces`
- `focused_namespaces`
- `mode_name`
- `selected_namespace`
- `detail_level`
- `char_budget`
- `recent_plugin_results`

### Response

`PluginLanguageContext`

Campos propostos:

- `summary`
- `namespace_contexts`
- `routing_hints`
- `recommended_commands`
- `nl_hints`
- `priority`

## Fallback Compatível

Se o plugin não implementar a API nova:

- usar `context_blocks()` como resumo global compacto
- usar `prompt_tips()` para mini mapa de comando
- usar `focus_commands_for_namespace()` para resumir aliases do namespace focado

## Formato Recomendado No Prompt

Adicionar uma mensagem `system` dinâmica por turno, separada do `SYSTEM_PROMPT` fixo.

Exemplo:

```text
Plugin session context
- active plugins: server, core_shell
- focus: streaming
- mode: none

primary namespace: streaming
- purpose: operate the remote streaming stack
- safe actions: overview, health, runtime, logs, compare
- guarded actions: publish, recover, restart
- use when: deploy, rollback, service health, compose state

secondary namespace: linux
- low-level host inspection for network, filesystem, and systemd
```

## Política De Segurança

Mesmo com contexto injetado:

- ações destrutivas continuam exigindo confirmação explícita
- o LLM não deve inferir confirmação do usuário
- contexto de plugin não equivale a autorização

## Versão 1 Recomendada

Implementação mínima recomendada:

1. adicionar `PluginLanguageContextRequest`
2. adicionar `PluginLanguageContext`
3. eleger 1 namespace primário por turno
4. injetar:
   - 1 bloco expandido do primário
   - até 2 blocos resumidos secundários
   - resumo compacto dos plugins ativos
5. usar fallback em `context_blocks()` para plugins antigos
6. não usar inferência sofisticada na primeira versão

## Fora Do Escopo Nesta Proposta

- alterar automaticamente o comportamento atual do sistema
- ligar esta proposta ao runtime sem aprovação explícita do usuário
- tornar `help_sections()` ou `command_specs()` um dump automático no prompt
- autorizar ações sensíveis com base em contexto

## Observação Final

Este documento é apenas uma proposta de estudo.

Ele não deve ser tratado como especificação ativa, política do sistema, nem instrução operacional padrão.

Qualquer implementação derivada deste documento deve acontecer apenas se o usuário pedir explicitamente.
