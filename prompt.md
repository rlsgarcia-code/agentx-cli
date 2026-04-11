# Prompt

## Objective

Este repositório é a base do `agentx-cli`. O objetivo não é mais “portar o web-cli”, porque isso já aconteceu. O estado atual é de assimilação concluída da engine, integração inicial de plugins e reorganização da UX de comandos para escalar sem virar bagunça.

Outro modelo que continuar este trabalho deve partir do princípio de que:

- existe runtime único
- o core do antigo `web-cli` já foi assimilado
- browser é um domínio do `agentx-cli`, não um produto separado
- plugins já fazem parte da engine
- o espaço global de comandos deve permanecer pequeno
- namespaces e focus mode são a estratégia oficial para crescimento

## Current State

O repositório já contém:

- engine principal em `src/agentx_cli/engine/`
- SDK de plugins em `src/agentx_plugin_sdk/`
- plugins locais/oficiais em `plugins/`
- testes de integração da engine em `tests/`

Plugins atuais:

- `core_shell`
- `diffusion`
- `apple_graph`

Estado dos plugins:

- `core_shell`: pronto como capability basal read-only
- `diffusion`: pronto como plugin thin HTTP sobre `unified_diffusion`
- `apple_graph`: ainda esquelético; não tratar como pronto

## Architectural Decisions

### 1. Single Runtime

O runtime paralelo foi removido. O runtime válido de produto é a engine.

Entradas relevantes:

- `agentx_cli.cli`
- `agentx_cli.engine.bootstrap.run_agentx_cli`

### 2. Browser Commands Are Namespaced

Comandos de browser agora usam namespace explícito:

- `@web.goto`
- `@web.search`
- `@web.click`
- `@web.type`
- `@web.press`
- `@web.scroll`
- `@web.back`
- `@web.extract`
- `@web.elements`
- `@web.url`
- `@web.title`

Os aliases legados como `@goto` e `@click` foram removidos. Não reintroduzir isso sem razão muito forte.

### 3. Plugins Must Scale via Namespaces

O crescimento de plugins deve seguir este modelo:

- comandos globais são poucos e estáveis
- comandos de domínio são namespaced
- comandos curtos só aparecem via foco

Namespaces atuais:

- `web`
- `shell`
- `diffusion`
- `apple`

### 4. Focus Mode Is The Ergonomic Layer

O mecanismo oficial para reduzir digitação é:

- `@focus <namespace[,namespace]>`
- `@focus clear`
- `@mode <preset>`

Presets atuais:

- `web`
- `local`
- `research`
- `image`

Comandos implícitos sob foco já funcionam.

Exemplos:

- `@focus web` -> `goto ...`, `click ...`, `search ...`
- `@focus shell` -> `ls`, `cat`, `ps`
- `@mode research` -> `web,shell`
- `@mode image` -> `diffusion,shell`

### 5. Basal Capabilities

As seguintes capacidades são tratadas como basais:

- `/` e `/path` para navegação/attachment
- `core_shell` como plugin default-on

`core_shell` continua removível por opt-out, mas faz parte do baseline esperado do produto.

### 6. Thin Integration Strategy

Para integrações externas maduras, a estratégia adotada é plugin thin.

Caso já implementado:

- `diffusion` fala com a API HTTP do `unified_diffusion`

Princípio:

- o engine externo continua sendo dono da lógica
- o plugin do CLI faz só tradução de request/response, health e UX

Não migrar lógica de negócio pesada para dentro do `agentx-cli` sem necessidade.

## Important Files

Leitura prioritária para outro modelo:

1. `README.md`
2. `docs/ARCHITECTURE.md`
3. `docs/COMMIT_HISTORY.md`
4. `src/agentx_cli/engine/browser_strategy/agentx_browser_strategy.py`
5. `src/agentx_cli/engine/runtime/session.py`
6. `src/agentx_cli/engine/command_executor.py`
7. `src/agentx_plugin_sdk/protocols.py`
8. `plugins/core_shell/plugin.py`
9. `plugins/diffusion/plugin.py`
10. `tests/test_engine_plugin_integration.py`

## Current Git History

Principais commits:

- `a211ee2` scaffold inicial
- `cfaa142` assimilação da engine do antigo `web-cli`
- `34eb3ad` SDK de plugins + plugins iniciais
- `f3c00c0` gerenciamento de plugins na engine
- `0bd820d` namespaces + focus mode + remoção de aliases legados
- `7a0717a` documentação consolidada

## Constraints

Restrições importantes de trabalho:

- não escrever fora de `agentx-cli`
- não reintroduzir runtime paralelo
- não expandir o espaço global de comandos para cada plugin novo
- não tratar `apple_graph` como pronto
- não desfazer a política de namespaces sem alinhamento explícito

## Recommended Next Steps

Próximos passos mais corretos:

1. integrar `apple_graph` no mesmo modelo thin do `diffusion`, quando o serviço estiver maduro
2. melhorar autocomplete/prompt awareness com foco ativo
3. integrar `excel_workspace` respeitando namespaces e foco
4. aprofundar o tratamento de attachments/context blocks na engine quando necessário

## Expected Mental Model

O modelo mental esperado para o produto é:

- `@plugins` gerencia capabilities
- `@focus` escolhe quais domínios estão ativos para comando curto
- `@mode` aplica presets operacionais
- `@namespace.command` é o contrato explícito e estável
- linguagem natural deve respeitar o foco ativo antes de cair no fallback do agent principal

## Testing Baseline

No estado atual, a suíte relevante é:

- `pytest -q`

O repositório foi deixado com testes passando e árvore limpa ao final da última sessão.
