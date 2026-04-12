from __future__ import annotations

from pathlib import Path

from agentx_plugin_sdk.loader import PluginConflictError, PluginLoader


def test_plugin_loader_discovers_plugins_and_activates_core_shell() -> None:
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(enabled_plugin_ids=[])

    assert [plugin.manifest.id for plugin in registry.discovered_plugins] == ["apple_graph", "core_shell", "diffusion", "server"]
    assert [plugin.manifest.id for plugin in registry.active_plugins] == ["core_shell"]


def test_plugin_loader_allows_opt_out_of_default_plugin() -> None:
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(enabled_plugin_ids=[], disabled_plugin_ids=["core_shell"])

    assert [plugin.manifest.id for plugin in registry.active_plugins] == []


def test_plugin_loader_applies_plugin_config() -> None:
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(
        enabled_plugin_ids=["apple_graph"],
        plugin_configs={
            "apple_graph": {
                "base_url": "http://127.0.0.1:9999/v1.0",
                "token_env": "CUSTOM_APPLE_GRAPH_TOKEN",
            }
        },
    )

    plugin = registry.active_plugins[0].instance
    assert plugin.base_url == "http://127.0.0.1:9999/v1.0"
    assert plugin.token_env == "CUSTOM_APPLE_GRAPH_TOKEN"


def test_plugin_loader_applies_nested_server_plugin_config() -> None:
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(
        enabled_plugin_ids=["server"],
        plugin_configs={
            "server": {
                "user": "operator",
                "hosts": ["192.168.1.10", "10.10.10.2", "169.254.54.16"],
                "network": {
                    "wifi_hint_ip": "192.168.1.10",
                    "ethernet_hint_ip": "10.10.10.2",
                    "thunderbolt_hint_ip": "169.254.54.16",
                },
                "streaming": {
                    "service": "streamdeck",
                    "remote_path": "/srv/streaming",
                    "local_path": "/tmp/streaming",
                    "data_root": "/srv/data/streaming",
                    "log_lines": 55,
                },
            }
        },
    )

    plugin = next(plugin.instance for plugin in registry.active_plugins if plugin.manifest.id == "server")
    assert plugin.user == "operator"
    assert plugin.hosts == ["192.168.1.10", "10.10.10.2", "169.254.54.16"]
    assert plugin.wifi_hint_ip == "192.168.1.10"
    assert plugin.streaming_service == "streamdeck"
    assert plugin.streaming_remote_path == "/srv/streaming"
    assert plugin.streaming_log_lines == 55


def test_plugin_loader_detects_conflicting_commands(tmp_path: Path) -> None:
    plugin_root = tmp_path / "plugins"
    plugin_root.mkdir()

    alpha = plugin_root / "alpha"
    alpha.mkdir()
    (alpha / "plugin.json").write_text(
        '{"id":"alpha","name":"Alpha","version":"0.1.0","entrypoint":"plugin.py"}'
    )
    (alpha / "plugin.py").write_text(
        "\n".join(
            [
                "from agentx_plugin_sdk.models import PluginCommandSpec, PluginConfig, PluginHealthStatus",
                "class P:",
                "    id='alpha'",
                "    name='Alpha'",
                "    version='0.1.0'",
                "    def configure(self, config: PluginConfig) -> None: pass",
                "    def strategy_targets(self): return ['agentx']",
                "    def prompt_suggestions(self): return []",
                "    def prompt_tips(self): return {}",
                "    def help_sections(self): return []",
                "    def context_blocks(self): return []",
                "    def tool_specs(self): return []",
                "    def command_specs(self): return [PluginCommandSpec(name='@dup run', description='x')]",
                "    def healthcheck(self): return PluginHealthStatus(status='ok', summary='ok')",
                "def build_plugin(): return P()",
            ]
        )
    )

    beta = plugin_root / "beta"
    beta.mkdir()
    (beta / "plugin.json").write_text(
        '{"id":"beta","name":"Beta","version":"0.1.0","entrypoint":"plugin.py"}'
    )
    (beta / "plugin.py").write_text(
        "\n".join(
            [
                "from agentx_plugin_sdk.models import PluginCommandSpec, PluginConfig, PluginHealthStatus",
                "class P:",
                "    id='beta'",
                "    name='Beta'",
                "    version='0.1.0'",
                "    def configure(self, config: PluginConfig) -> None: pass",
                "    def strategy_targets(self): return ['agentx']",
                "    def prompt_suggestions(self): return []",
                "    def prompt_tips(self): return {}",
                "    def help_sections(self): return []",
                "    def context_blocks(self): return []",
                "    def tool_specs(self): return []",
                "    def command_specs(self): return [PluginCommandSpec(name='@dup run', description='x')]",
                "    def healthcheck(self): return PluginHealthStatus(status='ok', summary='ok')",
                "def build_plugin(): return P()",
            ]
        )
    )

    loader = PluginLoader(plugin_root=plugin_root)
    try:
        loader.load(enabled_plugin_ids=["alpha", "beta"])
    except PluginConflictError as exc:
        assert "Command conflict" in str(exc)
    else:
        raise AssertionError("Expected PluginConflictError")
