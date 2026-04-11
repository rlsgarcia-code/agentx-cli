from __future__ import annotations

import importlib.util
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .models import PluginCommandSpec, PluginConfig, PluginManifest, PluginToolSpec


@dataclass(frozen=True)
class LoadedPlugin:
    manifest: PluginManifest
    instance: object
    root_path: Path


@dataclass
class PluginRegistry:
    discovered_plugins: list[LoadedPlugin] = field(default_factory=list)
    active_plugins: list[LoadedPlugin] = field(default_factory=list)


class PluginConflictError(RuntimeError):
    """Raised when active plugins declare conflicting command or tool names."""


class PluginLoader:
    def __init__(self, plugin_root: Path) -> None:
        self.plugin_root = plugin_root

    def load(
        self,
        enabled_plugin_ids: list[str],
        plugin_configs: dict[str, dict] | None = None,
        disabled_plugin_ids: list[str] | None = None,
    ) -> PluginRegistry:
        discovered: list[LoadedPlugin] = []
        active: list[LoadedPlugin] = []
        configs = plugin_configs or {}
        disabled = set(disabled_plugin_ids or [])

        if not self.plugin_root.exists():
            return PluginRegistry(discovered_plugins=[], active_plugins=[])

        for manifest_path in sorted(self.plugin_root.glob("*/plugin.json")):
            plugin = self._load_plugin(manifest_path)
            discovered.append(plugin)
            should_activate = plugin.manifest.id in enabled_plugin_ids or (
                plugin.manifest.enabled_by_default and plugin.manifest.id not in disabled
            )
            if should_activate and plugin.manifest.id not in disabled:
                self._configure_plugin(plugin, configs.get(plugin.manifest.id, {}))
                active.append(plugin)

        self._validate_active_plugins(active)
        return PluginRegistry(discovered_plugins=discovered, active_plugins=active)

    def _load_plugin(self, manifest_path: Path) -> LoadedPlugin:
        manifest_data = json.loads(manifest_path.read_text())
        manifest = PluginManifest(
            id=manifest_data["id"],
            name=manifest_data["name"],
            version=manifest_data["version"],
            entrypoint=manifest_data["entrypoint"],
            strategy_targets=list(manifest_data.get("strategy_targets", [])),
            enabled_by_default=bool(manifest_data.get("enabled_by_default", False)),
            description=str(manifest_data.get("description", "")),
        )
        root_path = manifest_path.parent
        entrypoint_path = root_path / manifest.entrypoint
        module_name = f"agentx_plugin_{manifest.id}"
        spec = importlib.util.spec_from_file_location(module_name, entrypoint_path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Could not load plugin entrypoint: {entrypoint_path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
        if not hasattr(module, "build_plugin"):
            raise RuntimeError(f"Plugin {manifest.id} must expose build_plugin()")
        instance = module.build_plugin()
        return LoadedPlugin(manifest=manifest, instance=instance, root_path=root_path)

    def _configure_plugin(self, plugin: LoadedPlugin, config_values: dict) -> None:
        configure = getattr(plugin.instance, "configure", None)
        if callable(configure):
            configure(PluginConfig(values=dict(config_values)))

    def _validate_active_plugins(self, active_plugins: list[LoadedPlugin]) -> None:
        seen_commands: dict[str, str] = {}
        seen_tools: dict[str, str] = {}

        for plugin in active_plugins:
            for command in self._command_specs(plugin):
                owner = seen_commands.get(command.name)
                if owner is not None:
                    raise PluginConflictError(
                        f"Command conflict for '{command.name}' between plugins '{owner}' and '{plugin.manifest.id}'"
                    )
                seen_commands[command.name] = plugin.manifest.id

            for tool in self._tool_specs(plugin):
                owner = seen_tools.get(tool.name)
                if owner is not None:
                    raise PluginConflictError(
                        f"Tool conflict for '{tool.name}' between plugins '{owner}' and '{plugin.manifest.id}'"
                    )
                seen_tools[tool.name] = plugin.manifest.id

    def _command_specs(self, plugin: LoadedPlugin) -> list[PluginCommandSpec]:
        get_specs = getattr(plugin.instance, "command_specs", None)
        if not callable(get_specs):
            return []
        return list(get_specs())

    def _tool_specs(self, plugin: LoadedPlugin) -> list[PluginToolSpec]:
        get_specs = getattr(plugin.instance, "tool_specs", None)
        if not callable(get_specs):
            return []
        return list(get_specs())
