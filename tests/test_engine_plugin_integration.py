from __future__ import annotations

from pathlib import Path
from typing import Any

from agentx_cli.config import load_file_config
from agentx_cli.engine.runtime.session import EngineSessionRuntime
from agentx_cli.engine.browser_strategy.agentx_browser_strategy import AgentXBrowserStrategy
from agentx_cli.engine.schemas import AgentState
from agentx_cli.engine.shell.results import MultiBlockResult, SectionedListResult, StatusResult, TextBlockResult
from agentx_cli.engine.shell.renderer import TerminalRenderer
from agentx_cli.engine.terminal import TerminalInput
from agentx_plugin_sdk.loader import PluginLoader
from tests.test_diffusion_plugin import _start_server


class _FakeBrowserAdapter:
    def open_browser(self) -> dict[str, Any]:
        return {"success": True, "browser_open": True}

    def goto_url(self, url: str) -> dict[str, Any]:
        return {"success": True, "url": url, "title": "Fake"}

    def click(self, target: str) -> dict[str, Any]:
        return {"success": True, "target": target}

    def type_text(self, target: str, text: str) -> dict[str, Any]:
        return {"success": True, "target": target, "typed_text": text}

    def press_key(self, key: str) -> dict[str, Any]:
        return {"success": True, "key": key}

    def scroll(self, direction: str, amount: int | None = None) -> dict[str, Any]:
        return {"success": True, "direction": direction, "amount": amount}

    def extract_page_text(self) -> dict[str, Any]:
        return {"success": True, "text": "fake"}

    def list_interactive_elements(self) -> dict[str, Any]:
        return {"success": True, "elements": []}

    def get_page_metadata(self) -> dict[str, Any]:
        return {"success": True, "url": "http://example.com", "title": "Fake"}

    def go_back(self) -> dict[str, Any]:
        return {"success": True, "url": "http://example.com", "title": "Fake"}

    def start_recording(self, on_event=None) -> dict[str, Any]:
        return {"success": True}

    def stop_recording(self) -> dict[str, Any]:
        return {"success": True, "raw_events": [], "normalized_steps": []}

    def set_recording_event_callback(self, callback) -> None:
        return None

    def close(self, raise_on_error: bool = True) -> None:
        return None


def _plugin_registry(base_url: str):
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    return loader.load(
        enabled_plugin_ids=["diffusion"],
        plugin_configs={"diffusion": {"base_url": base_url, "output_dir": "/tmp/agentx-tests"}},
    )


def test_engine_strategy_dispatches_plugin_command() -> None:
    server, base_url = _start_server()
    try:
        strategy = AgentXBrowserStrategy(
            browser=_FakeBrowserAdapter(),
            plugin_registry=_plugin_registry(base_url),
        )
        state = AgentState()
        command = strategy.parse_command("@diffusion models")

        assert command.kind == "plugin_command"
        result = strategy.execute_command(command, state)

        assert isinstance(result, MultiBlockResult)
        assert any(isinstance(block, StatusResult) and block.message == "Diffusion Models" for block in result.blocks)
        assert any(isinstance(block, TextBlockResult) and "flux.1-dev" in block.text for block in result.blocks)
    finally:
        server.shutdown()


def test_engine_strategy_routes_nl_to_plugin_before_agent() -> None:
    server, base_url = _start_server()
    try:
        strategy = AgentXBrowserStrategy(
            browser=_FakeBrowserAdapter(),
            plugin_registry=_plugin_registry(base_url),
        )
        state = AgentState()
        result, next_state = strategy.run_natural_language("liste os modelos de difusão disponíveis", state)

        assert isinstance(result, MultiBlockResult)
        assert any(isinstance(block, StatusResult) and block.message == "Diffusion Models" for block in result.blocks)
        assert any(
            isinstance(block, SectionedListResult) and "count: 2" in block.items
            for block in result.blocks
        )
        assert next_state.final_response is not None
        assert "flux.1-dev" in next_state.final_response
    finally:
        server.shutdown()


def test_engine_runtime_supports_slash_file_attachment(tmp_path: Path) -> None:
    note = tmp_path / "note.md"
    note.write_text("alpha beta gamma")

    strategy = AgentXBrowserStrategy(browser=_FakeBrowserAdapter())
    runtime = EngineSessionRuntime(
        strategy=strategy,
        terminal=TerminalInput(strategy.prompt_profile),
        renderer=TerminalRenderer(),
        working_directory=tmp_path,
    )

    result = strategy.handle_path_input("/note.md", runtime.state, runtime)

    assert isinstance(result, MultiBlockResult)
    text_blocks = [block for block in result.blocks if isinstance(block, TextBlockResult)]
    assert any("[file:note.md 3tokens]" in block.text for block in text_blocks)
    assert runtime.state.conversation.last_user_message == "[file:note.md 3tokens]"


