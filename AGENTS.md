# AGENTS

Guia operacional para futuras rodadas de Codex neste repositório.

## Regra Inicial

Antes de implementar qualquer mudança:

1. Leia `docs/README.md`
2. Leia `docs/BACKLOG.md`
3. Se a tarefa tocar interface de linguagem, planning, policy, replay buffer, plugins ou contexto semântico, leia `docs/SSOT_LANGUAGE_INTERFACE.md`
4. Se a tarefa tocar planning, policy, replay buffer, RL Ops ou cockpit, leia `docs/RL_IMPLEMENTATION_GUIDE.md`
5. Se a tarefa tocar testes, planning, RL Ops ou cockpit, leia `docs/TESTING_AND_RL_OPS.md`

Esta ordem deve ser tratada como obrigatória para manter continuidade entre rodadas.

## Estado Atual Relevante

- O runtime principal do projeto é o `agentx-cli` com engine, planning, plugins e RL Ops cockpit.
- O cockpit web já existe e está operacional em `src/agentx_cli/rl_ops/`.
- A malha de testes já está segmentada por grupos via `scripts/test_matrix.py`.
- Existe uma suíte inicial de jornadas ponta a ponta em `tests/test_cli_journeys.py`.

## Como Rodar

CLI principal:

```bash
cd /Users/robinsongarcia/projects/agentx-cli
uv run agentx
```

Cockpit RL Ops:

```bash
cd /Users/robinsongarcia/projects/agentx-cli
uv run agentx-rl-ops --port 8787
```

Runner de testes:

```bash
cd /Users/robinsongarcia/projects/agentx-cli
uv run python scripts/test_matrix.py --group core
uv run python scripts/test_matrix.py --group plugins
uv run python scripts/test_matrix.py --group journeys
```

## Onde Estão As Informações

- Arquitetura geral: `docs/ARCHITECTURE.md`
- Backlog de trabalho: `docs/BACKLOG.md`
- Visão da suíte de testes e integração com o dashboard: `docs/TESTING_AND_RL_OPS.md`
- Proposta do cockpit: `docs/PROPOSAL_RL_OPS_COCKPIT.md`

## Testes

Os testes estão organizados em três camadas principais:

- `core`: loader, engine, planning, runtime, RL Ops
- `plugins`: comportamento dos plugins
- `journeys`: cenários ponta a ponta orientados à interação real

O runner oficial é:

- `scripts/test_matrix.py`

## RL Ops Cockpit

O cockpit já permite:

- observar planning, replay, episodes, runs e datasets
- disparar `curate`, `build`, `format`
- disparar e filtrar test runs
- inspecionar logs e resultados de teste
- limpar o buffer de planning em desenvolvimento

## Diretriz De Continuidade

Se a rodada atual envolver expansão de comportamento:

- atualizar o backlog
- atualizar `docs/TESTING_AND_RL_OPS.md` se tocar testes/cockpit
- manter `AGENTS.md` alinhado se o fluxo operacional mudar
