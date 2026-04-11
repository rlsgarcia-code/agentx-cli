from __future__ import annotations

import os
from pathlib import Path

from agentx_cli.config import load_config
from agentx_cli.engine.browser_strategy.agentx_browser_strategy import AgentXBrowserStrategy
from agentx_cli.engine.browser.playwright_adapter import PlaywrightBrowserAdapter
from agentx_cli.engine.runtime.session import EngineSessionRuntime
from agentx_cli.engine.shell.renderer import TerminalRenderer
from agentx_cli.engine.task_strategy.agentx_task_strategy import AgentXTaskStrategy
from agentx_cli.engine.terminal import TerminalInput
from agentx_plugin_sdk.loader import PluginLoader, PluginRegistry


def run_agentx_cli(strategy_name: str | None = None) -> None:
    project_root = Path(__file__).resolve().parents[3]
    config = load_config(project_root=project_root)
    plugin_loader = PluginLoader(plugin_root=config.plugin_root)
    plugin_registry = plugin_loader.load(
        enabled_plugin_ids=config.enabled_plugins,
        plugin_configs=config.plugin_configs,
        disabled_plugin_ids=config.disabled_plugins,
    )
    strategy_name = (
        strategy_name
        or os.getenv("AGENTX_CLI_STRATEGY")
        or "browser"
    ).strip().lower()
    strategy = build_agentx_strategy(
        strategy_name,
        plugin_registry=plugin_registry,
        project_root=project_root,
        config_path=config.config_path,
    )
    runtime = EngineSessionRuntime(
        strategy=strategy,
        terminal=TerminalInput(strategy.prompt_profile),
        renderer=TerminalRenderer(),
        sandbox_root=config.sandbox_root,
    )
    runtime.run()


def build_agentx_strategy(
    strategy_name: str,
    plugin_registry: PluginRegistry | None = None,
    project_root: Path | None = None,
    config_path: Path | None = None,
):
    if strategy_name == "tasks":
        return AgentXTaskStrategy()
    return AgentXBrowserStrategy(
        PlaywrightBrowserAdapter(),
        plugin_registry=plugin_registry,
        project_root=project_root,
        config_path=config_path,
    )
