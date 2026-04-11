# agentx-cli

`agentx-cli` é a base de linha de comando do ecossistema AgentX.

Hoje o repositório gira em torno de um runtime único:

- `src/agentx_cli/engine/`: engine principal do CLI

Plugins locais/oficiais entram como extensões da engine por meio de:

- `src/agentx_plugin_sdk/`
- `plugins/`

## Estrutura

- `src/agentx_cli/engine/`: runtime, strategies, shell, browser stack e schemas
- `src/agentx_cli/`: entrypoint fino do CLI
- `src/agentx_plugin_sdk/`: loader, registry e contratos de plugin
- `plugins/`: plugins locais/oficiais em desenvolvimento
- `tests/`: testes do loader, plugins e integração com a engine
- `docs/`: documentação local do repositório

## Uso

Entry point principal:

```bash
PYTHONPATH=src python3 -m agentx_cli.cli
```

Selecionar strategy:

```bash
AGENTX_CLI_STRATEGY=browser PYTHONPATH=src python3 -m agentx_cli.cli
AGENTX_CLI_STRATEGY=tasks PYTHONPATH=src python3 -m agentx_cli.cli
```

O bootstrap lê `agentx_cli.toml` na raiz do repositório para ativação/configuração de plugins.

Comandos úteis dentro do próprio CLI:

```text
@plugins list
@plugins enable diffusion
@plugins disable core_shell
@focus web
@mode research
@web.goto https://example.com
goto https://example.com
@shell.ls
ls
```

Regras atuais:

- `core_shell` é capability basal, `enabled_by_default`, removível só por opt-out
- `diffusion` é opt-in e pode ser ligado pelo próprio CLI sem depender de env var
- `/` e `/path` são capacidades basais da engine, não um fluxo opcional separado
- comandos de plugin e browser estão convergindo para namespaces explícitos como `@web.*`, `@shell.*`, `@diffusion.*`
- `@focus` e `@mode` permitem travar namespaces e usar comandos implícitos curtos
- aliases globais legados de browser como `@goto` e `@click` foram removidos

Migração recomendada:

- `@goto` -> `@web.goto`
- `@search` -> `@web.search`
- `@click` -> `@web.click`
- `@type` -> `@web.type`
- `@press` -> `@web.press`
- `@scroll` -> `@web.scroll`
- `@back` -> `@web.back`
- `@elements` -> `@web.elements`
- `@extract` -> `@web.extract`
- `@url` -> `@web.url`
- `@title` -> `@web.title`

## Dependências

A engine usa:

- `langgraph`
- `langchain-openai`
- `playwright`
- `pydantic`
- `prompt_toolkit`

Setup típico:

```bash
cd /Users/robinsongarcia/projects/agentx-cli
python3 -m pip install -e .
python3 -m playwright install chromium
```

Ou com `uv`:

```bash
cd /Users/robinsongarcia/projects/agentx-cli
uv sync
uv run playwright install chromium
```

## Estado Atual

- a engine foi assimilada ao namespace `agentx_cli.engine`
- o namespace antigo `app` foi removido
- o runtime paralelo foi descontinuado
- o plugin system já começou a convergir para dentro da engine
- `core_shell` é default-on com opt-out via `@plugins disable core_shell`
- `diffusion` pode ser ativado em runtime com `@plugins enable diffusion`
- `/` e `/path` já são tratados como comportamento basal da engine
