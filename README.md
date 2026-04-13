# agentx-cli

`agentx-cli` é a base de linha de comando do ecossistema AgentX. O repositório hoje já opera com runtime único, engine assimilada do antigo `web-cli`, plugins conectados à engine e um modelo de namespaces com foco operacional.

## Estado Atual

- o runtime de produto é único e vive em `src/agentx_cli/engine/`
- o namespace antigo `app` foi removido
- browser commands agora usam namespace explícito `@web.*`
- plugins usam namespaces explícitos como `@shell.*`, `@diffusion.*`, `@apple.*` e `@server.*`
- `@focus` e `@mode` permitem reduzir digitação sem poluir o espaço global
- `/` e `/path` são capacidades basais da engine, com root lógico de sandbox
- `core_shell` é default-on com opt-out
- `diffusion` é opt-in e pode ser ativado pelo próprio CLI
- `server` é opt-in e expõe também o namespace secundário `streaming`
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
- `commands namespaced`: `@web.goto`, `@shell.ls`, `@diffusion.models`, `@server.status`
- `commands implícitos sob foco`: `goto`, `click`, `ls`, `models`, `generate`, `status`

Fluxo de foco:

- `@focus web`
- `@focus shell`
- `@focus streaming`
- `@focus web,shell`
- `@focus clear`
- `@mode web`
- `@mode research`
- `@mode image`

Exemplos:

```text
@plugins list
@plugins enable diffusion
@plugins enable server
@plugins disable core_shell

@web.goto https://example.com
@shell.ls
@diffusion.models
@server.help
@server.overview
@server.health
@server.access
@server.activity --limit 5
@server.inspect /etc/os-release
@server.check dns
@server.check url https://example.com
@streaming.overview
@streaming.health
@streaming.publish --confirm
@use streaming compare com o remoto e me diga se esta pronto para publicar
@next
@next 2
@plan accept
@plan reject
@plan stats
@plan export /tmp/planner_export.jsonl
@plan export /tmp/planner_export.jsonl diverse 128
@plan curate /tmp/planner_datasets
@plan curate /tmp/planner_datasets diverse 256
@plan build /tmp/planner_datasets /tmp/planner_training
@plan build /tmp/planner_datasets /tmp/planner_training diverse ratio 0.2 latest 3
@plan format /tmp/planner_training /tmp/planner_targets
@plan format /tmp/planner_training /tmp/planner_targets next_step accept_reject action_ranking
@linux.net.summary
@linux.fs.read /etc/os-release

@focus web
goto https://example.com
click "Sign in"

@focus server
overview
health
inspect /etc/os-release
check port 443

@focus streaming
overview
health
runtime
compare
publish --confirm
help
logs --lines 40

@focus linux
net-summary
fs.read /etc/os-release
systemd.failed

@mode research
search langgraph docs
ls
```

Regras atuais:

