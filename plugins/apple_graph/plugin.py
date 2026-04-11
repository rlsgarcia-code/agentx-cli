from __future__ import annotations

import os
from dataclasses import dataclass

from agentx_plugin_sdk.models import (
    PluginCommandSpec,
    PluginConfig,
    PluginExecutionRequest,
    PluginHealthStatus,
    PluginRenderResult,
    PluginToolSpec,
)


@dataclass
class AppleGraphPlugin:
    id: str = "apple_graph"
    name: str = "Apple Graph Plugin"
    version: str = "0.1.0"
    base_url: str = "http://127.0.0.1:8000/v1.0"
    token_env: str = "APPLE_GRAPH_TOKEN"

    def namespace(self) -> str:
        return "apple"

    def focus_commands(self) -> list[str]:
        return ["health", "me", "capabilities"]

    def configure(self, config: PluginConfig) -> None:
        self.base_url = str(config.values.get("base_url", self.base_url))
        self.token_env = str(config.values.get("token_env", self.token_env))

    def strategy_targets(self) -> list[str]:
        return ["agentx"]

    def prompt_suggestions(self) -> list[str]:
        return [
            "liste meus eventos de hoje",
            "mostre minhas capacidades do apple graph local",
        ]

    def prompt_tips(self) -> dict[str, str]:
        return {
            "@apple.me": "Mostra a identidade operacional do serviço Apple Graph local.",
            "@apple.capabilities": "Mostra capabilities disponíveis do serviço local.",
        }

    def help_sections(self) -> list[str]:
        return [
            "@apple.health: checa a disponibilidade do serviço local.",
            "@apple.me: consulta a identidade operacional.",
            "@apple.capabilities: consulta capabilities atuais.",
            "@apple.calendar today: atalho planejado para agenda do dia.",
        ]

    def context_blocks(self) -> list[str]:
        return [
            "O plugin apple_graph integra com uma API local autenticada por bearer token para recursos pessoais do macOS.",
        ]

    def tool_specs(self) -> list[PluginToolSpec]:
        return [
            PluginToolSpec(
                name="apple_graph.health",
                description="Checa a saúde do serviço Apple Graph local.",
                input_schema={"type": "object", "properties": {}},
            ),
            PluginToolSpec(
                name="apple_graph.me",
                description="Retorna a identidade operacional do serviço Apple Graph local.",
                input_schema={"type": "object", "properties": {}},
            ),
            PluginToolSpec(
                name="apple_graph.capabilities",
                description="Retorna capabilities disponíveis no serviço Apple Graph local.",
                input_schema={"type": "object", "properties": {}},
            ),
        ]

    def command_specs(self) -> list[PluginCommandSpec]:
        return [
            PluginCommandSpec(name="@apple.health", description="Checa a saúde do serviço local."),
            PluginCommandSpec(name="@apple.me", description="Consulta a identidade operacional."),
            PluginCommandSpec(name="@apple.capabilities", description="Consulta capabilities."),
            PluginCommandSpec(name="@apple.calendar today", description="Consulta planejada para agenda do dia."),
        ]

    def healthcheck(self) -> PluginHealthStatus:
        token_present = bool(os.getenv(self.token_env))
        summary = f"apple_graph configured for {self.base_url}; token_env={self.token_env}; token_present={token_present}"
        return PluginHealthStatus(
            status="ok" if token_present else "degraded",
            summary=summary,
            data={
                "base_url": self.base_url,
                "token_env": self.token_env,
                "token_present": token_present,
            },
        )

    def execute_command(self, request: PluginExecutionRequest, runtime: object) -> PluginRenderResult:
        if not request.args:
            return PluginRenderResult(status="error", title="Missing Command", body="Expected an apple_graph subcommand.")
        subcommand = request.args[0]
        if subcommand == "health":
            health = self.healthcheck()
            return PluginRenderResult(status=health.status, title="Apple Graph Health", body=health.summary, data=health.data)
        if subcommand == "me":
            return PluginRenderResult(
                status="ok",
                title="Apple Graph Identity",
                body="HTTP client skeleton ready; identity fetch not implemented yet.",
                data={"base_url": self.base_url},
            )
        if subcommand == "capabilities":
            return PluginRenderResult(
                status="ok",
                title="Apple Graph Capabilities",
                body="Capabilities fetch not implemented yet.",
                data={"base_url": self.base_url},
            )
        return PluginRenderResult(
            status="error",
            title="Unknown apple_graph Command",
            body=subcommand,
        )


def build_plugin() -> AppleGraphPlugin:
    return AppleGraphPlugin()