def test_engine_runtime_expands_embedded_file_reference_for_agent_input(tmp_path: Path) -> None:
    guide = tmp_path / "guide.md"
    guide.write_text("one two three four")

    strategy = AgentXBrowserStrategy(browser=_FakeBrowserAdapter())
    captured: dict[str, str] = {}

    class _AgentStub:
        def run_turn(self, user_input: str, state: AgentState):
            captured["user_input"] = user_input
            state.record_user_message(user_input)
            state.record_agent_message("stub")
            state.final_response = "stub"
            return TextBlockResult(text="stub"), state

    strategy._agent = _AgentStub()
    runtime = EngineSessionRuntime(
        strategy=strategy,
        terminal=TerminalInput(strategy.prompt_profile),
        renderer=TerminalRenderer(),
        working_directory=tmp_path,
    )

    strategy.run_natural_language("resuma /guide.md para mim", runtime.state)

    assert captured["user_input"] == "resuma [file:guide.md 4tokens] para mim"


def test_engine_strategy_dispatches_core_shell_plugin_command(tmp_path: Path) -> None:
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(enabled_plugin_ids=["core_shell"])

    strategy = AgentXBrowserStrategy(
        browser=_FakeBrowserAdapter(),
        plugin_registry=registry,
    )
    runtime = EngineSessionRuntime(
        strategy=strategy,
        terminal=TerminalInput(strategy.prompt_profile),
        renderer=TerminalRenderer(),
        working_directory=tmp_path,
    )
    command = strategy.parse_command("@core_shell ls")
    result = strategy.execute_command(command, runtime.state)

    assert isinstance(result, MultiBlockResult)
    assert any(isinstance(block, StatusResult) and block.message == "Directory Listing" for block in result.blocks)


def test_engine_strategy_lists_plugins(tmp_path: Path) -> None:
    config_path = tmp_path / "agentx_cli.toml"
    config_path.write_text(
        "\n".join(
            [
                "[plugins]",
                "enabled = []",
                "",
                "[plugins.diffusion]",
                'base_url = "http://127.0.0.1:8000"',
                "timeout_seconds = 120",
                "",
            ]
        )
    )
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(enabled_plugin_ids=[])
    strategy = AgentXBrowserStrategy(
        browser=_FakeBrowserAdapter(),
        plugin_registry=registry,
        project_root=project_root,
        config_path=config_path,
    )

    command = strategy.parse_command("@plugins list")
    result = strategy.execute_command(command, AgentState())

    assert command.kind == "plugin_manager_command"
    assert isinstance(result, MultiBlockResult)
    assert any(isinstance(block, StatusResult) and block.message == "Plugins" for block in result.blocks)
    assert any(
        isinstance(block, SectionedListResult) and any("core_shell: active, default-on" in item for item in block.items)
        for block in result.blocks
    )


def test_engine_strategy_can_enable_plugin_via_plugins_command(tmp_path: Path) -> None:
    config_path = tmp_path / "agentx_cli.toml"
    config_path.write_text(
        "\n".join(
            [
                "[plugins]",
                "enabled = []",
                "",
                "[plugins.diffusion]",
                'base_url = "http://127.0.0.1:8000"',
                "timeout_seconds = 120",
                "",
            ]
        )
    )
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(enabled_plugin_ids=[])
    strategy = AgentXBrowserStrategy(
        browser=_FakeBrowserAdapter(),
        plugin_registry=registry,
        project_root=project_root,
        config_path=config_path,
    )

    result = strategy.execute_command(strategy.parse_command("@plugins enable diffusion"), AgentState())
    updated = load_file_config(config_path)

    assert isinstance(result, StatusResult)
    assert result.message == "Plugin `diffusion` enabled."
    assert "diffusion" in updated["plugins"]["enabled"]
    assert {plugin.manifest.id for plugin in strategy.plugin_registry.active_plugins} == {"core_shell", "diffusion"}


def test_engine_strategy_can_disable_default_plugin_via_plugins_command(tmp_path: Path) -> None:
    config_path = tmp_path / "agentx_cli.toml"
    config_path.write_text("[plugins]\nenabled = []\n")
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(enabled_plugin_ids=[])
    strategy = AgentXBrowserStrategy(
        browser=_FakeBrowserAdapter(),
        plugin_registry=registry,
        project_root=project_root,
        config_path=config_path,
    )

    result = strategy.execute_command(strategy.parse_command("@plugins disable core_shell"), AgentState())
    updated = load_file_config(config_path)

    assert isinstance(result, StatusResult)
    assert result.message == "Plugin `core_shell` disabled."
    assert "core_shell" in updated["plugins"]["disabled"]
    assert {plugin.manifest.id for plugin in strategy.plugin_registry.active_plugins} == set()
