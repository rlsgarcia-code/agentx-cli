"""Plugin SDK for agentx-cli."""

from .loader import LoadedPlugin, PluginConflictError, PluginLoader, PluginRegistry
from .models import (
    PluginCommandSpec,
    PluginConfig,
    PluginExecutionRequest,
    PluginHealthStatus,
    PluginManifest,
    PluginRenderResult,
    PluginToolSpec,
)
from .protocols import AgentXPlugin

__all__ = [
    "AgentXPlugin",
    "LoadedPlugin",
    "PluginCommandSpec",
    "PluginConfig",
    "PluginExecutionRequest",
    "PluginConflictError",
    "PluginHealthStatus",
    "PluginLoader",
    "PluginManifest",
    "PluginRegistry",
    "PluginRenderResult",
    "PluginToolSpec",
]
