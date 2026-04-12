# Server Plugin

Plugin nativo do `agentx-cli` para administrar um servidor Linux remoto com 3 camadas de uso:

- `server`: interface high level orientada a tarefas de administração do host
- `streaming`: interface high level orientada ao stack de streaming
- `linux`: interface low level, mais próxima dos comandos e subsistemas do Linux

Ajuda rápida dentro do CLI:

- `@server.help`
- `@streaming.help`
- `@linux.help`

## Contexto Do Plugin Na Interface De Linguagem

O `server` hoje participa fortemente da UX do terminal, mas participa pouco do prompt do agente de linguagem.

Hoje este plugin envia contexto para a interface por estes caminhos:

- `prompt_suggestions()`: alimenta autocomplete e exemplos no terminal
- `prompt_tips()`: alimenta os comentários curtos mostrados ao lado dos comandos
- `help_sections()`: entra no `@help`
- `focus_commands_for_namespace()`: controla aliases curtos válidos em `@focus server`, `@focus streaming` e `@focus linux`
- `execute_command()`: executa comandos explícitos ou implícitos quando o namespace está em foco

Hoje este plugin não injeta automaticamente no prompt do LLM:

- `context_blocks()`
- `tool_specs()`
- `command_specs()`
- configuração ativa do plugin

Consequência prática:

- `@server.overview`, `@streaming.health` e `@linux.net.summary` ficam bem descobríveis no terminal
- mas uma frase livre como “diagnostique o servidor” não é roteada automaticamente para o plugin só por ele estar ativo
- para isso acontecer hoje, o plugin precisaria implementar `handle_natural_language()`

Avaliação:

- para uso orientado a comando, o desenho atual é bom
- para grounding semântico do plugin na camada de linguagem, o desenho atual ainda é fraco

## Configuração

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
rollback_command = "cd /opt/apps/robflix && ./rollback.sh"
```

## Server

`@server.overview`
Comentário: resumo operacional do host, juntando saúde, rede e serviço principal.
Exemplo: `@server.overview`

`@server.health`
Comentário: diagnóstico geral do host, incluindo falhas e erros recentes.
Exemplo: `@server.health --lines 100`

`@server.access`
Comentário: mostra por onde o servidor está acessível agora.
Exemplo: `@server.access`

`@server.activity`
Comentário: responde quem está consumindo CPU/memória e quais portas estão abertas.
Exemplo: `@server.activity --limit 8`

`@server.storage`
Comentário: estado de disco do host.
Exemplo: `@server.storage`

`@server.services`
Comentário: visão resumida dos serviços importantes, com foco no streaming.
Exemplo: `@server.services`

`@server.logs`
Comentário: erros recentes do host no journal.
Exemplo: `@server.logs --lines 80`

`@server.inspect`
Comentário: inspeção segura de arquivo ou diretório remoto.
Exemplo: `@server.inspect /etc/os-release`
Exemplo: `@server.inspect /var/log/syslog --lines 80`
Exemplo: `@server.inspect /etc/systemd/system/ --list`

`@server.check`
Comentário: validações operacionais do host.
Exemplo: `@server.check dns`
Exemplo: `@server.check internet --count 2`
Exemplo: `@server.check url https://example.com`
Exemplo: `@server.check port 443`
Exemplo: `@server.check ping 1.1.1.1`

`@server.backup`
Comentário: cria backup remoto com semântica de tarefa.
Guardrail: exige `--confirm`.
Exemplo: `@server.backup /opt/apps/robflix/docker-compose.yml --confirm`

`@server.connect`
Comentário: mostra a disponibilidade de acesso ao host.
Exemplo: `@server.connect`

`@server.run`
Comentário: escape hatch quando a interface high level não basta.
Exemplo: `@server.run --cmd "uname -a && uptime"`
Exemplo: `@server.run --sudo --cmd "systemctl list-units --failed"`

## Streaming

`@streaming.overview`
Comentário: resumo operacional do stack de streaming.
Exemplo: `@streaming.overview`

`@streaming.health`
Comentário: health funcional do app.
Exemplo: `@streaming.health`

`@streaming.runtime`
Comentário: estado de service e containers do stack.
Exemplo: `@streaming.runtime`

`@streaming.logs`
Comentário: logs principais do streaming.
Exemplo: `@streaming.logs --lines 120`

`@streaming.config`
Comentário: visão da configuração relevante do streaming.
Exemplo: `@streaming.config`

