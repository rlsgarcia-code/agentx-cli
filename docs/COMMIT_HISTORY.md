# Commit History

## Goal

Este arquivo registra a sequência principal de commits do repositório e o motivo de cada etapa, para facilitar onboarding de outro dev sem depender de reconstrução oral do histórico.

## Timeline

### `a211ee2` `chore: initialize agentx-cli repository scaffold`

Ponto inicial do repositório.

Inclui:

- `pyproject.toml`
- `uv.lock`
- `.gitignore`
- base mínima do package
- documentação inicial

### `cfaa142` `feat: assimilate web-cli core as agentx engine`

Assimilação do antigo `web-cli` como engine do `agentx-cli`.

Inclui:

- `src/agentx_cli/engine/`
- browser stack
- session runtime
- parser/executor
- shell e renderer
- task strategy

Resultado:

- o core do produto passa a viver dentro de `agentx_cli.engine`

### `34eb3ad` `feat: add plugin sdk and official capability plugins`

Introdução do SDK de plugins e dos plugins locais/oficiais iniciais.

Inclui:

- `src/agentx_plugin_sdk/`
- `plugins/core_shell/`
- `plugins/diffusion/`
- `plugins/apple_graph/`
- config básica de plugins

Resultado:

- o repositório deixa de ser só engine e passa a ter boundary formal para capabilities externas

### `f3c00c0` `feat: manage engine plugins through cli commands`

Integração operacional dos plugins à engine.

Inclui:

- `@plugins list|enable|disable`
- config persistida em `agentx_cli.toml`
- `core_shell` basal
- `diffusion` ativável em sessão
- testes cobrindo loader e integração na engine

Resultado:

- plugins passam a ser parte do fluxo real do CLI

### `0bd820d` `feat: add namespaced focus mode for browser and plugins`

Mudança estrutural mais importante da camada de UX/comandos.

Inclui:

- namespaces explícitos:
  - `@web.*`
  - `@shell.*`
  - `@diffusion.*`
  - `@apple.*`
- `@focus`
- `@mode`
- comandos implícitos sob foco
- prioridade de NL para namespaces focados
- remoção dos aliases legados de browser

Resultado:

- o crescimento de plugins passa a ter um modelo escalável, sem poluir o espaço global

## Reading Order For New Developers

Se alguém entrar no projeto agora, a ordem de leitura mais útil é:

1. `README.md`
2. `docs/ARCHITECTURE.md`
3. `src/agentx_cli/engine/browser_strategy/agentx_browser_strategy.py`
4. `src/agentx_plugin_sdk/protocols.py`
5. `plugins/core_shell/plugin.py`
6. `plugins/diffusion/plugin.py`
7. `tests/test_engine_plugin_integration.py`

## Current Interpretation

O estado atual do repositório é:

- engine única
- plugin system operacional
- browser tratado como domínio namespaced
- foco como mecanismo principal de ergonomia
- `unified_diffusion` integrado como plugin thin HTTP
- `apple_graph` ainda pendente de maturação
