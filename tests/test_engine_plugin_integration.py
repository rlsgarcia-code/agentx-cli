from __future__ import annotations

from pathlib import Path
from typing import Any

from agentx_cli.config import load_file_config
from agentx_cli.engine.runtime.session import EngineSessionRuntime
from agentx_cli.engine.browser_strategy.agentx_browser_strategy import AgentXBrowserStrategy
from agentx_cli.engine.task_strategy.agentx_task_strategy import AgentXTaskStrategy
from agentx_cli.engine.schemas import AgentState
from agentx_cli.engine.shell.results import MultiBlockResult, PageSummaryResult, SectionedListResult, StatusResult, TextBlockResult
from agentx_cli.engine.shell.renderer import TerminalRenderer
from agentx_cli.engine.terminal import TerminalInput
from agentx_plugin_sdk.loader import LoadedPlugin, PluginLoader, PluginRegistry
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


def test_engine_strategy_dispatches_namespaced_plugin_command() -> None:
    server, base_url = _start_server()
    try:
        strategy = AgentXBrowserStrategy(
            browser=_FakeBrowserAdapter(),
            plugin_registry=_plugin_registry(base_url),
        )
        state = AgentState()
        command = strategy.parse_command("@diffusion.models")

        assert command.kind == "plugin_command"
        result = strategy.execute_command(command, state)

        assert isinstance(result, MultiBlockResult)
        assert any(isinstance(block, StatusResult) and block.message == "Diffusion Models" for block in result.blocks)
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


def test_engine_runtime_supports_basal_slash_directory_listing_in_tasks_strategy(tmp_path: Path) -> None:
    (tmp_path / "alpha.txt").write_text("alpha")
    (tmp_path / "beta").mkdir()

    strategy = AgentXTaskStrategy()
    runtime = EngineSessionRuntime(
        strategy=strategy,
        terminal=TerminalInput(strategy.prompt_profile),
        renderer=TerminalRenderer(),
        working_directory=tmp_path,
    )

    result = runtime._handle_basal_path_input("/")

    assert isinstance(result, MultiBlockResult)
    assert any(isinstance(block, StatusResult) and block.message == "Slash Navigator" for block in result.blocks)
    assert any(
        isinstance(block, SectionedListResult)
        and any("alpha.txt" in item for item in block.items)
        and any("beta/" in item for item in block.items)
        for block in result.blocks
    )
    assert runtime.state.slash_navigator.active is True


def test_engine_runtime_slash_root_uses_configured_sandbox_root(tmp_path: Path) -> None:
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()
    (sandbox / "inside.txt").write_text("inside")
    (tmp_path / "outside.txt").write_text("outside")
    strategy = AgentXTaskStrategy()
    runtime = EngineSessionRuntime(
        strategy=strategy,
        terminal=TerminalInput(strategy.prompt_profile),
        renderer=TerminalRenderer(),
        working_directory=sandbox,
        sandbox_root=sandbox,
    )

    result = runtime._handle_basal_path_input("/")

    assert isinstance(result, MultiBlockResult)
    assert any(isinstance(block, StatusResult) and block.message == "Slash Navigator" for block in result.blocks)
    assert any(
        isinstance(block, SectionedListResult)
        and any("inside.txt" in item for item in block.items)
        and all("outside.txt" not in item for item in block.items)
        for block in result.blocks
    )


def test_engine_runtime_slash_navigator_can_select_file_and_attach(tmp_path: Path) -> None:
    (tmp_path / "alpha.txt").write_text("alpha beta")
    strategy = AgentXTaskStrategy()
    runtime = EngineSessionRuntime(
        strategy=strategy,
        terminal=TerminalInput(strategy.prompt_profile),
        renderer=TerminalRenderer(),
        working_directory=tmp_path,
    )

    runtime._open_slash_navigator(tmp_path)
    handled, result = runtime._handle_slash_navigator_input("1")

    assert handled is True
    assert isinstance(result, MultiBlockResult)
    assert any(isinstance(block, StatusResult) and block.message == "File Attached" for block in result.blocks)
    assert runtime.state.conversation.last_user_message == "[file:alpha.txt 2tokens]"
    assert runtime.state.slash_navigator.active is False


def test_engine_runtime_slash_navigator_can_enter_directory(tmp_path: Path) -> None:
    (tmp_path / "folder").mkdir()
    (tmp_path / "folder" / "nested.txt").write_text("nested")
    strategy = AgentXTaskStrategy()
    runtime = EngineSessionRuntime(
        strategy=strategy,
        terminal=TerminalInput(strategy.prompt_profile),
        renderer=TerminalRenderer(),
        working_directory=tmp_path,
    )

    runtime._open_slash_navigator(tmp_path)
    handled, result = runtime._handle_slash_navigator_input("1")

    assert handled is True
    assert isinstance(result, MultiBlockResult)
    assert any(isinstance(block, StatusResult) and block.message == "Slash Navigator" for block in result.blocks)
    assert runtime.state.slash_navigator.active is True
    assert runtime.state.slash_navigator.current_path == str((tmp_path / "folder").resolve())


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


