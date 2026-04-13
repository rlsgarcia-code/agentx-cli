from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class PluginManifest:
    id: str
    name: str
    version: str
    entrypoint: str
    strategy_targets: list[str] = field(default_factory=list)
    enabled_by_default: bool = False
    description: str = ""


@dataclass(frozen=True)
class PluginToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PluginRenderResult:
    status: str
    title: str
    body: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PluginConfig:
    values: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PluginHealthStatus:
    status: str
    summary: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PluginCommandSpec:
    name: str
    description: str


@dataclass(frozen=True)
class PluginExecutionRequest:
    raw_input: str
    command_name: str
    args: list[str] = field(default_factory=list)
    namespace: str | None = None


@dataclass(frozen=True)
class PluginUsageContextRequest:
    namespace: str
    intent: str
    raw_input: str
    focused_namespaces: list[str] = field(default_factory=list)
    mode_name: str | None = None
    relevant_namespaces: list[str] = field(default_factory=list)
    chosen_action_id: str | None = None
    candidate_action_ids: list[str] = field(default_factory=list)
