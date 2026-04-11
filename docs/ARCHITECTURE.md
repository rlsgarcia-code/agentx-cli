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
- lista de comandos aceitos sob foco
- command dispatch
- hook de linguagem natural

### Official/Local Plugins

Plugins atuais em `plugins/`:

- `core_shell`
- `diffusion`
- `apple_graph`

Estado:

- `core_shell`: plugin basal read-only para shell local
- `diffusion`: plugin thin HTTP integrado ao `unified_diffusion`
- `apple_graph`: plugin esquelético, ainda não concluído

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

### Focused Commands

Quando o usuário trava um ou mais namespaces com `@focus` ou `@mode`, comandos curtos passam a ser resolvidos implicitamente.

Exemplos:

- `@focus web` -> `goto ...`, `click ...`, `search ...`
- `@focus shell` -> `ls`, `cat`, `ps`
- `@mode research` -> `web,shell`
- `@mode image` -> `diffusion,shell`

Regras:

- fora de foco, usa namespace explícito
- com foco, o namespace pode ficar implícito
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
  tests/
  docs/
```

## Next Architectural Steps

1. Integrar `apple_graph` com o mesmo modelo thin adotado em `diffusion`.
2. Melhorar autocomplete e prompt awareness com base no foco ativo.
3. Integrar `excel_workspace` sem quebrar o espaço global de comandos.