- `core_shell` é capability basal, `enabled_by_default`, removível via `@plugins disable core_shell`
- `diffusion` é opt-in e pode ser ligado via `@plugins enable diffusion`
- `server` é opt-in e pode ser ligado via `@plugins enable server`
- um plugin pode expor namespaces secundários focáveis, como `streaming` e `linux` dentro do plugin `server`
- `@use <namespace> ...` e `@with <namespace> ...` fazem override de roteamento por uma rodada, sem alterar `focus` nem `mode`
- `@next` mostra o próximo passo sugerido atual; `@next 2` ou `@next 3` expandem a lista curta de sugestões recentes
- `@plan accept` e `@plan reject` registram feedback explícito do usuário sobre o passo/plano sugerido
- `@plan stats` mostra um resumo do backlog do planner, incluindo buckets e distribuição de feedback
- `@plan export <arquivo.jsonl>` exporta o replay buffer para JSONL; você pode passar `diverse` e um limite opcional para montar batches de treino
- `@plan curate <diretorio>` gera um bundle versionado de dataset com `manifest.json` e `train.jsonl`, pronto para pipeline offline
- `@plan build <bundles_dir> <output_dir>` consome bundles curados e gera um corpus final versionado com `train.jsonl`, `validation.jsonl` e `manifest.json`
- `@plan format <corpus_dir> <output_dir>` gera formatos-alvo explícitos para treino barato, incluindo `next_step`, `accept_reject` e `action_ranking`
- o espaço global deve permanecer pequeno e estável
- comandos de domínio não devem vazar para o espaço global
- foco é o mecanismo oficial para ergonomia sem perder organização
- `@mode` agora também carrega pesos internos por namespace, usados pelo planner para priorização sem esconder os outros namespaces em foco
- o core mantém um engine interno de planning e replay logging para linguagem natural, direct use e execução de plugins
- o planner registra separadamente planning, execução e feedback em SQLite, mantém a tabela legado de replay para compatibilidade e materializa um `replay_buffer` pronto para consumo por treino/policy
- o `replay_buffer` classifica amostras em buckets como `explicit_accept`, `explicit_reject`, `failure`, `drift` e `positive_follow`, e já suporta sampling por prioridade ou sampling diversificado
- respostas em linguagem natural podem trazer um bloco discreto de `Próximo passo sugerido:` quando o planner encontra um passo claro e de alto valor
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
@plugins enable server
@focus web
@web.goto https://example.com
@shell.ls
/
```

Exemplo de configuração do plugin `server`:

```toml
[plugins.server]
user = "alien"
hosts = ["192.168.0.110", "10.10.10.2", "169.254.54.16"]

[plugins.server.network]
wifi_hint_ip = "192.168.0.110"
ethernet_hint_ip = "10.10.10.2"
thunderbolt_hint_ip = "169.254.54.16"

[plugins.server.streaming]
service = "robflix"
local_path = "/tmp/robflix"
remote_path = "/opt/apps/robflix"
data_root = "/srv/robflix"
log_lines = 80
health_url = "http://127.0.0.1:9999/health"
deploy_command = "cd /opt/apps/robflix && ./deploy.sh"
```

Guia do plugin com comentários e exemplos:

- [plugins/server/README.md](/Users/robinsongarcia/projects/agentx-cli/plugins/server/README.md)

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

### RL Ops Cockpit

O repositório agora inclui um cockpit web mínimo, mas já operacional, para observar e acionar o pipeline de planning/RL offline.

Start rápido:

```bash
cd /Users/robinsongarcia/projects/agentx-cli
PYTHONPATH=src python -m agentx_cli.rl_ops.server --port 8787
```

Se o projeto estiver instalado em modo editável, o entrypoint também funciona:

```bash
cd /Users/robinsongarcia/projects/agentx-cli
agentx-rl-ops --port 8787
```

Configuração útil:

- `--db-path /caminho/planning.sqlite3`
- `--scan-roots /tmp,/Users/robinsongarcia/projects/agentx-cli`

O cockpit expõe:

- `Dashboard`
- `Ingestão`
- `Replay Buffer`
- `Episodes`
- `Tests`
- `Planning Runs`
- `Datasets`
- `Avaliação`
- `Admin`

E lê:

- SQLite do planner
- bundles curados
- corpora versionados
- targets formatados

Também executa, via interface web, os jobs principais do pipeline:

- `curate` para gerar bundles
- `build` para gerar corpora
- `format` para gerar target datasets
- `tests` para executar a malha de testes por grupos

Por padrão, os jobs disparados pelo cockpit escrevem em:

- `/Users/robinsongarcia/projects/agentx-cli/.agentx-rl-ops`

Esse root pode ser alterado por:

- `AGENTX_RL_OPS_ARTIFACT_ROOT=/caminho/desejado`

### Test Runner

O repositório agora inclui um runner versionado para a malha de testes:

```bash
cd /Users/robinsongarcia/projects/agentx-cli
uv run python scripts/test_matrix.py --group core
uv run python scripts/test_matrix.py --group plugins
uv run python scripts/test_matrix.py --group journeys
uv run python scripts/test_matrix.py --group rl-ops
```

Grupos disponíveis:

- `core`
- `plugins`
- `server-plugin`
- `diffusion-plugin`
- `planning`
- `journeys`
- `rl-ops`
- `all`

Filtros úteis:

- `--keyword "focus or use"`
- `--junitxml /tmp/agentx-tests.xml`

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
