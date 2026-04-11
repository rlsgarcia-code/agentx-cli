# AgentX CLI Integration Plan

## Status

O repositório já está em runtime único.

Estado atual:

- a base do antigo `web-cli` foi assimilada para `src/agentx_cli/engine/`
- o namespace antigo `app` foi removido
- o runtime paralelo foi descontinuado
- o plugin system convergiu para dentro da engine principal
- browser commands usam namespace explícito `@web.*`
- plugins usam namespaces explícitos e foco operacional
- aliases legados de browser foram removidos

## Arquitetura Atual

```text
agentx-cli/
  src/
    agentx_cli/
      cli.py
      config.py
      engine/
        bootstrap.py
        runtime/
        shell/
        schema/
        browser/
        browser_strategy/
        task_strategy/
    agentx_plugin_sdk/
  plugins/
    core_shell/
    apple_graph/
    diffusion/
```

## Runtime Único

O runtime de produto agora é a engine.

Responsável por:

- session runtime
- strategy model
- shell e renderer
- browser stack
- state/schemas
- command parser/executor
- integração de plugins
- foco de namespace por sessão

Entradas principais:

- `agentx_cli.cli`
- `agentx_cli.engine.bootstrap.run_agentx_cli`

## Plugins na Engine

A engine já suporta:

- comando namespaced de plugin
- NL hook por plugin antes do agent padrão
- merge inicial de sugestões e help
- ativação/configuração via `agentx_cli.toml`
- gerenciamento em sessão com `@plugins list|enable|disable`
- `/` e `/path` como capacidades basais da engine
- `@focus` e `@mode` para namespace lock operacional
- browser commands namespaced em `@web.*`
- comandos implícitos sob foco
- remoção dos aliases legados de browser

Plugins já conectados à engine:

- `core_shell` default-on com opt-out
- `diffusion`

## Integrações

### `unified_diffusion`

Direção:

- permanece aplicação/servidor independente
- `agentx-cli` usa um plugin thin HTTP

Estado:

- plugin `diffusion` já implementado
- comandos e NL já convergidos para a engine
- ativação em sessão via `@plugins enable diffusion`

### `apple-graph-api`

Direção:

- plugin oficial orientado a serviço local

Estado:

- existe plugin esquelético, ainda não integrado à engine como capability completa

## Próximos Passos Reais

1. Integrar `apple_graph` na engine com o mesmo modelo usado em `diffusion`.
2. Endurecer a UX de prompt/autocomplete sob foco ativo.
3. Integrar `excel_workspace`.
