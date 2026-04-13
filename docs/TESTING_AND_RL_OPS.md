# Testing And RL Ops

Visão operacional da suíte de testes e da integração dela com o RL Ops cockpit.

## Objetivo

Cobrir o sistema do nível mais alto de interação até o mais baixo:

1. linguagem natural
2. roteamento por foco, modo e override
3. comandos namespaced
4. engine de planning
5. plugins
6. scripts low level
7. pipeline offline
8. cockpit web

## Estrutura Atual Da Suíte

### Core

Arquivos principais:

- `tests/test_plugin_loader.py`
- `tests/test_engine_plugin_integration.py`
- `tests/test_planning_engine.py`
- `tests/test_terminal_slash_completion.py`
- `tests/test_rl_ops.py`

Cobrem:

- loader e config
- engine e foco/modo
- planning, replay e pipeline offline
- runtime terminal
- cockpit RL Ops

### Plugins

Arquivos principais:

- `tests/test_server_plugin.py`
- `tests/test_diffusion_plugin.py`

Cobrem:

- contrato do plugin
- roteamento
- semântica high level
- guardrails
- mapping para scripts low level

### Journeys

Arquivo principal:

- `tests/test_cli_journeys.py`

Cobertura atual:

- diagnóstico de host por linguagem natural
- override por rodada com `@use streaming`
- guardrail de `publish --confirm`
- foco `streaming` com comando implícito
- debug `linux` refletido em `runs` e `episodes`

## Runner Oficial

Arquivo:

- `scripts/test_matrix.py`

Uso com `uv`:

```bash
cd /Users/robinsongarcia/projects/agentx-cli
uv run python scripts/test_matrix.py --group core
uv run python scripts/test_matrix.py --group plugins
uv run python scripts/test_matrix.py --group journeys
uv run python scripts/test_matrix.py --group rl-ops
uv run python scripts/test_matrix.py --group all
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

Filtros:

```bash
uv run python scripts/test_matrix.py --group core --keyword "focus or use"
```

## Integração Com O Cockpit

O cockpit já possui uma feature dedicada para testes.

### Onde

Arquivos:

- `src/agentx_cli/rl_ops/server.py`
- `src/agentx_cli/rl_ops/data.py`
- `src/agentx_cli/rl_ops/static/app.js`

### O Que Já Faz

- dispara test runs a partir da interface web
- filtra por grupo, status e query
- mostra resultados no dashboard
- possui view dedicada `Tests`
- abre detalhes de cada run com:
  - comando executado
  - status
  - sumário do JUnit
  - tail do log

### Persistência

Os test runs ficam versionados em:

- `.agentx-rl-ops/test_runs/<run_id>/`

Arquivos típicos:

- `manifest.json`
- `junit.xml`
- `stdout.log`

## Relação Entre Testes E Dashboard

O dashboard agora funciona também como ponto de partida e monitoramento:

- console rápido para iniciar testes
- filtros rápidos no quadro de últimos test runs
- links para detalhe no inspector

Para análise mais profunda:

- use a view `Tests`

## Próximos Passos Recomendados

- expandir `journeys` com sessões multi-turn mais longas
- adicionar comparação entre grupos/runs no cockpit
- adicionar gráficos simples de pass/fail por grupo ao longo do tempo
- eventualmente promover smoke/full suites como presets explícitos no runner
