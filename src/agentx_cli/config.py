from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


DEFAULT_CONFIG_PATH = "agentx_cli.toml"


@dataclass(frozen=True)
class AgentXCliConfig:
    config_path: Path
    plugin_root: Path
    enabled_plugins: list[str]
    disabled_plugins: list[str]
    plugin_configs: dict[str, dict[str, Any]] = field(default_factory=dict)


def _load_file_config(config_path: Path) -> dict[str, Any]:
    if not config_path.exists():
        return {}
    return tomllib.loads(config_path.read_text())


def load_file_config(config_path: Path) -> dict[str, Any]:
    return _load_file_config(config_path)


def load_config(project_root: Path | None = None, config_path: Path | None = None) -> AgentXCliConfig:
    root = project_root or Path(__file__).resolve().parents[2]
    resolved_config_path = config_path or (root / DEFAULT_CONFIG_PATH)
    file_config = _load_file_config(resolved_config_path)
    plugins_config = file_config.get("plugins", {})
    file_enabled = list(plugins_config.get("enabled", []))
    file_disabled = list(plugins_config.get("disabled", []))

    raw_enabled = os.getenv("AGENTX_CLI_PLUGINS", "")
    env_enabled = [item.strip() for item in raw_enabled.split(",") if item.strip()]
    raw_disabled = os.getenv("AGENTX_CLI_DISABLED_PLUGINS", "")
    env_disabled = [item.strip() for item in raw_disabled.split(",") if item.strip()]
    enabled_plugins = env_enabled or file_enabled
    disabled_plugins = env_disabled or file_disabled

    plugin_settings = {
        key: value
        for key, value in plugins_config.items()
        if key not in {"enabled", "disabled"} and isinstance(value, dict)
    }

    return AgentXCliConfig(
        config_path=resolved_config_path,
        plugin_root=root / "plugins",
        enabled_plugins=enabled_plugins,
        disabled_plugins=disabled_plugins,
        plugin_configs=plugin_settings,
    )


def set_plugin_activation(config_path: Path, plugin_id: str, enabled: bool) -> None:
    config = _load_file_config(config_path)
    plugins = config.setdefault("plugins", {})
    enabled_list = list(plugins.get("enabled", []))
    disabled_list = list(plugins.get("disabled", []))

    if enabled:
        if plugin_id not in enabled_list:
            enabled_list.append(plugin_id)
        disabled_list = [item for item in disabled_list if item != plugin_id]
    else:
        enabled_list = [item for item in enabled_list if item != plugin_id]
        if plugin_id not in disabled_list:
            disabled_list.append(plugin_id)

    plugins["enabled"] = enabled_list
    if disabled_list:
        plugins["disabled"] = disabled_list
    elif "disabled" in plugins:
        del plugins["disabled"]

    config_path.write_text(_dump_toml(config))


def _dump_toml(data: dict[str, Any]) -> str:
    lines: list[str] = []
    plugins = data.get("plugins", {})
    if plugins:
        lines.append("[plugins]")
        for key in ("enabled", "disabled"):
            if key in plugins:
                lines.append(f"{key} = {_dump_toml_value(plugins[key])}")
        lines.append("")
        for key, value in plugins.items():
            if key in {"enabled", "disabled"} or not isinstance(value, dict):
                continue
            lines.append(f"[plugins.{key}]")
            for item_key, item_value in value.items():
                lines.append(f"{item_key} = {_dump_toml_value(item_value)}")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _dump_toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        inner = ", ".join(_dump_toml_value(item) for item in value)
        return f"[{inner}]"
    escaped = str(value).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'