`@streaming.compare`
Comentário: diff entre configuração local e remota.
Exemplo: `@streaming.compare`

`@streaming.publish`
Comentário: publica uma nova versão do stack usando o deploy remoto configurado.
Guardrail: exige `--confirm`.
Exemplo: `@streaming.publish --confirm`

`@streaming.recover`
Comentário: recupera o stack usando o rollback remoto configurado.
Guardrail: exige `--confirm`.
Exemplo: `@streaming.recover --confirm`

`@streaming.release`
Comentário: mostra o retrato do release atual.
Exemplo: `@streaming.release`

`@streaming.restart`
Comentário: reinicia o serviço principal do streaming.
Exemplo: `@streaming.restart`

## Linux

`@linux.help`
Comentário: ajuda da camada low level.
Exemplo: `@linux.help`

`@linux.net.summary`
Comentário: visão low level de interfaces, rotas e DNS.
Exemplo: `@linux.net.summary`

`@linux.net.routes`
Comentário: mostra só a tabela de roteamento.
Exemplo: `@linux.net.routes`

`@linux.net.dns`
Comentário: mostra só o DNS efetivo do host.
Exemplo: `@linux.net.dns`

`@linux.net.ping`
Comentário: reachability remoto via ping.
Exemplo: `@linux.net.ping 1.1.1.1 --count 2`

`@linux.net.curl`
Comentário: health HTTP/HTTPS remoto via curl.
Exemplo: `@linux.net.curl https://example.com`

`@linux.proc.top`
Comentário: processos com maior uso de CPU e memória.
Exemplo: `@linux.proc.top --limit 8`

`@linux.ports`
Comentário: sockets em escuta, com filtros por porta e processo.
Exemplo: `@linux.ports --port 443`

`@linux.fs.ls`
Comentário: lista um diretório remoto.
Exemplo: `@linux.fs.ls /etc/systemd/system`

`@linux.fs.read`
Comentário: lê um arquivo remoto.
Exemplo: `@linux.fs.read /etc/os-release`

`@linux.fs.stat`
Comentário: mostra metadados de um path remoto.
Exemplo: `@linux.fs.stat /opt/apps/robflix/docker-compose.yml`

`@linux.fs.tail`
Comentário: tail de arquivo remoto para diagnóstico.
Exemplo: `@linux.fs.tail /var/log/syslog --lines 60`

`@linux.fs.df`
Comentário: uso de disco dos mountpoints principais.
Exemplo: `@linux.fs.df`

`@linux.fs.find`
Comentário: busca arquivos remotos por nome.
Exemplo: `@linux.fs.find /etc '*.service'`

`@linux.fs.backup`
Comentário: cria backup remoto com timestamp.
Guardrail: exige `--confirm`.
Exemplo: `@linux.fs.backup /opt/apps/robflix/docker-compose.yml --confirm`

`@linux.systemd.failed`
Comentário: units falhadas no host remoto.
Exemplo: `@linux.systemd.failed`

`@linux.systemd.logs-errors`
Comentário: erros do journal do boot atual.
Exemplo: `@linux.systemd.logs-errors --lines 100`

`@linux.systemctl`
Comentário: operação genérica sobre units remotas.
Exemplo: `@linux.systemctl status ssh`

`@linux.ssh`
Comentário: shell remoto raw.
Exemplo: `@linux.ssh --cmd "uname -a && uptime"`

## Foco

Você pode usar:

- `@focus server`
- `@focus streaming`
- `@focus linux`

Depois disso, os comandos abaixo podem ser usados sem prefixo.

Com `@focus server`:

- `help`
- `overview`
- `health`
- `access`
- `activity`
- `storage`
- `services`
- `logs`
- `inspect`
- `check`
- `backup`
- `connect`
- `run`

Com `@focus streaming`:

- `help`
- `overview`
- `health`
- `logs`
- `runtime`
- `config`
- `compare`
- `publish`
- `recover`
- `release`
- `restart`

Com `@focus linux`:

- `help`
- `network`
- `host-summary`
- `net-summary`
- `net-routes`
- `net-dns`
- `net-ping`
- `net-curl`
- `proc-top`
- `ports`
- `fs.ls`
- `fs.read`
- `fs.stat`
- `fs.tail`
- `fs.df`
- `fs.find`
- `fs.backup`
- `systemd.failed`
- `systemd.logs-errors`
- `systemctl`
- `ssh`
