from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol

from agentx_cli.engine.schemas import AgentState, ParsedCommand
from agentx_cli.engine.shell.results import RenderResult


@dataclass
class AgentXPromptProfile:
    suggestions: list[str] = field(default_factory=list)
    tips: dict[str, str] = field(default_factory=dict)
    prompt_name: str = "web"
    title: str = "CLI"
    subtitle: str = ""
    tips_line: str = ""


class AgentXCliStrategy(Protocol):
    @property
    def prompt_profile(self) -> AgentXPromptProfile: ...

    def start_session(self, emit_info: Callable[[str], None]) -> None: ...

    def stop_session(self) -> None: ...

    def handle_session_input(self, text: str, state: AgentState) -> tuple[bool, RenderResult | None]: ...

    def parse_command(self, text: str) -> ParsedCommand: ...

    def resolve_implicit_command(self, text: str, state: AgentState) -> ParsedCommand | None: ...

    def execute_command(self, command: ParsedCommand, state: AgentState) -> RenderResult: ...

    def run_natural_language(self, text: str, state: AgentState) -> tuple[RenderResult, AgentState]: ...

    def help_text(self) -> RenderResult: ...

    def handle_path_input(self, text: str, state: AgentState, runtime: object) -> RenderResult | None: ...
