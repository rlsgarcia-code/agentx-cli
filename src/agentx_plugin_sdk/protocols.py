from __future__ import annotations

from typing import Protocol

from .models import (
    PluginCommandSpec,
    PluginConfig,
    PluginExecutionRequest,
    PluginHealthStatus,
    PluginRenderResult,
    PluginToolSpec,
)


class AgentXPlugin(Protocol):
    id: str
    name: str
    version: str

    def namespace(self) -> str: ...

    def focus_commands(self) -> list[str]: ...

    def configure(self, config: PluginConfig) -> None: ...

    def strategy_targets(self) -> list[str]: ...

    def prompt_suggestions(self) -> list[str]: ...

    def prompt_tips(self) -> dict[str, str]: ...

    def help_sections(self) -> list[str]: ...

    def context_blocks(self) -> list[str]: ...

    def tool_specs(self) -> list[PluginToolSpec]: ...

    def command_specs(self) -> list[PluginCommandSpec]: ...

    def healthcheck(self) -> PluginHealthStatus: ...

    def execute_command(self, request: PluginExecutionRequest, runtime: object) -> PluginRenderResult: ...

    def handle_natural_language(self, text: str, runtime: object) -> PluginRenderResult | None: ...
