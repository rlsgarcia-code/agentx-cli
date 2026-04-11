# agentx-cli

`agentx-cli` é a base de linha de comando do ecossistema AgentX. O repositório hoje já opera com runtime único, engine assimilada do antigo `web-cli`, plugins conectados à engine e um modelo de namespaces com foco operacional.

## Estado Atual

- o runtime de produto é único e vive em `src/agentx_cli/engine/`
- o namespace antigo `app` foi removido
- browser commands agora usam namespace explícito `@web.*`
- plugins usam namespaces explícitos como `@shell.*`, `@diffusion.*` e `@apple.*`
- `@focus` e `@mode` permitem reduzir digitação sem poluir o espaço global
- `/` e `/path` são capacidades basais da engine, com root lógico de sandbox
- `core_shell` é default-on com opt-out
- `diffusion` é opt-in e pode ser ativado pelo próprio CLI
- aliases legados de browser como `@goto` e `@click` foram removidos

## Estrutura

- `src/agentx_cli/engine/`: runtime, shell, browser stack, schemas e integração principal
- `src/agentx_cli/`: entrypoint fino do CLI
- `src/agentx_plugin_sdk/`: contratos, loader e registry de plugins
- `plugins/`: plugins locais/oficiais
- `tests/`: testes do loader, plugins e integração da engine
- `docs/`: documentação do repositório

## Modelo Operacional

Camadas de comando:

- `global commands`: `@help`, `@plugins ...`, `@focus ...`, `@mode ...`, `@config ...`
- `commands namespaced`: `@web.goto`, `@shell.ls`, `@diffusion.models`
- `commands implícitos sob foco`: `goto`, `click`, `ls`, `models`, `generate`

Fluxo de foco:

- `@focus web`
- `@focus shell`
- `@focus web,shell`
- `@focus clear`
- `@mode web`
- `@mode research`
- `@mode image`

Exemplos:

```text
@plugins list
@plugins enable diffusion
@plugins disable core_shell

@web.goto https://example.com
@shell.ls
@diffusion.models

@focus web
goto https://example.com
click "Sign in"

@mode research
search langgraph docs
ls
```

Regras atuais:

- `core_shell` é capability basal, `enabled_by_default`, removível via `@plugins disable core_shell`
- `diffusion` é opt-in e pode ser ligado via `@plugins enable diffusion`
- o espaço global deve permanecer pequeno e estável
- comandos de domínio não devem vazar para o espaço global
- foco é o mecanismo oficial para ergonomia sem perder organização
- `/` usa o sandbox configurado como root lógico, não o `/` do sistema

Migração obrigatória de browser commands:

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

## Uso

### Start Rápido

Setup típico:

```bash
cd /Users/robinsongarcia/projects/agentx-cli
python3 -m pip install -e .
python3 -m playwright install chromium
PYTHONPATH=src python3 -m agentx_cli.cli
```

Ou com `uv`:

```bash
cd /Users/robinsongarcia/projects/agentx-cli
uv sync
uv run playwright install chromium
PYTHONPATH=src uv run python -m agentx_cli.cli
```

Primeiros comandos úteis:

```text
@help
@plugins list
@focus web
@web.goto https://example.com
@shell.ls
/
```

### Slash Files

O `/` é uma superfície core para arquivos e contexto.

Comportamento:

- digitar `/` e usar `Tab` mostra arquivos e diretórios do sandbox atual
- `/arquivo.md` referencia/abre um arquivo dentro do sandbox
- `resuma /README.md` também usa completion inline para paths
- ao enviar um arquivo selecionado, ele vira bloco `[file:... Ntokens]` no contexto

Resolução de root:

- o root lógico do slash vem de `workspace.sandbox_root` em `agentx_cli.toml`
- também pode vir de `.env` com `AGENTX_CLI_SANDBOX_DIR` ou `SANDBOX_DIR`
- o slash navigator não deve escapar desse sandbox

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

## Dependências

A engine usa:

- `langgraph`
- `langchain-openai`
- `playwright`
- `pydantic`
- `prompt_toolkit`

## Documentação

- [docs/README.md](/Users/robinsongarcia/projects/agentx-cli/docs/README.md)
- [docs/ARCHITECTURE.md](/Users/robinsongarcia/projects/agentx-cli/docs/ARCHITECTURE.md)
- [docs/COMMIT_HISTORY.md](/Users/robinsongarcia/projects/agentx-cli/docs/COMMIT_HISTORY.md)
