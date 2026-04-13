from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from agentx_plugin_sdk.models import (
    PluginCommandSpec,
    PluginConfig,
    PluginExecutionRequest,
    PluginHealthStatus,
    PluginRenderResult,
    PluginToolSpec,
    PluginUsageContextRequest,
)


@dataclass
class ServerPlugin:
    id: str = "server"
    name: str = "Server Plugin"
    version: str = "0.1.0"
    user: str = "alien"
    port: int = 22
    connect_timeout: int = 3
    strict_host_key: str = "accept-new"
    hosts: list[str] = field(default_factory=lambda: ["192.168.0.110", "10.10.10.2", "169.254.54.16"])
    wifi_hint_ip: str = "192.168.0.110"
    ethernet_hint_ip: str = "10.10.10.2"
    thunderbolt_hint_ip: str = "169.254.54.16"
    systemctl_log_lines: int = 120
    streaming_service: str = "robflix"
    streaming_local_path: str = "/tmp/robflix"
    streaming_remote_path: str = "/opt/apps/robflix"
    streaming_data_root: str = "/srv/robflix"
    streaming_log_lines: int = 80
    streaming_health_url: str = ""
    streaming_deploy_command: str = ""
    streaming_rollback_command: str = ""

    def namespace(self) -> str:
        return "server"

    def namespaces(self) -> list[str]:
        return ["streaming", "linux"]

    def focus_commands(self) -> list[str]:
        return self.focus_commands_for_namespace("server")

    def focus_commands_for_namespace(self, namespace: str | None) -> list[str]:
        if namespace == "streaming":
            return [
                "help",
                "overview",
                "health",
                "logs",
                "runtime",
                "config",
                "compare",
                "publish",
                "recover",
                "release",
                "restart",
                "status",
                "show",
                "diagnose",
                "compose-ps",
                "compose-logs",
                "compose-pull",
                "compose-up",
                "config-diff",
                "deploy",
                "rollback",
            ]
        if namespace == "linux":
            return [
                "help",
                "network",
                "host-summary",
                "net-summary",
                "net-routes",
                "net-dns",
                "net-ping",
                "net-curl",
                "proc-top",
                "ports",
                "fs.ls",
                "fs.read",
                "fs.stat",
                "fs.tail",
                "fs.df",
                "fs.find",
                "fs.backup",
                "systemd.failed",
                "systemd.logs-errors",
                "systemctl",
                "ssh",
            ]
        return ["help", "overview", "health", "access", "activity", "storage", "services", "logs", "inspect", "check", "backup", "connect", "run", "status"]

    def configure(self, config: PluginConfig) -> None:
        values = config.values
        network = self._dict_value(values, "network")
        streaming = self._dict_value(values, "streaming")

        self.user = str(values.get("user", self.user))
        self.port = int(values.get("port", self.port))
        self.connect_timeout = int(values.get("connect_timeout", self.connect_timeout))
        self.strict_host_key = str(values.get("strict_host_key", self.strict_host_key))
        self.hosts = self._coerce_hosts(values.get("hosts", self.hosts))
        self.systemctl_log_lines = int(values.get("systemctl_log_lines", self.systemctl_log_lines))
        self.wifi_hint_ip = str(network.get("wifi_hint_ip", values.get("wifi_hint_ip", self.wifi_hint_ip)))
        self.ethernet_hint_ip = str(network.get("ethernet_hint_ip", values.get("ethernet_hint_ip", self.ethernet_hint_ip)))
        self.thunderbolt_hint_ip = str(network.get("thunderbolt_hint_ip", values.get("thunderbolt_hint_ip", self.thunderbolt_hint_ip)))
        self.streaming_service = str(streaming.get("service", values.get("streaming_service", self.streaming_service)))
        self.streaming_local_path = str(streaming.get("local_path", values.get("streaming_local_path", self.streaming_local_path)))
        self.streaming_remote_path = str(streaming.get("remote_path", values.get("streaming_remote_path", self.streaming_remote_path)))
        self.streaming_data_root = str(streaming.get("data_root", values.get("streaming_data_root", self.streaming_data_root)))
        self.streaming_log_lines = int(streaming.get("log_lines", values.get("streaming_log_lines", self.streaming_log_lines)))
        self.streaming_health_url = str(streaming.get("health_url", values.get("streaming_health_url", self.streaming_health_url)))
        self.streaming_deploy_command = str(streaming.get("deploy_command", values.get("streaming_deploy_command", self.streaming_deploy_command)))
        self.streaming_rollback_command = str(streaming.get("rollback_command", values.get("streaming_rollback_command", self.streaming_rollback_command)))

    def strategy_targets(self) -> list[str]:
        return ["agentx"]

    def prompt_suggestions(self) -> list[str]:
        return [
            "@server.help",
            "@server.overview",
            "@server.health",
            "@server.access",
            "@server.activity",
            "@server.storage",
            "@server.services",
            "@server.logs",
            "@server.inspect /etc/os-release",
            "@server.inspect /var/log/syslog --lines 50",
            "@server.check dns",
            "@server.check port 443",
            "@server.check url https://example.com",
            "@server.backup /opt/apps/robflix/docker-compose.yml --confirm",
            '@server.run --cmd "uname -a && uptime"',
            "@streaming.help",
            "@streaming.overview",
            "@streaming.health",
            "@streaming.runtime",
            "@streaming.logs --lines 80",
            "@streaming.compare",
            "@streaming.publish --confirm",
            "@streaming.recover --confirm",
            "@linux.help",
            "@linux.net.summary",
            "@linux.fs.read /etc/os-release",
            "@linux.systemd.failed",
        ]

    def prompt_tips(self) -> dict[str, str]:
        tips = {
            "@server.help": "Mostra um resumo guiado dos comandos do plugin server e aponta para o README local.",
            "@server.overview": "Resume o estado operacional do host: saude, rede e servicos criticos.",
            "@server.health": "Faz um diagnostico geral do host, incluindo falhas e erros recentes.",
            "@server.access": "Explica por onde o servidor esta acessivel: interfaces, rotas e DNS.",
            "@server.activity": "Mostra quem esta consumindo recurso e quais portas estao abertas.",
            "@server.storage": "Resume o uso de disco do host remoto.",
            "@server.services": "Resume o estado dos servicos mais importantes, com foco no streaming.",
            "@server.logs": "Mostra erros recentes do host no journal.",
            "@server.inspect": "Inspeciona um arquivo ou diretorio remoto com leitura segura.",
            "@server.check": "Valida conectividade, DNS, porta ou URL a partir do host remoto.",
            "@server.backup": "Cria um backup remoto com timestamp, exigindo confirmacao.",
            "@server.connect": "Mostra como chegar ao host e qual rota de acesso esta disponivel.",
            "@server.run": "Executa um comando remoto arbitrario quando a interface high level nao basta.",
            "@server.status": "Roda um check leve: interfaces principais e status do servico de streaming.",
            "@streaming.help": "Mostra um resumo guiado do subpackage de streaming e aponta para o README local.",
            "@streaming.overview": "Resume saude, runtime e disponibilidade do stack de streaming.",
            "@streaming.status": "Mostra o status do servico principal de streaming.",
            "@streaming.logs": "Mostra logs recentes do servico principal de streaming.",
            "@streaming.runtime": "Mostra service e containers do streaming em tempo de execucao.",
            "@streaming.config": "Resume a configuracao relevante do streaming.",
            "@streaming.compare": "Compara a configuracao local e remota do streaming.",
            "@streaming.show": "Mostra propriedades atuais do unit do streaming.",
            "@streaming.health": "Checa systemd, compose e um endpoint HTTP de health se configurado.",
            "@streaming.compose.ps": "Mostra o estado do docker compose do stack de streaming.",
            "@streaming.compose.logs": "Mostra logs recentes do docker compose do stack de streaming.",
            "@streaming.compose.pull": "Executa docker compose pull no stack remoto, exigindo confirmacao.",
            "@streaming.compose.up": "Executa docker compose up -d no stack remoto, exigindo confirmacao.",
            "@streaming.config.diff": "Compara arquivos-chave locais e remotos do stack de streaming.",
            "@streaming.publish": "Publica uma nova versao do streaming usando o deploy remoto configurado.",
            "@streaming.deploy": "Executa um comando remoto de deploy configurado, exigindo confirmacao explicita.",
            "@streaming.recover": "Executa a recuperacao do streaming usando o rollback remoto configurado.",
            "@streaming.rollback": "Executa um comando remoto de rollback configurado, exigindo confirmacao explicita.",
            "@streaming.release": "Mostra um retrato do que esta rodando agora no stack de streaming.",
            "@streaming.diagnose": "Coleta status, logs, compose, uso de disco e fingerprints do app de streaming.",
            "@streaming.restart": "Reinicia o servico principal do streaming.",
            "@linux.help": "Mostra a ajuda da camada low level para rede, filesystem, systemd e shell.",
            "@linux.network": "Mostra apenas wifi, ethernet ponto a ponto e thunderbolt/link-local.",
            "@linux.host.summary": "Resume saude do host remoto: boot, carga, memoria, disco e failed units.",
            "@linux.net.summary": "Mostra interfaces principais, rotas e DNS efetivo do host.",
            "@linux.net.routes": "Mostra apenas a tabela de roteamento do host.",
            "@linux.net.dns": "Mostra apenas o resolvedor DNS efetivo do host.",
            "@linux.net.ping": "Executa ping remoto para validar reachability basico.",
            "@linux.net.curl": "Executa curl remoto para validar endpoint HTTP/HTTPS.",
            "@linux.proc.top": "Lista processos que mais consomem CPU e memoria.",
            "@linux.ports": "Mostra portas TCP/UDP em escuta no host remoto.",
            "@linux.fs.ls": "Lista diretorios e arquivos do path remoto informado.",
            "@linux.fs.read": "Le um arquivo remoto de forma segura.",
            "@linux.fs.stat": "Mostra metadados de um path remoto.",
            "@linux.fs.tail": "Mostra as ultimas linhas de um arquivo remoto.",
            "@linux.fs.df": "Mostra uso de disco nos principais mountpoints.",
            "@linux.fs.find": "Busca arquivos remotos por nome usando find.",
            "@linux.fs.backup": "Cria uma copia com timestamp de um path remoto, exigindo confirmacao.",
            "@linux.systemd.failed": "Lista units falhadas no host remoto.",
            "@linux.systemd.logs-errors": "Mostra erros recentes do boot atual no journal.",
            "@linux.systemctl": "Opera systemd remotamente no host configurado.",
            "@linux.ssh": "Executa shell remoto via SSH como escape hatch low level.",
        }
        for key, value in list(tips.items()):
            if key.startswith("@streaming."):
                tips[f"@server.{key[1:]}"] = value
            if key.count(".") >= 2:
                namespace, rest = key[1:].split(".", 1)
                tips[f"@{namespace}.{rest.replace('.', '-')}"] = value
        tips["@server.network"] = tips["@linux.network"]
        tips["@server.host.summary"] = tips["@linux.host.summary"]
        tips["@server.net.summary"] = tips["@linux.net.summary"]
        tips["@server.net.routes"] = tips["@linux.net.routes"]
        tips["@server.net.dns"] = tips["@linux.net.dns"]
        tips["@server.net.ping"] = tips["@linux.net.ping"]
        tips["@server.net.curl"] = tips["@linux.net.curl"]
        tips["@server.proc.top"] = tips["@linux.proc.top"]
        tips["@server.ports"] = tips["@linux.ports"]
        tips["@server.fs.ls"] = tips["@linux.fs.ls"]
        tips["@server.fs.read"] = tips["@linux.fs.read"]
        tips["@server.fs.stat"] = tips["@linux.fs.stat"]
        tips["@server.fs.tail"] = tips["@linux.fs.tail"]
        tips["@server.fs.df"] = tips["@linux.fs.df"]
        tips["@server.fs.find"] = tips["@linux.fs.find"]
        tips["@server.fs.backup"] = tips["@linux.fs.backup"]
        tips["@server.systemd.failed"] = tips["@linux.systemd.failed"]
        tips["@server.systemd.logs-errors"] = tips["@linux.systemd.logs-errors"]
        tips["@server.systemctl"] = tips["@linux.systemctl"]
        tips["@server.ssh"] = tips["@linux.ssh"]
        return tips

    def help_sections(self) -> list[str]:
        return [
            "@server.help: ajuda guiada do plugin server.",
            f"  Guia completo: {Path(__file__).with_name('README.md').resolve()}",
            "@server.overview [--host <ip>]: resumo operacional do host.",
            "  Exemplo: @server.overview",
            "@server.health [--host <ip>] [--lines <n>]: diagnostico geral do host.",
            "  Exemplo: @server.health --lines 100",
            "@server.access [--host <ip>]: mostra interfaces, rotas e DNS do host.",
            "  Exemplo: @server.access",
            "@server.activity [--host <ip>] [--limit <n>]: processos mais quentes e portas abertas.",
            "  Exemplo: @server.activity --limit 8",
            "@server.storage [--host <ip>]: estado de disco do host.",
            "  Exemplo: @server.storage",
            "@server.services [--host <ip>] [--lines <n>]: visao resumida de servicos importantes.",
            "  Exemplo: @server.services",
            "@server.logs [--host <ip>] [--lines <n>]: erros recentes do host no journal.",
            "  Exemplo: @server.logs --lines 80",
            "@server.inspect <path> [--host <ip>] [--lines <n>] [--list]: inspeciona arquivo ou diretorio remoto.",
            "  Exemplo: @server.inspect /etc/os-release",
            "  Exemplo: @server.inspect /var/log/syslog --lines 80",
            "@server.check dns | internet | url <url> | port <n> | ping <host>: validacoes operacionais do host.",
            "  Exemplo: @server.check dns",
            "  Exemplo: @server.check url https://example.com",
            "@server.backup <path> [--host <ip>] --confirm: cria backup remoto com semantica de tarefa.",
            "  Exemplo: @server.backup /opt/apps/robflix/docker-compose.yml --confirm",
            "@server.connect [--host <ip>]: mostra como o host esta acessivel neste momento.",
            "  Exemplo: @server.connect",
            '@server.run --cmd "..." [--host <ip>] [--sudo]: shell remoto de escape hatch.',
            '  Exemplo: @server.run --cmd "uname -a && uptime"',
            "@streaming.help: ajuda guiada do subpackage de streaming.",
            "@streaming.overview [--host <ip>]: estado geral do stack de streaming.",
            "  Exemplo: @streaming.overview",
            "@streaming.health [--host <ip>]: health funcional do app.",
            "  Exemplo: @streaming.health",
            "@streaming.runtime [--host <ip>]: service e containers do stack.",
            "  Exemplo: @streaming.runtime",
            "@streaming.logs [--host <ip>] [--lines <n>]: logs principais do streaming.",
            "  Exemplo: @streaming.logs --lines 120",
            "@streaming.config [--host <ip>]: visao de configuracao relevante do streaming.",
            "  Exemplo: @streaming.config",
            "@streaming.compare [--host <ip>]: diff local vs remoto do streaming.",
            "  Exemplo: @streaming.compare",
            "@streaming.publish [--host <ip>] --confirm: publica uma nova versao do stack.",
            "  Exemplo: @streaming.publish --confirm",
            "@streaming.recover [--host <ip>] --confirm: executa rollback do stack.",
            "  Exemplo: @streaming.recover --confirm",
            "@streaming.release [--host <ip>]: mostra o retrato do que esta rodando agora.",
            "  Exemplo: @streaming.release",
            "@server.streaming.status: status do servico de streaming.",
            "  Exemplo: @server.streaming.status",
            "@focus server: restringe o foco aos comandos genericos de administracao do host.",
            "@focus streaming: restringe o foco aos comandos do subpackage de streaming.",
            "@focus linux: abre a camada low level para rede, filesystem, systemd e shell.",
            "@server overview | health | access | activity | storage | services | logs | inspect | check | backup | connect | run: aliases focados do host.",
            "@streaming overview | health | logs | runtime | config | compare | publish | recover | release | restart: aliases focados do streaming.",
            "@linux help | network | host-summary | net-summary | net-routes | net-dns | net-ping | net-curl | proc-top | ports | fs.read | fs.tail | systemd.failed | systemctl | ssh: camada low level.",
        ]

    def context_blocks(self) -> list[str]:
        return [
            "O plugin server gerencia um host Linux remoto com uma camada high level por tarefas (`server`, `streaming`) e uma camada low level (`linux`).",
        ]

    def selection_descriptor(self) -> dict[str, Any]:
        return {
            "namespaces": ["server", "streaming", "linux"],
            "purpose": "Administrar um servidor Linux remoto, incluindo host, rede, servicos e um stack de streaming.",
            "use_when": [
                "diagnosticar host remoto",
                "verificar rede, disco, portas ou systemd",
                "publicar, comparar ou recuperar o stack de streaming",
            ],
            "avoid_when": [
                "navegacao web generica",
                "geracao de imagens",
            ],
            "example_requests": [
                "diagnostique o servidor",
                "veja se o streaming esta saudavel",
                "compare a configuracao local com a remota",
                "publique a nova versao do streaming",
            ],
            "available_use_cases": [
                "server.overview",
                "server.health",
                "server.access",
                "server.activity",
                "streaming.overview",
                "streaming.publish",
                "streaming.recover",
                "linux.net.summary",
            ],
        }

    def use_case_catalog(self) -> list[dict[str, Any]]:
        return [
            {
                "use_case_id": "host-overview",
                "namespace": "server",
                "summary": "Verificar a saude geral do host remoto.",
                "when_to_use": ["host instavel", "servidor lento", "visao geral operacional"],
                "tags": ["host", "server", "saude", "overview", "cpu", "memory", "disk"],
                "typical_steps": ["@server.overview", "@server.activity", "@server.storage"],
                "command_preview": "@server.overview",
            },
            {
                "use_case_id": "host-access-debug",
                "namespace": "server",
                "summary": "Investigar caminho de acesso, DNS e reachability do servidor.",
                "when_to_use": ["problema de acesso", "dns", "rota", "ping", "rede"],
                "tags": ["access", "network", "dns", "route", "ping", "connectivity"],
                "typical_steps": ["@server.access", "@server.check dns", "@server.check ping 1.1.1.1"],
                "command_preview": "@server.access",
            },
            {
                "use_case_id": "host-services-debug",
                "namespace": "server",
                "summary": "Investigar falha de servicos no host, com foco no streaming.",
                "when_to_use": ["servico falhou", "systemd", "journal", "erro recente"],
                "tags": ["service", "systemd", "failed", "journal", "logs"],
                "typical_steps": ["@server.services", "@server.logs --lines 80"],
                "command_preview": "@server.services",
            },
            {
                "use_case_id": "streaming-overview",
                "namespace": "streaming",
                "summary": "Verificar saude e runtime do stack de streaming.",
                "when_to_use": ["streaming caiu", "health do app", "containers", "runtime"],
                "tags": ["streaming", "health", "runtime", "compose", "containers"],
                "typical_steps": ["@streaming.overview", "@streaming.health", "@streaming.runtime"],
                "command_preview": "@streaming.overview",
            },
            {
                "use_case_id": "streaming-compare-config",
                "namespace": "streaming",
                "summary": "Comparar configuracao local e remota do streaming.",
                "when_to_use": ["comparar remoto", "configuracao", "drift", "diff"],
                "tags": ["streaming", "compare", "config", "diff", "remote"],
                "typical_steps": ["@streaming.compare"],
                "command_preview": "@streaming.compare",
            },
            {
                "use_case_id": "streaming-publish",
                "namespace": "streaming",
                "summary": "Publicar uma nova versao do stack de streaming.",
                "when_to_use": ["deploy", "publish", "release", "nova versao"],
                "tags": ["streaming", "deploy", "publish", "release"],
                "typical_steps": ["@streaming.compare", "@streaming.publish --confirm"],
                "command_preview": "@streaming.publish --confirm",
                "guardrails": ["requires_confirmation"],
            },
            {
                "use_case_id": "streaming-recover",
                "namespace": "streaming",
                "summary": "Recuperar o stack de streaming com rollback.",
                "when_to_use": ["rollback", "recover", "deploy ruim", "restaurar"],
                "tags": ["streaming", "rollback", "recover", "restore"],
                "typical_steps": ["@streaming.release", "@streaming.recover --confirm"],
                "command_preview": "@streaming.recover --confirm",
                "guardrails": ["requires_confirmation"],
            },
            {
                "use_case_id": "linux-network-debug",
                "namespace": "linux",
                "summary": "Inspecionar rede low level do host remoto.",
                "when_to_use": ["route", "dns", "ip", "ping", "network debug"],
                "tags": ["linux", "network", "route", "dns", "ip", "ping"],
                "typical_steps": ["@linux.net.summary", "@linux.net.routes", "@linux.net.dns"],
                "command_preview": "@linux.net.summary",
            },
            {
                "use_case_id": "linux-filesystem-inspect",
                "namespace": "linux",
                "summary": "Inspecionar arquivos, logs ou paths remotos em baixo nivel.",
                "when_to_use": ["arquivo", "log", "cat", "tail", "filesystem"],
                "tags": ["linux", "fs", "file", "log", "tail", "read"],
                "typical_steps": ["@linux.fs.read /etc/os-release", "@linux.fs.tail /var/log/syslog --lines 80"],
                "command_preview": "@linux.fs.read /etc/os-release",
            },
        ]

    def usage_context(self, request: PluginUsageContextRequest) -> dict[str, Any] | None:
        namespace = request.namespace.strip().lower()
        if namespace == "server":
            return {
                "summary": "Use `server` para operacao high level do host remoto por tarefa humana, como overview, health, access, activity, storage e services.",
                "safe_actions": ["@server.overview", "@server.health", "@server.access", "@server.activity"],
                "guarded_actions": ["@server.backup"],
            }
        if namespace == "streaming":
            return {
                "summary": "Use `streaming` para operar o stack da aplicacao, incluindo health, runtime, compare, publish e recover.",
                "safe_actions": ["@streaming.overview", "@streaming.health", "@streaming.runtime", "@streaming.compare"],
                "guarded_actions": ["@streaming.publish --confirm", "@streaming.recover --confirm", "@streaming.restart --confirm"],
            }
        if namespace == "linux":
            return {
                "summary": "Use `linux` para inspecao low level de rede, filesystem, systemd e shell remoto.",
                "safe_actions": ["@linux.net.summary", "@linux.net.routes", "@linux.fs.read", "@linux.systemd.failed"],
                "guarded_actions": [],
            }
        return None

    def tool_specs(self) -> list[PluginToolSpec]:
        return [
            PluginToolSpec(name="server.overview", description="Resumo operacional do host remoto.", input_schema={}),
            PluginToolSpec(name="server.health", description="Diagnostico geral do host remoto.", input_schema={}),
            PluginToolSpec(name="server.access", description="Mostra como o host esta acessivel.", input_schema={}),
            PluginToolSpec(name="server.activity", description="Mostra processos mais quentes e portas abertas.", input_schema={}),
            PluginToolSpec(name="server.storage", description="Mostra o estado de disco do host remoto.", input_schema={}),
            PluginToolSpec(name="server.services", description="Resume servicos importantes do host.", input_schema={}),
            PluginToolSpec(name="server.logs", description="Mostra erros recentes do host.", input_schema={}),
            PluginToolSpec(name="server.inspect", description="Inspeciona um path remoto.", input_schema={}),
            PluginToolSpec(name="server.check", description="Executa validacoes operacionais do host.", input_schema={}),
            PluginToolSpec(name="server.backup", description="Cria backup remoto com semantica de tarefa.", input_schema={}),
            PluginToolSpec(name="server.connect", description="Mostra a disponibilidade de acesso ao host.", input_schema={}),
            PluginToolSpec(name="server.run", description="Executa shell remoto como escape hatch.", input_schema={}),
            PluginToolSpec(name="server.status", description="Check leve do servidor remoto.", input_schema={}),
            PluginToolSpec(name="server.network", description="Inspeciona apenas as interfaces principais.", input_schema={}),
            PluginToolSpec(name="server.host.summary", description="Resume a saude do host remoto.", input_schema={}),
            PluginToolSpec(name="server.net.summary", description="Resume interfaces principais, rotas e DNS.", input_schema={}),
            PluginToolSpec(name="server.net.routes", description="Mostra a tabela de roteamento do host.", input_schema={}),
            PluginToolSpec(name="server.net.dns", description="Mostra o DNS efetivo do host.", input_schema={}),
            PluginToolSpec(name="server.net.ping", description="Executa ping remoto.", input_schema={}),
            PluginToolSpec(name="server.net.curl", description="Executa curl remoto.", input_schema={}),
            PluginToolSpec(name="server.proc.top", description="Mostra processos com maior uso de CPU e memoria.", input_schema={}),
            PluginToolSpec(name="server.ports", description="Lista portas em escuta no host.", input_schema={}),
            PluginToolSpec(name="server.fs.ls", description="Lista arquivos de um diretorio remoto.", input_schema={}),
            PluginToolSpec(name="server.fs.read", description="Le um arquivo remoto.", input_schema={}),
            PluginToolSpec(name="server.fs.stat", description="Mostra metadados de um path remoto.", input_schema={}),
            PluginToolSpec(name="server.fs.tail", description="Mostra o final de um arquivo remoto.", input_schema={}),
            PluginToolSpec(name="server.fs.df", description="Mostra uso de disco do host.", input_schema={}),
            PluginToolSpec(name="server.fs.find", description="Busca arquivos remotos por nome.", input_schema={}),
            PluginToolSpec(name="server.fs.backup", description="Cria backup remoto com timestamp.", input_schema={}),
            PluginToolSpec(name="server.systemd.failed", description="Lista units falhadas no host.", input_schema={}),
            PluginToolSpec(name="server.systemd.logs_errors", description="Mostra erros recentes do journal do boot atual.", input_schema={}),
            PluginToolSpec(name="server.ssh", description="Executa um comando shell remoto via SSH.", input_schema={}),
            PluginToolSpec(name="server.systemctl", description="Opera systemd remotamente.", input_schema={}),
            PluginToolSpec(name="server.streaming.overview", description="Resume saude e runtime do streaming.", input_schema={}),
            PluginToolSpec(name="server.streaming.health", description="Checa a saude do stack de streaming.", input_schema={}),
            PluginToolSpec(name="server.streaming.runtime", description="Mostra service e containers do streaming.", input_schema={}),
            PluginToolSpec(name="server.streaming.config", description="Resume configuracao relevante do streaming.", input_schema={}),
            PluginToolSpec(name="server.streaming.compare", description="Compara configuracao local e remota do streaming.", input_schema={}),
            PluginToolSpec(name="server.streaming.compose.ps", description="Lista containers do stack de streaming.", input_schema={}),
            PluginToolSpec(name="server.streaming.compose.logs", description="Mostra logs do docker compose do stack de streaming.", input_schema={}),
            PluginToolSpec(name="server.streaming.compose.pull", description="Executa docker compose pull no stack.", input_schema={}),
            PluginToolSpec(name="server.streaming.compose.up", description="Executa docker compose up -d no stack.", input_schema={}),
            PluginToolSpec(name="server.streaming.config.diff", description="Compara arquivos-chave locais e remotos do stack.", input_schema={}),
            PluginToolSpec(name="server.streaming.publish", description="Publica uma nova versao do streaming.", input_schema={}),
            PluginToolSpec(name="server.streaming.deploy", description="Executa um comando remoto de deploy configurado.", input_schema={}),
            PluginToolSpec(name="server.streaming.recover", description="Executa recuperacao do streaming.", input_schema={}),
            PluginToolSpec(name="server.streaming.rollback", description="Executa um comando remoto de rollback configurado.", input_schema={}),
            PluginToolSpec(name="server.streaming.release", description="Mostra o retrato do que esta rodando no streaming.", input_schema={}),
            PluginToolSpec(name="server.streaming.diagnose", description="Diagnostica o app de streaming remoto.", input_schema={}),
            PluginToolSpec(name="linux.help", description="Ajuda da camada low level.", input_schema={}),
            PluginToolSpec(name="linux.net.summary", description="Resumo low level de rede.", input_schema={}),
            PluginToolSpec(name="linux.fs.read", description="Le um arquivo remoto na camada low level.", input_schema={}),
            PluginToolSpec(name="linux.systemd.failed", description="Lista units falhadas na camada low level.", input_schema={}),
        ]

    def command_specs(self) -> list[PluginCommandSpec]:
        return [
            PluginCommandSpec(name="@server.overview", description="Resumo operacional do host remoto."),
            PluginCommandSpec(name="@server.health", description="Diagnostico geral do host remoto."),
            PluginCommandSpec(name="@server.access", description="Mostra como o host esta acessivel."),
            PluginCommandSpec(name="@server.activity", description="Mostra processos mais quentes e portas abertas."),
            PluginCommandSpec(name="@server.storage", description="Mostra o estado de disco do host remoto."),
            PluginCommandSpec(name="@server.services", description="Resume servicos importantes do host."),
            PluginCommandSpec(name="@server.logs", description="Mostra erros recentes do host."),
            PluginCommandSpec(name="@server.inspect", description="Inspeciona um path remoto."),
            PluginCommandSpec(name="@server.check", description="Executa validacoes operacionais do host."),
            PluginCommandSpec(name="@server.backup", description="Cria backup remoto com semantica de tarefa."),
            PluginCommandSpec(name="@server.connect", description="Mostra a disponibilidade de acesso ao host."),
            PluginCommandSpec(name="@server.run", description="Executa shell remoto como escape hatch."),
            PluginCommandSpec(name="@server.status", description="Check leve do servidor remoto."),
            PluginCommandSpec(name="@server.network", description="Inspeciona as interfaces principais."),
            PluginCommandSpec(name="@server.host.summary", description="Resumo de saude do host remoto."),
            PluginCommandSpec(name="@server.net.summary", description="Resumo de rede do host remoto."),
            PluginCommandSpec(name="@server.net.routes", description="Tabela de roteamento do host."),
            PluginCommandSpec(name="@server.net.dns", description="DNS efetivo do host."),
            PluginCommandSpec(name="@server.net.ping", description="Reachability remoto via ping."),
            PluginCommandSpec(name="@server.net.curl", description="Health HTTP remoto via curl."),
            PluginCommandSpec(name="@server.proc.top", description="Processos com maior uso de CPU e memoria."),
            PluginCommandSpec(name="@server.ports", description="Portas em escuta no host remoto."),
            PluginCommandSpec(name="@server.fs.ls", description="Lista arquivos de um diretorio remoto."),
            PluginCommandSpec(name="@server.fs.read", description="Le um arquivo remoto."),
            PluginCommandSpec(name="@server.fs.stat", description="Metadados de um path remoto."),
            PluginCommandSpec(name="@server.fs.tail", description="Tail de arquivo remoto."),
            PluginCommandSpec(name="@server.fs.df", description="Uso de disco do host remoto."),
            PluginCommandSpec(name="@server.fs.find", description="Busca arquivos remotos por nome."),
            PluginCommandSpec(name="@server.fs.backup", description="Cria backup remoto com timestamp."),
            PluginCommandSpec(name="@server.systemd.failed", description="Lista units falhadas."),
            PluginCommandSpec(name="@server.systemd.logs-errors", description="Erros recentes do boot atual."),
            PluginCommandSpec(name="@server.ssh", description="Executa shell remoto via SSH."),
            PluginCommandSpec(name="@server.systemctl", description="Opera systemd remotamente."),
            PluginCommandSpec(name="@server.help", description="Ajuda guiada do plugin server."),
            PluginCommandSpec(name="@server.streaming.overview", description="Resumo operacional do streaming."),
            PluginCommandSpec(name="@server.streaming.status", description="Status do servico de streaming."),
            PluginCommandSpec(name="@server.streaming.logs", description="Logs do servico de streaming."),
            PluginCommandSpec(name="@server.streaming.runtime", description="Runtime do stack de streaming."),
            PluginCommandSpec(name="@server.streaming.config", description="Resumo da configuracao do streaming."),
            PluginCommandSpec(name="@server.streaming.compare", description="Compara a configuracao do streaming."),
            PluginCommandSpec(name="@server.streaming.show", description="Propriedades do servico de streaming."),
            PluginCommandSpec(name="@server.streaming.diagnose", description="Diagnostico do app de streaming."),
            PluginCommandSpec(name="@server.streaming.health", description="Saude do stack de streaming."),
            PluginCommandSpec(name="@server.streaming.compose.ps", description="Containers do stack de streaming."),
            PluginCommandSpec(name="@server.streaming.compose.logs", description="Logs do docker compose do streaming."),
            PluginCommandSpec(name="@server.streaming.compose.pull", description="Pull de imagens do stack de streaming."),
            PluginCommandSpec(name="@server.streaming.compose.up", description="Sobe/atualiza o stack de streaming."),
            PluginCommandSpec(name="@server.streaming.config.diff", description="Compara config local e remota do streaming."),
            PluginCommandSpec(name="@server.streaming.publish", description="Publica uma nova versao do streaming."),
            PluginCommandSpec(name="@server.streaming.deploy", description="Executa o deploy configurado do streaming."),
            PluginCommandSpec(name="@server.streaming.recover", description="Executa o rollback do streaming."),
            PluginCommandSpec(name="@server.streaming.rollback", description="Executa o rollback configurado do streaming."),
            PluginCommandSpec(name="@server.streaming.release", description="Mostra o retrato do release atual do streaming."),
            PluginCommandSpec(name="@server.streaming.help", description="Ajuda guiada do subpackage de streaming."),
            PluginCommandSpec(name="@server.streaming.restart", description="Reinicia o servico de streaming."),
            PluginCommandSpec(name="@streaming.overview", description="Alias focado para resumo operacional do streaming."),
            PluginCommandSpec(name="@streaming.status", description="Alias focado para status do servico de streaming."),
            PluginCommandSpec(name="@streaming.logs", description="Alias focado para logs do servico de streaming."),
            PluginCommandSpec(name="@streaming.runtime", description="Alias focado para runtime do streaming."),
            PluginCommandSpec(name="@streaming.config", description="Alias focado para configuracao do streaming."),
            PluginCommandSpec(name="@streaming.compare", description="Alias focado para diff de configuracao do streaming."),
            PluginCommandSpec(name="@streaming.show", description="Alias focado para propriedades do servico de streaming."),
            PluginCommandSpec(name="@streaming.diagnose", description="Alias focado para diagnostico do streaming."),
            PluginCommandSpec(name="@streaming.health", description="Alias focado para health do streaming."),
            PluginCommandSpec(name="@streaming.compose.ps", description="Alias focado para compose ps do streaming."),
            PluginCommandSpec(name="@streaming.compose.logs", description="Alias focado para compose logs do streaming."),
            PluginCommandSpec(name="@streaming.compose.pull", description="Alias focado para compose pull do streaming."),
            PluginCommandSpec(name="@streaming.compose.up", description="Alias focado para compose up do streaming."),
            PluginCommandSpec(name="@streaming.config.diff", description="Alias focado para diff de config do streaming."),
            PluginCommandSpec(name="@streaming.publish", description="Alias focado para publish do streaming."),
            PluginCommandSpec(name="@streaming.deploy", description="Alias focado para deploy do streaming."),
            PluginCommandSpec(name="@streaming.recover", description="Alias focado para recover do streaming."),
            PluginCommandSpec(name="@streaming.rollback", description="Alias focado para rollback do streaming."),
            PluginCommandSpec(name="@streaming.release", description="Alias focado para release do streaming."),
            PluginCommandSpec(name="@streaming.help", description="Alias focado para ajuda do streaming."),
            PluginCommandSpec(name="@streaming.restart", description="Alias focado para reinicio do streaming."),
            PluginCommandSpec(name="@linux.help", description="Ajuda da camada low level."),
            PluginCommandSpec(name="@linux.network", description="Interfaces principais do host na camada low level."),
            PluginCommandSpec(name="@linux.net.summary", description="Resumo low level de rede do host."),
            PluginCommandSpec(name="@linux.net.routes", description="Tabela de roteamento low level do host."),
            PluginCommandSpec(name="@linux.net.dns", description="DNS efetivo do host na camada low level."),
            PluginCommandSpec(name="@linux.net.ping", description="Reachability remoto via ping na camada low level."),
            PluginCommandSpec(name="@linux.net.curl", description="Health HTTP remoto via curl na camada low level."),
            PluginCommandSpec(name="@linux.proc.top", description="Processos com maior uso de CPU e memoria na camada low level."),
            PluginCommandSpec(name="@linux.ports", description="Portas em escuta na camada low level."),
            PluginCommandSpec(name="@linux.fs.ls", description="Lista arquivos de um diretorio remoto na camada low level."),
            PluginCommandSpec(name="@linux.fs.read", description="Le um arquivo remoto na camada low level."),
            PluginCommandSpec(name="@linux.fs.stat", description="Metadados de um path remoto na camada low level."),
            PluginCommandSpec(name="@linux.fs.tail", description="Tail de arquivo remoto na camada low level."),
            PluginCommandSpec(name="@linux.fs.df", description="Uso de disco do host remoto na camada low level."),
            PluginCommandSpec(name="@linux.fs.find", description="Busca arquivos remotos por nome na camada low level."),
            PluginCommandSpec(name="@linux.fs.backup", description="Cria backup remoto com timestamp na camada low level."),
            PluginCommandSpec(name="@linux.systemd.failed", description="Lista units falhadas na camada low level."),
            PluginCommandSpec(name="@linux.systemd.logs-errors", description="Erros recentes do boot atual na camada low level."),
            PluginCommandSpec(name="@linux.systemctl", description="Opera systemd remotamente na camada low level."),
            PluginCommandSpec(name="@linux.ssh", description="Executa shell remoto via SSH na camada low level."),
        ]

    def healthcheck(self) -> PluginHealthStatus:
        script_dir = Path(__file__).with_name("scripts")
        required = [
            "server_lib.sh",
            "server_ssh.sh",
            "server_network.sh",
            "server_host_summary.sh",
            "server_net_summary.sh",
            "server_net_routes.sh",
            "server_net_dns.sh",
            "server_net_ping.sh",
            "server_net_curl.sh",
            "server_proc_top.sh",
            "server_ports.sh",
            "server_fs_ls.sh",
            "server_fs_read.sh",
            "server_fs_stat.sh",
            "server_fs_tail.sh",
            "server_fs_df.sh",
            "server_fs_find.sh",
            "server_fs_backup.sh",
            "server_systemctl.sh",
            "server_systemd_failed.sh",
            "server_systemd_logs_errors.sh",
            "server_streaming_health.sh",
            "server_streaming_compose_ps.sh",
            "server_streaming_compose_logs.sh",
            "server_streaming_compose_pull.sh",
            "server_streaming_compose_up.sh",
            "server_streaming_config_diff.sh",
            "server_streaming_deploy.sh",
            "server_streaming_rollback.sh",
            "server_streaming_diag.sh",
            "server_status.sh",
        ]
        missing = [name for name in required if not (script_dir / name).exists()]
        if missing:
            return PluginHealthStatus(
                status="error",
                summary=f"Missing plugin scripts: {', '.join(missing)}",
                data={"script_dir": str(script_dir)},
            )
        return PluginHealthStatus(
            status="ok",
            summary=f"server plugin ready for {self.user}@{self.hosts[0]}",
            data={
                "hosts": self.hosts,
                "streaming_service": self.streaming_service,
                "deploy_configured": bool(self.streaming_deploy_command),
                "rollback_configured": bool(self.streaming_rollback_command),
            },
        )

    def execute_command(self, request: PluginExecutionRequest, runtime: object) -> PluginRenderResult:
        if not request.args:
            return PluginRenderResult(status="error", title="Missing Server Command", body="Expected a server subcommand.")

        try:
            namespace = request.namespace or self.namespace()
            if namespace == "streaming":
                return self._execute_streaming_command(request.args)
            if namespace == "linux":
                return self._execute_linux_command(request.args)

            command = request.args[0]
            rest = request.args[1:]
            if command == "help":
                return self._help_result("server")
            if command == "overview":
                return self._compose_script_result(
                    "Server Overview",
                    [
                        ("Host Summary", "server_host_summary.sh", self._parse_host_args(rest)),
                        ("Network Summary", "server_net_summary.sh", self._parse_host_args(rest)),
                        ("Streaming Status", "server_systemctl.sh", [*self._parse_host_lines_args(rest, default_lines=40), "status", self.streaming_service]),
                    ],
                )
            if command == "health":
                return self._compose_script_result(
                    "Server Health",
                    [
                        ("Host Summary", "server_host_summary.sh", self._parse_host_args(rest)),
                        ("Failed Units", "server_systemd_failed.sh", self._parse_host_args(rest)),
                        ("Recent Errors", "server_systemd_logs_errors.sh", self._parse_host_lines_args(rest, default_lines=80)),
                    ],
                )
            if command == "access":
                return self._compose_script_result(
                    "Server Access",
                    [
                        ("Network Paths", "server_network.sh", self._parse_host_args(rest)),
                        ("Routes", "server_net_routes.sh", self._parse_host_args(rest)),
                        ("DNS", "server_net_dns.sh", self._parse_host_args(rest)),
                    ],
                )
            if command == "activity":
                return self._compose_script_result(
                    "Server Activity",
                    [
                        ("Top Processes", "server_proc_top.sh", self._parse_host_limit_args(rest)),
                        ("Listening Ports", "server_ports.sh", self._parse_ports_args(rest)),
                    ],
                )
            if command == "storage":
                return self._execute_script("Server Storage", "server_fs_df.sh", self._parse_host_args(rest))
            if command == "services":
                return self._compose_script_result(
                    "Server Services",
                    [
                        ("Failed Units", "server_systemd_failed.sh", self._parse_host_args(rest)),
                        ("Streaming Service", "server_systemctl.sh", [*self._parse_host_lines_args(rest, default_lines=60), "status", self.streaming_service]),
                    ],
                )
            if command == "logs":
                return self._execute_script(
                    "Server Logs",
                    "server_systemd_logs_errors.sh",
                    self._parse_host_lines_args(rest, default_lines=80),
                )
            if command == "inspect":
                return self._execute_server_inspect(rest)
            if command == "check":
                return self._execute_server_check(rest)
            if command == "backup":
                return self._execute_script("Server Backup", "server_fs_backup.sh", self._parse_backup_args(rest))
            if command == "connect":
                return self._compose_script_result(
                    "Server Connect",
                    [
                        ("Network Paths", "server_network.sh", self._parse_host_args(rest)),
                        ("Routes", "server_net_routes.sh", self._parse_host_args(rest)),
                    ],
                )
            if command == "run":
                return self._execute_server_ssh(rest)
            if command == "status":
                return self._execute_script("Server Status", "server_status.sh", self._parse_host_args(rest))
            if command == "network":
                return self._execute_linux_command([command, *rest])
            if command in {
                "host.summary",
                "host-summary",
                "net.summary",
                "net-summary",
                "net.routes",
                "net-routes",
                "net.dns",
                "net-dns",
                "net.ping",
                "net-ping",
                "net.curl",
                "net-curl",
                "proc.top",
                "proc-top",
                "ports",
                "fs.ls",
                "fs.read",
                "fs.stat",
                "fs.tail",
                "fs.df",
                "fs.find",
                "fs.backup",
                "systemd.failed",
                "systemd.logs-errors",
                "ssh",
                "systemctl",
            }:
                return self._execute_linux_command([command, *rest])
            if command == "streaming":
                return self._execute_streaming_command(rest)
            if command.startswith("streaming."):
                return self._execute_streaming_command([command.split(".", 1)[1], *rest])
            if command.startswith("linux."):
                return self._execute_linux_command([command.split(".", 1)[1], *rest])
        except ValueError as exc:
            return PluginRenderResult(status="error", title="Invalid Server Command", body=str(exc))

        return PluginRenderResult(status="error", title="Unknown Server Command", body=request.args[0])

    def handle_natural_language(self, text: str, runtime: object) -> PluginRenderResult | None:
        lowered = text.lower().strip()
        focused = set(self._focused_namespaces(runtime))

        focus_matches_server = bool(focused.intersection({"server", "streaming", "linux"}))
        serverish_request = any(
            token in lowered
            for token in [
                "servidor",
                "server",
                "host",
                "streaming",
                "docker",
                "compose",
                "container",
                "containers",
                "systemd",
                "dns",
                "ping",
                "rota",
                "route",
            ]
        )
        if not focus_matches_server and not serverish_request:
            return None

        if any(token in lowered for token in ["container", "containers", "compose"]):
            if any(token in lowered for token in ["log", "logs"]):
                return self._execute_streaming_command(["compose.logs"])
            return self._execute_streaming_command(["compose.ps"])

        if any(token in lowered for token in ["saude", "saúde", "health", "runtime"]):
            if "streaming" in lowered or "streaming" in focused:
                return self._execute_streaming_command(["overview"])
            return self.execute_command(
                PluginExecutionRequest(
                    raw_input=text,
                    command_name="@server",
                    args=["overview"],
                    namespace="server",
                ),
                runtime=runtime,
            )

        if any(token in lowered for token in ["dns", "ping", "rota", "route", "reachability", "acesso", "access"]):
            return self.execute_command(
                PluginExecutionRequest(
                    raw_input=text,
                    command_name="@server",
                    args=["access"],
                    namespace="server",
                ),
                runtime=runtime,
            )

        return None

    @staticmethod
    def _focused_namespaces(runtime: object) -> list[str]:
        state = getattr(runtime, "state", None)
        focus = getattr(state, "focus", None)
        active = getattr(focus, "active_namespaces", None)
        if not isinstance(active, list):
            return []
        return [str(item).strip().lower() for item in active if str(item).strip()]

    def _execute_streaming_command(self, args: list[str]) -> PluginRenderResult:
        if not args:
            return PluginRenderResult(
                status="error",
                title="Missing Streaming Command",
                body="Use overview, health, logs, runtime, publish, recover, or restart.",
            )

        command = args[0]
        rest = args[1:]
        if command == "help":
            return self._help_result("streaming")
        if command == "overview":
            return self._compose_script_result(
                "Streaming Overview",
                [
                    ("Streaming Health", "server_streaming_health.sh", self._parse_host_args(rest)),
                    ("Streaming Runtime", "server_streaming_compose_ps.sh", self._parse_host_args(rest)),
                    ("Streaming Service", "server_systemctl.sh", [*self._parse_host_lines_args(rest, default_lines=40), "status", self.streaming_service]),
                ],
            )
        if command == "status":
            return self._execute_script(
                "Streaming Status",
                "server_systemctl.sh",
                [*self._parse_host_lines_args(rest, default_lines=self.systemctl_log_lines), "status", self.streaming_service],
            )
        if command == "logs":
            return self._execute_script(
                "Streaming Logs",
                "server_systemctl.sh",
                [*self._parse_host_lines_args(rest, default_lines=self.streaming_log_lines), "logs", self.streaming_service],
            )
        if command == "runtime":
            return self._compose_script_result(
                "Streaming Runtime",
                [
                    ("Streaming Service", "server_systemctl.sh", [*self._parse_host_lines_args(rest, default_lines=40), "status", self.streaming_service]),
                    ("Streaming Compose", "server_streaming_compose_ps.sh", self._parse_host_args(rest)),
                ],
            )
        if command == "config":
            return self._compose_script_result(
                "Streaming Config",
                [
                    ("Streaming Unit", "server_systemctl.sh", [*self._parse_host_lines_args(rest, default_lines=40), "show", self.streaming_service]),
                    ("Streaming Config Diff", "server_streaming_config_diff.sh", self._parse_host_args(rest)),
                ],
            )
        if command == "compare":
            return self._execute_script(
                "Streaming Compare",
                "server_streaming_config_diff.sh",
                self._parse_host_args(rest),
            )
        if command == "show":
            return self._execute_script(
                "Streaming Service",
                "server_systemctl.sh",
                [*self._parse_host_lines_args(rest, default_lines=self.systemctl_log_lines), "show", self.streaming_service],
            )
        if command == "diagnose":
            return self._execute_script(
                "Streaming Diagnose",
                "server_streaming_diag.sh",
                self._parse_host_lines_args(rest, default_lines=self.streaming_log_lines),
            )
        if command == "health":
            return self._execute_script(
                "Streaming Health",
                "server_streaming_health.sh",
                self._parse_host_args(rest),
            )
        if command in {"compose.ps", "compose-ps"}:
            return self._execute_script(
                "Streaming Compose",
                "server_streaming_compose_ps.sh",
                self._parse_host_args(rest),
            )
        if command in {"compose.logs", "compose-logs"}:
            return self._execute_script(
                "Streaming Compose Logs",
                "server_streaming_compose_logs.sh",
                self._parse_host_lines_service_args(rest, default_lines=self.streaming_log_lines),
            )
        if command in {"compose.pull", "compose-pull"}:
            return self._execute_script(
                "Streaming Compose Pull",
                "server_streaming_compose_pull.sh",
                self._parse_host_confirm_service_args(rest),
            )
        if command in {"compose.up", "compose-up"}:
            return self._execute_script(
                "Streaming Compose Up",
                "server_streaming_compose_up.sh",
                self._parse_host_confirm_service_args(rest),
            )
        if command in {"config.diff", "config-diff"}:
            return self._execute_script(
                "Streaming Config Diff",
                "server_streaming_config_diff.sh",
                self._parse_host_args(rest),
            )
        if command == "deploy":
            return self._execute_script(
                "Streaming Deploy",
                "server_streaming_deploy.sh",
                self._parse_deploy_args(rest),
            )
        if command == "publish":
            return self._execute_script(
                "Streaming Publish",
                "server_streaming_deploy.sh",
                self._parse_deploy_args(rest),
            )
        if command == "rollback":
            return self._execute_script(
                "Streaming Rollback",
                "server_streaming_rollback.sh",
                self._parse_deploy_args(rest),
            )
        if command == "recover":
            return self._execute_script(
                "Streaming Recover",
                "server_streaming_rollback.sh",
                self._parse_deploy_args(rest),
            )
        if command == "release":
            return self._compose_script_result(
                "Streaming Release",
                [
                    ("Streaming Service", "server_systemctl.sh", [*self._parse_host_lines_args(rest, default_lines=40), "show", self.streaming_service]),
                    ("Streaming Compose", "server_streaming_compose_ps.sh", self._parse_host_args(rest)),
                ],
            )
        if command == "restart":
            return self._execute_script(
                "Streaming Restart",
                "server_systemctl.sh",
                [*self._parse_host_lines_args(rest, default_lines=self.systemctl_log_lines), "restart", self.streaming_service],
            )

        return PluginRenderResult(status="error", title="Unknown Streaming Command", body=command)

    def _execute_linux_command(self, args: list[str]) -> PluginRenderResult:
        if not args:
            return PluginRenderResult(status="error", title="Missing Linux Command", body="Expected a low level linux subcommand.")

        command = args[0]
        rest = args[1:]
        if command == "help":
            return self._help_result("linux")
        if command == "network":
            return self._execute_script("Linux Network", "server_network.sh", self._parse_host_args(rest))
        if command in {"host.summary", "host-summary"}:
            return self._execute_script("Host Summary", "server_host_summary.sh", self._parse_host_args(rest))
        if command in {"net.summary", "net-summary"}:
            return self._execute_script("Network Summary", "server_net_summary.sh", self._parse_host_args(rest))
        if command in {"net.routes", "net-routes"}:
            return self._execute_script("Network Routes", "server_net_routes.sh", self._parse_host_args(rest))
        if command in {"net.dns", "net-dns"}:
            return self._execute_script("Network DNS", "server_net_dns.sh", self._parse_host_args(rest))
        if command in {"net.ping", "net-ping"}:
            return self._execute_script("Network Ping", "server_net_ping.sh", self._parse_net_ping_args(rest))
        if command in {"net.curl", "net-curl"}:
            return self._execute_script("Network Curl", "server_net_curl.sh", self._parse_net_curl_args(rest))
        if command in {"proc.top", "proc-top"}:
            return self._execute_script("Process Top", "server_proc_top.sh", self._parse_host_limit_args(rest))
        if command == "ports":
            return self._execute_script("Open Ports", "server_ports.sh", self._parse_ports_args(rest))
        if command == "fs.ls":
            return self._execute_script("File Listing", "server_fs_ls.sh", self._parse_host_optional_path_args(rest, default_path="."))
        if command == "fs.read":
            return self._execute_script("File Read", "server_fs_read.sh", self._parse_host_path_args(rest))
        if command == "fs.stat":
            return self._execute_script("File Stat", "server_fs_stat.sh", self._parse_host_path_args(rest))
        if command == "fs.tail":
            return self._execute_script("File Tail", "server_fs_tail.sh", self._parse_host_lines_path_args(rest, default_lines=80))
        if command == "fs.df":
            return self._execute_script("Disk Usage", "server_fs_df.sh", self._parse_host_args(rest))
        if command == "fs.find":
            return self._execute_script("File Find", "server_fs_find.sh", self._parse_find_args(rest))
        if command == "fs.backup":
            return self._execute_script("File Backup", "server_fs_backup.sh", self._parse_backup_args(rest))
        if command == "systemd.failed":
            return self._execute_script("Systemd Failed", "server_systemd_failed.sh", self._parse_host_args(rest))
        if command == "systemd.logs-errors":
            return self._execute_script(
                "Systemd Errors",
                "server_systemd_logs_errors.sh",
                self._parse_host_lines_args(rest, default_lines=80),
            )
        if command == "ssh":
            return self._execute_server_ssh(rest)
        if command == "systemctl":
            return self._execute_server_systemctl(rest)
        return PluginRenderResult(status="error", title="Unknown Linux Command", body=command)

    def _execute_server_ssh(self, args: list[str]) -> PluginRenderResult:
        host: str | None = None
        remote_command: str | None = None
        use_sudo = False
        index = 0

        while index < len(args):
            token = args[index]
            if token == "--host":
                if index + 1 >= len(args):
                    return PluginRenderResult(status="error", title="Invalid SSH Command", body="Missing value for --host.")
                host = args[index + 1]
                index += 2
                continue
            if token == "--cmd":
                if index + 1 >= len(args):
                    return PluginRenderResult(status="error", title="Invalid SSH Command", body="Missing value for --cmd.")
                remote_command = args[index + 1]
                index += 2
                continue
            if token == "--sudo":
                use_sudo = True
                index += 1
                continue
            return PluginRenderResult(status="error", title="Invalid SSH Command", body=f"Unexpected token: {token}")

        script_args: list[str] = []
        if host:
            script_args.extend(["--host", host])
        if use_sudo:
            script_args.append("--sudo")
        if remote_command:
            script_args.extend(["--cmd", remote_command])
        return self._execute_script("Server SSH", "server_ssh.sh", script_args)

    def _execute_server_systemctl(self, args: list[str]) -> PluginRenderResult:
        host: str | None = None
        lines = self.systemctl_log_lines
        positional: list[str] = []
        index = 0

        while index < len(args):
            token = args[index]
            if token == "--host":
                if index + 1 >= len(args):
                    return PluginRenderResult(status="error", title="Invalid systemctl Command", body="Missing value for --host.")
                host = args[index + 1]
                index += 2
                continue
            if token == "--lines":
                if index + 1 >= len(args):
                    return PluginRenderResult(status="error", title="Invalid systemctl Command", body="Missing value for --lines.")
                lines = int(args[index + 1])
                index += 2
                continue
            positional.append(token)
            index += 1

        action = positional[0] if positional else "status"
        unit = positional[1] if len(positional) > 1 else self.streaming_service
        script_args: list[str] = []
        if host:
            script_args.extend(["--host", host])
        script_args.extend(["--lines", str(lines), action, unit])
        return self._execute_script("Server systemctl", "server_systemctl.sh", script_args)

    def _execute_server_inspect(self, args: list[str]) -> PluginRenderResult:
        host: str | None = None
        lines: int | None = None
        list_mode = False
        path: str | None = None
        index = 0

        while index < len(args):
            token = args[index]
            if token == "--host":
                if index + 1 >= len(args):
                    raise ValueError("Missing value for --host.")
                host = args[index + 1]
                index += 2
                continue
            if token == "--lines":
                if index + 1 >= len(args):
                    raise ValueError("Missing value for --lines.")
                lines = int(args[index + 1])
                index += 2
                continue
            if token == "--list":
                list_mode = True
                index += 1
                continue
            if path is None:
                path = token
                index += 1
                continue
            raise ValueError(f"Unexpected token: {token}")

        if not path:
            raise ValueError("Path is required.")

        host_args = ["--host", host] if host else []
        if list_mode or path.endswith("/"):
            return self._execute_script("Server Inspect", "server_fs_ls.sh", [*host_args, path])
        if lines is not None:
            return self._execute_script("Server Inspect", "server_fs_tail.sh", [*host_args, "--lines", str(lines), path])
        return self._compose_script_result(
            "Server Inspect",
            [
                ("Path Metadata", "server_fs_stat.sh", [*host_args, path]),
                ("Path Contents", "server_fs_read.sh", [*host_args, path]),
            ],
        )

    def _execute_server_check(self, args: list[str]) -> PluginRenderResult:
        host: str | None = None
        count: str | None = None
        process: str | None = None
        kind: str | None = None
        target: str | None = None
        index = 0

        while index < len(args):
            token = args[index]
            if token == "--host":
                if index + 1 >= len(args):
                    raise ValueError("Missing value for --host.")
                host = args[index + 1]
                index += 2
                continue
            if token == "--count":
                if index + 1 >= len(args):
                    raise ValueError("Missing value for --count.")
                count = args[index + 1]
                index += 2
                continue
            if token == "--process":
                if index + 1 >= len(args):
                    raise ValueError("Missing value for --process.")
                process = args[index + 1]
                index += 2
                continue
            if kind is None:
                kind = token
                index += 1
                continue
            if target is None:
                target = token
                index += 1
                continue
            raise ValueError(f"Unexpected token: {token}")

        if not kind:
            raise ValueError("Use `dns`, `internet`, `url <url>`, `port <n>` ou `ping <host>`.")

        host_args = ["--host", host] if host else []
        if kind == "dns":
            return self._execute_script("Server Check DNS", "server_net_dns.sh", host_args)
        if kind == "internet":
            ping_args = [*host_args]
            if count:
                ping_args.extend(["--count", count])
            ping_args.append("1.1.1.1")
            return self._execute_script("Server Check Internet", "server_net_ping.sh", ping_args)
        if kind == "url":
            if not target:
                raise ValueError("Use `url <url>`.")
            return self._execute_script("Server Check URL", "server_net_curl.sh", [*host_args, target])
        if kind == "port":
            if not target:
                raise ValueError("Use `port <n>`.")
            port_args = [*host_args, "--port", target]
            if process:
                port_args.extend(["--process", process])
            return self._execute_script("Server Check Port", "server_ports.sh", port_args)
        if kind == "ping":
            if not target:
                raise ValueError("Use `ping <host>`.")
            ping_args = [*host_args]
            if count:
                ping_args.extend(["--count", count])
            ping_args.append(target)
            return self._execute_script("Server Check Ping", "server_net_ping.sh", ping_args)
        raise ValueError("Use `dns`, `internet`, `url <url>`, `port <n>` ou `ping <host>`.")

    def _compose_script_result(self, title: str, sections: list[tuple[str, str, list[str]]]) -> PluginRenderResult:
        body_parts: list[str] = []
        data_sections: list[dict[str, Any]] = []
        overall_status = "ok"

        for heading, script_name, args in sections:
            completed = self._run_script(script_name, args)
            rendered = self._render_subprocess_output(completed)
            body_parts.append(f"## {heading}\n{rendered}")
            data_sections.append(
                {
                    "heading": heading,
                    "script": script_name,
                    "args": args,
                    "exit_code": completed.returncode,
                }
            )
            if completed.returncode != 0:
                overall_status = "error"

        return PluginRenderResult(
            status=overall_status,
            title=title,
            body="\n\n".join(body_parts) if body_parts else "(no output)",
            data={"sections": data_sections},
        )

    def _execute_script(self, title: str, script_name: str, args: list[str]) -> PluginRenderResult:
        completed = self._run_script(script_name, args)
        body = self._render_subprocess_output(completed)
        status = "ok" if completed.returncode == 0 else "error"
        data = {
            "exit_code": completed.returncode,
            "script": script_name,
            "args": args,
        }
        return PluginRenderResult(status=status, title=title, body=body, data=data)

    def _run_script(self, script_name: str, args: list[str]) -> subprocess.CompletedProcess[str]:
        script_path = Path(__file__).with_name("scripts") / script_name
        env = os.environ.copy()
        env.update(self._script_env())
        return subprocess.run(
            ["bash", str(script_path), *args],
            cwd=str(script_path.parent.parent),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def _script_env(self) -> dict[str, str]:
        return {
            "SERVER_PLUGIN_USER": self.user,
            "SERVER_PLUGIN_PORT": str(self.port),
            "SERVER_PLUGIN_CONNECT_TIMEOUT": str(self.connect_timeout),
            "SERVER_PLUGIN_STRICT_HOST_KEY": self.strict_host_key,
            "SERVER_PLUGIN_HOSTS": ",".join(self.hosts),
            "SERVER_PLUGIN_WIFI_HINT_IP": self.wifi_hint_ip,
            "SERVER_PLUGIN_ETHERNET_HINT_IP": self.ethernet_hint_ip,
            "SERVER_PLUGIN_THUNDERBOLT_HINT_IP": self.thunderbolt_hint_ip,
            "STREAMING_SERVICE": self.streaming_service,
            "STREAMING_LOCAL_PATH": self.streaming_local_path,
            "STREAMING_REMOTE_PATH": self.streaming_remote_path,
            "STREAMING_DATA_ROOT": self.streaming_data_root,
            "STREAMING_HEALTH_URL": self.streaming_health_url,
            "STREAMING_DEPLOY_COMMAND": self.streaming_deploy_command,
            "STREAMING_ROLLBACK_COMMAND": self.streaming_rollback_command,
        }

    def _help_result(self, section: str) -> PluginRenderResult:
        readme_path = Path(__file__).with_name("README.md").resolve()
        help_lines = self.help_sections()
        if section == "streaming":
            filtered = [line for line in help_lines if "streaming" in line.lower() or "@focus streaming" in line.lower() or "Guia completo" in line]
            title = "Streaming Help"
        elif section == "linux":
            filtered = [line for line in help_lines if "linux" in line.lower() or "@focus linux" in line.lower() or "Guia completo" in line]
            title = "Linux Help"
        else:
            filtered = help_lines
            title = "Server Help"
        body = "\n".join(filtered[:40] + [f"README: {readme_path}"])
        return PluginRenderResult(status="ok", title=title, body=body, data={"readme": str(readme_path)})

    @staticmethod
    def _render_subprocess_output(completed: subprocess.CompletedProcess[str]) -> str:
        parts = [part.strip() for part in [completed.stdout, completed.stderr] if part and part.strip()]
        return "\n\n".join(parts) if parts else "(no output)"

    @staticmethod
    def _parse_host_args(args: list[str]) -> list[str]:
        if not args:
            return []
        if len(args) == 2 and args[0] == "--host":
            return ["--host", args[1]]
        raise ValueError("Only `--host <ip>` is supported for this command.")

    def _parse_host_lines_args(self, args: list[str], default_lines: int) -> list[str]:
        host: str | None = None
        lines = default_lines
        index = 0
        while index < len(args):
            token = args[index]
            if token == "--host":
                if index + 1 >= len(args):
                    raise ValueError("Missing value for --host.")
                host = args[index + 1]
                index += 2
                continue
            if token == "--lines":
                if index + 1 >= len(args):
                    raise ValueError("Missing value for --lines.")
                lines = int(args[index + 1])
                index += 2
                continue
            raise ValueError(f"Unexpected token: {token}")

        parsed: list[str] = []
        if host:
            parsed.extend(["--host", host])
        parsed.extend(["--lines", str(lines)])
        return parsed

    @staticmethod
    def _parse_host_limit_args(args: list[str]) -> list[str]:
        host: str | None = None
        limit: str | None = None
        index = 0

        while index < len(args):
            token = args[index]
            if token == "--host":
                if index + 1 >= len(args):
                    raise ValueError("Missing value for --host.")
                host = args[index + 1]
                index += 2
                continue
            if token == "--limit":
                if index + 1 >= len(args):
                    raise ValueError("Missing value for --limit.")
                limit = args[index + 1]
                index += 2
                continue
            raise ValueError(f"Unexpected token: {token}")

        parsed: list[str] = []
        if host:
            parsed.extend(["--host", host])
        if limit:
            parsed.extend(["--limit", limit])
        return parsed

    @staticmethod
    def _parse_ports_args(args: list[str]) -> list[str]:
        parsed: list[str] = []
        index = 0
        while index < len(args):
            token = args[index]
            if token in {"--host", "--port", "--process"}:
                if index + 1 >= len(args):
                    raise ValueError(f"Missing value for {token}.")
                parsed.extend([token, args[index + 1]])
                index += 2
                continue
            raise ValueError(f"Unexpected token: {token}")
        return parsed

    @staticmethod
    def _parse_host_path_args(args: list[str]) -> list[str]:
        host: str | None = None
        path: str | None = None
        index = 0

        while index < len(args):
            token = args[index]
            if token == "--host":
                if index + 1 >= len(args):
                    raise ValueError("Missing value for --host.")
                host = args[index + 1]
                index += 2
                continue
            if path is None:
                path = token
                index += 1
                continue
            raise ValueError(f"Unexpected token: {token}")

        if not path:
            raise ValueError("Path is required.")

        parsed: list[str] = []
        if host:
            parsed.extend(["--host", host])
        parsed.append(path)
        return parsed

    @staticmethod
    def _parse_host_optional_path_args(args: list[str], default_path: str) -> list[str]:
        host: str | None = None
        path: str | None = None
        index = 0

        while index < len(args):
            token = args[index]
            if token == "--host":
                if index + 1 >= len(args):
                    raise ValueError("Missing value for --host.")
                host = args[index + 1]
                index += 2
                continue
            if path is None:
                path = token
                index += 1
                continue
            raise ValueError(f"Unexpected token: {token}")

        parsed: list[str] = []
        if host:
            parsed.extend(["--host", host])
        parsed.append(path or default_path)
        return parsed

    def _parse_host_lines_path_args(self, args: list[str], default_lines: int) -> list[str]:
        host: str | None = None
        lines = default_lines
        path: str | None = None
        index = 0

        while index < len(args):
            token = args[index]
            if token == "--host":
                if index + 1 >= len(args):
                    raise ValueError("Missing value for --host.")
                host = args[index + 1]
                index += 2
                continue
            if token == "--lines":
                if index + 1 >= len(args):
                    raise ValueError("Missing value for --lines.")
                lines = int(args[index + 1])
                index += 2
                continue
            if path is None:
                path = token
                index += 1
                continue
            raise ValueError(f"Unexpected token: {token}")

        if not path:
            raise ValueError("Path is required.")

        parsed: list[str] = []
        if host:
            parsed.extend(["--host", host])
        parsed.extend(["--lines", str(lines), path])
        return parsed

    def _parse_host_lines_service_args(self, args: list[str], default_lines: int) -> list[str]:
        host: str | None = None
        lines = default_lines
        service: str | None = None
        index = 0

        while index < len(args):
            token = args[index]
            if token == "--host":
                if index + 1 >= len(args):
                    raise ValueError("Missing value for --host.")
                host = args[index + 1]
                index += 2
                continue
            if token == "--lines":
                if index + 1 >= len(args):
                    raise ValueError("Missing value for --lines.")
                lines = int(args[index + 1])
                index += 2
                continue
            if service is None:
                service = token
                index += 1
                continue
            raise ValueError(f"Unexpected token: {token}")

        parsed: list[str] = []
        if host:
            parsed.extend(["--host", host])
        parsed.extend(["--lines", str(lines)])
        if service:
            parsed.append(service)
        return parsed

    @staticmethod
    def _parse_deploy_args(args: list[str]) -> list[str]:
        host: str | None = None
        confirm = False
        index = 0

        while index < len(args):
            token = args[index]
            if token == "--host":
                if index + 1 >= len(args):
                    raise ValueError("Missing value for --host.")
                host = args[index + 1]
                index += 2
                continue
            if token == "--confirm":
                confirm = True
                index += 1
                continue
            raise ValueError(f"Unexpected token: {token}")

        if not confirm:
            raise ValueError("Use `--confirm` para executar deploy remoto.")

        parsed: list[str] = []
        if host:
            parsed.extend(["--host", host])
        parsed.append("--confirm")
        return parsed

    @staticmethod
    def _parse_net_ping_args(args: list[str]) -> list[str]:
        host_override: str | None = None
        target: str | None = None
        count: str | None = None
        index = 0
        while index < len(args):
            token = args[index]
            if token == "--host":
                if index + 1 >= len(args):
                    raise ValueError("Missing value for --host.")
                host_override = args[index + 1]
                index += 2
                continue
            if token == "--count":
                if index + 1 >= len(args):
                    raise ValueError("Missing value for --count.")
                count = args[index + 1]
                index += 2
                continue
            if target is None:
                target = token
                index += 1
                continue
            raise ValueError(f"Unexpected token: {token}")
        if not target:
            raise ValueError("Ping target is required.")
        parsed: list[str] = []
        if host_override:
            parsed.extend(["--host", host_override])
        if count:
            parsed.extend(["--count", count])
        parsed.append(target)
        return parsed

    @staticmethod
    def _parse_net_curl_args(args: list[str]) -> list[str]:
        host_override: str | None = None
        url: str | None = None
        index = 0
        while index < len(args):
            token = args[index]
            if token == "--host":
                if index + 1 >= len(args):
                    raise ValueError("Missing value for --host.")
                host_override = args[index + 1]
                index += 2
                continue
            if url is None:
                url = token
                index += 1
                continue
            raise ValueError(f"Unexpected token: {token}")
        if not url:
            raise ValueError("URL is required.")
        parsed: list[str] = []
        if host_override:
            parsed.extend(["--host", host_override])
        parsed.append(url)
        return parsed

    @staticmethod
    def _parse_find_args(args: list[str]) -> list[str]:
        host_override: str | None = None
        base: str | None = None
        pattern: str | None = None
        index = 0
        while index < len(args):
            token = args[index]
            if token == "--host":
                if index + 1 >= len(args):
                    raise ValueError("Missing value for --host.")
                host_override = args[index + 1]
                index += 2
                continue
            if base is None:
                base = token
                index += 1
                continue
            if pattern is None:
                pattern = token
                index += 1
                continue
            raise ValueError(f"Unexpected token: {token}")
        if not base or not pattern:
            raise ValueError("Use `<base> <pattern>`.")
        parsed: list[str] = []
        if host_override:
            parsed.extend(["--host", host_override])
        parsed.extend([base, pattern])
        return parsed

    @staticmethod
    def _parse_backup_args(args: list[str]) -> list[str]:
        host_override: str | None = None
        path: str | None = None
        confirm = False
        index = 0
        while index < len(args):
            token = args[index]
            if token == "--host":
                if index + 1 >= len(args):
                    raise ValueError("Missing value for --host.")
                host_override = args[index + 1]
                index += 2
                continue
            if token == "--confirm":
                confirm = True
                index += 1
                continue
            if path is None:
                path = token
                index += 1
                continue
            raise ValueError(f"Unexpected token: {token}")
        if not path:
            raise ValueError("Path is required.")
        if not confirm:
            raise ValueError("Use `--confirm` para criar backup remoto.")
        parsed: list[str] = []
        if host_override:
            parsed.extend(["--host", host_override])
        parsed.extend([path, "--confirm"])
        return parsed

    @staticmethod
    def _parse_host_confirm_service_args(args: list[str]) -> list[str]:
        host_override: str | None = None
        service: str | None = None
        confirm = False
        index = 0
        while index < len(args):
            token = args[index]
            if token == "--host":
                if index + 1 >= len(args):
                    raise ValueError("Missing value for --host.")
                host_override = args[index + 1]
                index += 2
                continue
            if token == "--confirm":
                confirm = True
                index += 1
                continue
            if service is None:
                service = token
                index += 1
                continue
            raise ValueError(f"Unexpected token: {token}")
        if not confirm:
            raise ValueError("Use `--confirm` para operar o compose remotamente.")
        parsed: list[str] = []
        if host_override:
            parsed.extend(["--host", host_override])
        if service:
            parsed.append(service)
        parsed.append("--confirm")
        return parsed

    @staticmethod
    def _coerce_hosts(raw: Any) -> list[str]:
        if isinstance(raw, list):
            hosts = [str(item).strip() for item in raw if str(item).strip()]
            return hosts or ["192.168.0.110", "10.10.10.2", "169.254.54.16"]
        if isinstance(raw, str):
            hosts = [item.strip() for item in raw.split(",") if item.strip()]
            return hosts or ["192.168.0.110", "10.10.10.2", "169.254.54.16"]
        return ["192.168.0.110", "10.10.10.2", "169.254.54.16"]

    @staticmethod
    def _dict_value(values: dict[str, Any], key: str) -> dict[str, Any]:
        raw = values.get(key)
        return raw if isinstance(raw, dict) else {}


def build_plugin() -> ServerPlugin:
    return ServerPlugin()