def test_engine_strategy_supports_namespaced_web_commands() -> None:
    strategy = AgentXBrowserStrategy(browser=_FakeBrowserAdapter())
    state = AgentState()

    command = strategy.parse_command("@web.goto https://example.com")
    result = strategy.execute_command(command, state)

    assert command.kind == "browser_command"
    assert command.command == "goto"
    assert isinstance(result, PageSummaryResult)
    assert result.prefix == "Navigated"


def test_engine_strategy_rejects_legacy_web_alias_by_default() -> None:
    strategy = AgentXBrowserStrategy(browser=_FakeBrowserAdapter())
    try:
        strategy.parse_command("@goto https://example.com")
    except ValueError as exc:
        assert "@web.goto https://example.com" in str(exc)
        assert "were removed" in str(exc)
    else:
        raise AssertionError("Expected legacy browser alias to be rejected by default")


def test_engine_help_mentions_deprecated_browser_aliases() -> None:
    strategy = AgentXBrowserStrategy(browser=_FakeBrowserAdapter())

    result = strategy.help_text()

    if isinstance(result, MultiBlockResult):
        rendered_sections = [block for block in result.blocks if isinstance(block, (TextBlockResult, SectionedListResult))]
        joined = "\n".join(
            block.text if isinstance(block, TextBlockResult) else "\n".join(block.items)
            for block in rendered_sections
        )
    else:
        assert isinstance(result, TextBlockResult)
        joined = result.text
    assert "Aliases legados removidos" in joined
    assert "@goto <url> -> use @web.goto <url>" in joined


def test_engine_strategy_can_focus_web_and_resolve_implicit_commands() -> None:
    strategy = AgentXBrowserStrategy(browser=_FakeBrowserAdapter())
    state = AgentState()

    focus_result = strategy.execute_command(strategy.parse_command("@focus web"), state)
    implicit = strategy.resolve_implicit_command("goto https://example.com", state)

    assert isinstance(focus_result, StatusResult)
    assert focus_result.message == "Focus set: web"
    assert implicit is not None
    assert implicit.kind == "browser_command"
    assert implicit.command == "goto"
    assert "goto https://example.com" in strategy.prompt_profile.suggestions


def test_engine_strategy_applies_mode_research() -> None:
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(enabled_plugin_ids=[])
    strategy = AgentXBrowserStrategy(browser=_FakeBrowserAdapter(), plugin_registry=registry)
    state = AgentState()

    result = strategy.execute_command(strategy.parse_command("@mode research"), state)

    assert isinstance(result, StatusResult)
    assert result.message == "Mode `research` enabled: web, shell"
    assert state.focus.active_namespaces == ["web", "shell"]
    assert state.focus.mode_name == "research"


def test_engine_strategy_can_focus_shell_and_resolve_implicit_plugin_commands(tmp_path: Path) -> None:
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(enabled_plugin_ids=[])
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

    strategy.execute_command(strategy.parse_command("@focus shell"), runtime.state)
    implicit = strategy.resolve_implicit_command("ls", runtime.state)
    result = strategy.execute_command(implicit, runtime.state) if implicit is not None else None

    assert implicit is not None
    assert implicit.kind == "plugin_command"
    assert isinstance(result, MultiBlockResult)
    assert any(isinstance(block, StatusResult) and block.message == "Directory Listing" for block in result.blocks)
    assert "ls" in strategy.prompt_profile.suggestions


def test_engine_strategy_prioritizes_focused_plugins_for_natural_language() -> None:
    calls: list[str] = []

    class _Plugin:
        def __init__(self, namespace: str, response: str) -> None:
            self._namespace = namespace
            self._response = response

        def namespace(self) -> str:
            return self._namespace

        def focus_commands(self) -> list[str]:
            return []

        def handle_natural_language(self, text: str, runtime: object):
            calls.append(self._namespace)
            return None if self._response == "none" else type("R", (), {"status": "ok", "title": self._response, "body": self._response, "data": {}})()

    webish = LoadedPlugin(
        manifest=type("M", (), {"id": "first"})(),
        instance=_Plugin("shell", "none"),
        root_path=Path("."),
    )
    focused = LoadedPlugin(
        manifest=type("M", (), {"id": "second"})(),
        instance=_Plugin("diffusion", "focused"),
        root_path=Path("."),
    )
    strategy = AgentXBrowserStrategy(
        browser=_FakeBrowserAdapter(),
        plugin_registry=PluginRegistry(discovered_plugins=[webish, focused], active_plugins=[webish, focused]),
    )
    state = AgentState()
    state.focus.active_namespaces = ["diffusion"]

    result = strategy._handle_plugin_natural_language("gere uma imagem", state)

    assert result is not None
    assert calls == ["diffusion"]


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
        isinstance(block, SectionedListResult) and any("core_shell [shell]: active, default-on" in item for item in block.items)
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
