# Backlog

Backlog ativo do `agentx-cli`. Este arquivo deve ser lido no começo de cada nova rodada.

## Como Ler

- `Now`: trabalho prioritário imediato
- `Next`: próximo lote lógico
- `Later`: ideias importantes, mas não bloqueantes

## Now

- Expandir a suíte `journeys` com cenários multi-turn mais longos.
- Cobrir no cockpit uma visão comparativa entre grupos de teste.
- Adicionar métricas históricas simples para test runs no dashboard.
- Refinar a noção de episódio para diferenciar sessões abertas vs encerradas com mais precisão.

## Next

- Adicionar mais jornadas cruzando `server -> streaming -> linux` na mesma conversa.
- Criar cenários de regressão para mudança de intenção dentro da mesma sessão.
- Expandir o runner para suportar presets de smoke vs full.
- Adicionar export simples dos resultados de teste do cockpit.
- Criar avaliação básica de regressão entre corpora/targets no cockpit.

## Later

- Treinar e integrar uma policy barata real para substituir parte da heurística atual.
- Adicionar avaliação teacher vs student no cockpit.
- Expandir o cockpit para comparação entre runs, corpora e target datasets.
- Adicionar persistência mais estruturada de test runs se o volume crescer além de manifests locais.

## Concluído Recentemente

- Cockpit web mínimo e operacional para RL Ops.
- Jobs web para `curate`, `build`, `format`.
- Visões de `Replay Buffer`, `Runs`, `Episodes`, `Datasets`, `Admin`.
- Reset do buffer de planning no cockpit.
- Runner de testes por grupos em `scripts/test_matrix.py`.
- Partida e monitoramento de testes no dashboard e na view `Tests`.
- Primeira suíte de jornadas ponta a ponta em `tests/test_cli_journeys.py`.
