from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agentx_cli.config import load_file_config
from agentx_cli.engine.agent_graph import AgentXLangGraphAgent
from agentx_cli.engine.planning import PlanningEngine
from agentx_cli.engine.runtime.session import EngineSessionRuntime
from agentx_cli.engine.browser_strategy.agentx_browser_strategy import AgentXBrowserStrategy
from agentx_cli.engine.task_strategy.agentx_task_strategy import AgentXTaskStrategy
from agentx_cli.engine.schemas import AgentState
from agentx_cli.engine.shell.results import MultiBlockResult, PageSummaryResult, SectionedListResult, StatusResult, TextBlockResult
from agentx_cli.engine.shell.renderer import TerminalRenderer
from agentx_cli.engine.terminal import TerminalInput
from agentx_cli.rl_ops.data import RlOpsDataService
from agentx_plugin_sdk.loader import LoadedPlugin, PluginLoader, PluginRegistry
from agentx_plugin_sdk.models import PluginRenderResult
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


def test_engine_strategy_routes_nl_to_diffusion_without_article() -> None:
    server, base_url = _start_server()
    try:
        strategy = AgentXBrowserStrategy(
            browser=_FakeBrowserAdapter(),
            plugin_registry=_plugin_registry(base_url),
        )
        state = AgentState()
        result, next_state = strategy.run_natural_language("gere imagem de um panda", state)

        assert isinstance(result, MultiBlockResult)
        assert any(isinstance(block, StatusResult) and block.message == "Image Generated" for block in result.blocks)
        assert next_state.final_response is not None
        assert "sdxl.base@main" in next_state.final_response
    finally:
        server.shutdown()


def test_langgraph_agent_answers_capabilities_without_model(monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    agent = AgentXLangGraphAgent(browser=_FakeBrowserAdapter())

    response, next_state = agent.run_turn("o que vc consegue fazer hoje?", AgentState())

    assert "@web.open" in response
    assert "@plugins list|enable|disable" in response
    assert next_state.final_response == response


def test_langgraph_agent_extracts_search_query_from_contextual_phrase(monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    agent = AgentXLangGraphAgent(browser=_FakeBrowserAdapter())
    state = AgentState()
    state.browser.browser_open = True
    state.browser.current_url = "https://www.google.com/"
    state.browser.current_title = "Google"

    _response, next_state = agent.run_turn(
        "agora na caixa de pesquisa busque por artigos que falam de autismo na fase adulta",
        state,
    )

    assert next_state.last_tool_result is not None
    assert "artigos+que+falam+de+autismo+na+fase+adulta" in str(next_state.last_tool_result.get("url"))
    assert "agora+na+caixa+de+pesquisa" not in str(next_state.last_tool_result.get("url"))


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


def test_engine_strategy_surfaces_next_step_suggestion_for_natural_language(tmp_path: Path) -> None:
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(enabled_plugin_ids=["server"])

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
    strategy.execute_command(strategy.parse_command("@focus streaming"), runtime.state)

    class _AgentStub:
        def run_turn(self, user_input: str, state: AgentState):
            state.record_user_message(user_input)
            state.record_agent_message("stub")
            state.final_response = "stub"
            return TextBlockResult(text="stub"), state

    strategy._agent = _AgentStub()

    result, _ = strategy.run_natural_language("publique a nova versão", runtime.state)

    assert isinstance(result, MultiBlockResult)
    suggestion_blocks = [
        block
        for block in result.blocks
        if isinstance(block, SectionedListResult) and block.heading == "Próximo passo sugerido:"
    ]
    assert suggestion_blocks
    assert any(
        any(item.startswith("use: @streaming.publish") for item in block.items)
        for block in suggestion_blocks
    )


def test_engine_strategy_supports_next_and_plan_feedback_controls(tmp_path: Path) -> None:
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(enabled_plugin_ids=["server"])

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
    runtime.state.planning.last_candidate_actions = [
        {
            "summary": "Verificar saude do streaming",
            "command_preview": "@streaming.health",
            "value": 3.0,
        },
        {
            "summary": "Inspecionar runtime do streaming",
            "command_preview": "@streaming.runtime",
            "value": 2.5,
        },
    ]
    runtime.state.planning.last_suggested_action_id = "streaming:streaming-overview"
    runtime.state.planning.last_suggested_command_preview = "@streaming.health"
    runtime.state.planning.last_planning_event_id = "plan-1"
    runtime.state.planning.last_execution_event_id = "exec-1"

    handled, next_result = strategy.handle_session_input("@next 2", runtime.state)
    assert handled is True
    assert isinstance(next_result, MultiBlockResult)
    assert any(isinstance(block, SectionedListResult) and block.heading == "Sugestões:" for block in next_result.blocks)

    handled, feedback_result = strategy.handle_session_input("@plan accept", runtime.state)
    assert handled is True
    assert isinstance(feedback_result, StatusResult)
    assert feedback_result.message == "Plano aceito."
    assert runtime.state.planning.last_feedback_event_id is not None


def test_engine_strategy_supports_plan_stats(tmp_path: Path) -> None:
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(enabled_plugin_ids=["server"])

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
    runtime.state.focus.active_namespaces = ["streaming"]

    class _AgentStub:
        def run_turn(self, user_input: str, state: AgentState):
            state.record_user_message(user_input)
            state.record_agent_message("stub")
            state.final_response = "stub"
            return TextBlockResult(text="stub"), state

    strategy._agent = _AgentStub()
    strategy.run_natural_language("publique a nova versao", runtime.state)
    strategy.handle_session_input("@plan accept", runtime.state)

    handled, result = strategy.handle_session_input("@plan stats", runtime.state)

    assert handled is True
    assert isinstance(result, MultiBlockResult)
    headings = [block.heading for block in result.blocks if isinstance(block, SectionedListResult)]
    assert "Resumo:" in headings
    assert "Buckets:" in headings
    assert "Feedback:" in headings


def test_engine_strategy_supports_plan_export(tmp_path: Path) -> None:
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(enabled_plugin_ids=["server"])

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
    runtime.state.focus.active_namespaces = ["streaming"]

    class _AgentStub:
        def run_turn(self, user_input: str, state: AgentState):
            state.record_user_message(user_input)
            state.record_agent_message("stub")
            state.final_response = "stub"
            return TextBlockResult(text="stub"), state

    strategy._agent = _AgentStub()
    strategy.run_natural_language("publique a nova versao", runtime.state)
    strategy.handle_session_input("@plan accept", runtime.state)

    handled, result = strategy.handle_session_input("@plan export planner_export.jsonl diverse 10", runtime.state)

    assert handled is True
    assert isinstance(result, MultiBlockResult)
    export_file = tmp_path / "planner_export.jsonl"
    assert export_file.exists()
    assert any(isinstance(block, StatusResult) and block.message == "Planner Export" for block in result.blocks)


def test_engine_strategy_supports_plan_curate(tmp_path: Path) -> None:
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(enabled_plugin_ids=["server"])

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
    runtime.state.focus.active_namespaces = ["streaming"]

    class _AgentStub:
        def run_turn(self, user_input: str, state: AgentState):
            state.record_user_message(user_input)
            state.record_agent_message("stub")
            state.final_response = "stub"
            return TextBlockResult(text="stub"), state

    strategy._agent = _AgentStub()
    strategy.run_natural_language("publique a nova versao", runtime.state)
    strategy.handle_session_input("@plan accept", runtime.state)

    handled, result = strategy.handle_session_input("@plan curate planner_datasets diverse 16", runtime.state)

    assert handled is True
    assert isinstance(result, MultiBlockResult)
    dataset_root = tmp_path / "planner_datasets"
    manifests = list(dataset_root.glob("*/manifest.json"))
    datasets = list(dataset_root.glob("*/train.jsonl"))
    assert manifests
    assert datasets
    assert any(isinstance(block, StatusResult) and block.message == "Planner Dataset Bundle" for block in result.blocks)


def test_engine_strategy_supports_plan_build(tmp_path: Path) -> None:
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(enabled_plugin_ids=["server"])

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
    runtime.state.focus.active_namespaces = ["streaming"]

    class _AgentStub:
        def run_turn(self, user_input: str, state: AgentState):
            state.record_user_message(user_input)
            state.record_agent_message("stub")
            state.final_response = "stub"
            return TextBlockResult(text="stub"), state

    strategy._agent = _AgentStub()
    strategy.run_natural_language("publique a nova versao", runtime.state)
    strategy.handle_session_input("@plan accept", runtime.state)
    strategy.handle_session_input("@plan curate planner_bundles diverse 16", runtime.state)

    handled, result = strategy.handle_session_input(
        "@plan build planner_bundles planner_training diverse ratio 0.5 latest 1",
        runtime.state,
    )

    assert handled is True
    assert isinstance(result, MultiBlockResult)
    training_root = tmp_path / "planner_training"
    manifests = list(training_root.glob("*/manifest.json"))
    train_sets = list(training_root.glob("*/train.jsonl"))
    validation_sets = list(training_root.glob("*/validation.jsonl"))
    assert manifests
    assert train_sets
    assert validation_sets
    assert any(isinstance(block, StatusResult) and block.message == "Planner Training Corpus" for block in result.blocks)


def test_engine_strategy_supports_plan_format(tmp_path: Path) -> None:
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(enabled_plugin_ids=["server"])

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
    runtime.state.focus.active_namespaces = ["streaming"]

    class _AgentStub:
        def run_turn(self, user_input: str, state: AgentState):
            state.record_user_message(user_input)
            state.record_agent_message("stub")
            state.final_response = "stub"
            return TextBlockResult(text="stub"), state

    strategy._agent = _AgentStub()
    strategy.run_natural_language("publique a nova versao", runtime.state)
    strategy.handle_session_input("@plan accept", runtime.state)
    strategy.handle_session_input("@plan curate planner_bundles diverse 16", runtime.state)
    strategy.handle_session_input("@plan build planner_bundles planner_training diverse ratio 0.5 latest 1", runtime.state)

    handled, result = strategy.handle_session_input(
        "@plan format planner_training planner_targets next_step accept_reject action_ranking",
        runtime.state,
    )

    assert handled is True
    assert isinstance(result, MultiBlockResult)
    targets_root = tmp_path / "planner_targets"
    manifests = list(targets_root.glob("*/manifest.json"))
    assert manifests
    assert list(targets_root.glob("*/next_step_train.jsonl"))
    assert list(targets_root.glob("*/accept_reject_train.jsonl"))
    assert list(targets_root.glob("*/action_ranking_train.jsonl"))
    assert any(isinstance(block, StatusResult) and block.message == "Planner Training Targets" for block in result.blocks)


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


def test_engine_strategy_direct_plugin_command_creates_planning_turn(tmp_path: Path) -> None:
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(enabled_plugin_ids=["server"])

    strategy = AgentXBrowserStrategy(
        browser=_FakeBrowserAdapter(),
        plugin_registry=registry,
    )
    strategy.planning = PlanningEngine(plugin_registry=registry, db_path=tmp_path / "planning.sqlite3")
    runtime = EngineSessionRuntime(
        strategy=strategy,
        terminal=TerminalInput(strategy.prompt_profile),
        renderer=TerminalRenderer(),
        working_directory=tmp_path,
    )
    plugin = next(plugin.instance for plugin in registry.active_plugins if plugin.manifest.id == "server")

    def fake_execute(request, runtime):
        return PluginRenderResult(status="ok", title="Streaming Health", body="streaming ok", data={})

    setattr(plugin, "execute_command", fake_execute)

    command = strategy.parse_command("@streaming.health")
    result = strategy.execute_command(command, runtime.state)

    assert isinstance(result, MultiBlockResult)
    assert runtime.state.conversation.messages[-2].content == "@streaming.health"
    assert runtime.state.conversation.messages[-1].content.endswith("streaming ok")
    assert runtime.state.planning.last_selection_origin == "user_direct"

    detail_service = RlOpsDataService(db_path=strategy.planning.store.db_path)
    run_detail = detail_service.planning_run_detail(runtime.state.planning.conversation_id)
    assert run_detail is not None
    planning_events = [item for item in run_detail["timeline"] if item["event_kind"] == "planning"]
    assert planning_events
    chosen_action = json.loads(planning_events[-1]["payload"]["chosen_action"])
    assert chosen_action["selection_origin"] == "user_direct"


def test_engine_strategy_focused_implicit_command_creates_direct_planning_turn(tmp_path: Path) -> None:
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(enabled_plugin_ids=["server"])

    strategy = AgentXBrowserStrategy(
        browser=_FakeBrowserAdapter(),
        plugin_registry=registry,
    )
    strategy.planning = PlanningEngine(plugin_registry=registry, db_path=tmp_path / "planning.sqlite3")
    runtime = EngineSessionRuntime(
        strategy=strategy,
        terminal=TerminalInput(strategy.prompt_profile),
        renderer=TerminalRenderer(),
        working_directory=tmp_path,
    )
    plugin = next(plugin.instance for plugin in registry.active_plugins if plugin.manifest.id == "server")

    def fake_execute(request, runtime):
        return PluginRenderResult(status="ok", title="Streaming Health", body="streaming ok", data={})

    setattr(plugin, "execute_command", fake_execute)

    strategy.execute_command(strategy.parse_command("@focus streaming"), runtime.state)
    implicit = strategy.resolve_implicit_command("health", runtime.state)
    assert implicit is not None
    strategy.execute_command(implicit, runtime.state)

    assert runtime.state.planning.last_selection_origin == "focused_implicit"
    service = RlOpsDataService(db_path=strategy.planning.store.db_path)
    replay = service.replay_buffer(limit=5)
    assert replay["transitions"]
    detail = service.replay_transition_detail(replay["transitions"][0]["replay_id"])
    assert detail is not None
    assert detail["action_t"]["selection_origin"] == "focused_implicit"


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


def test_engine_strategy_dispatches_server_streaming_subpackage_command() -> None:
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(enabled_plugin_ids=["server"])
    strategy = AgentXBrowserStrategy(browser=_FakeBrowserAdapter(), plugin_registry=registry)
    captured: dict[str, object] = {}

    plugin = next(plugin.instance for plugin in registry.active_plugins if plugin.manifest.id == "server")

    def fake_execute(request, runtime):
        captured["request"] = request
        return PluginRenderResult(status="ok", title="Streaming Diagnose", body="done", data={})

    setattr(plugin, "execute_command", fake_execute)
    command = strategy.parse_command("@server.streaming.diagnose --lines 40")
    result = strategy.execute_command(command, AgentState())

    assert command.kind == "plugin_command"
    assert isinstance(result, MultiBlockResult)
    assert any(isinstance(block, StatusResult) and block.message == "Streaming Diagnose" for block in result.blocks)
    request = captured["request"]
    assert request.args == ["streaming.diagnose", "--lines", "40"]
    assert request.namespace == "server"


def test_engine_strategy_can_focus_streaming_and_resolve_implicit_commands(tmp_path: Path) -> None:
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(enabled_plugin_ids=["server"])
    strategy = AgentXBrowserStrategy(browser=_FakeBrowserAdapter(), plugin_registry=registry)
    runtime = EngineSessionRuntime(
        strategy=strategy,
        terminal=TerminalInput(strategy.prompt_profile),
        renderer=TerminalRenderer(),
        working_directory=tmp_path,
    )
    captured: dict[str, object] = {}

    plugin = next(plugin.instance for plugin in registry.active_plugins if plugin.manifest.id == "server")

    def fake_execute(request, runtime):
        captured["request"] = request
        return PluginRenderResult(status="ok", title="Streaming Status", body="ok", data={})

    setattr(plugin, "execute_command", fake_execute)
    focus_result = strategy.execute_command(strategy.parse_command("@focus streaming"), runtime.state)
    implicit = strategy.resolve_implicit_command("status", runtime.state)
    result = strategy.execute_command(implicit, runtime.state) if implicit is not None else None

    assert isinstance(focus_result, StatusResult)
    assert focus_result.message == "Focus set: streaming"
    assert implicit is not None
    assert implicit.kind == "plugin_command"
    assert isinstance(result, MultiBlockResult)
    assert any(isinstance(block, StatusResult) and block.message == "Streaming Status" for block in result.blocks)
    request = captured["request"]
    assert request.namespace == "streaming"
    assert request.args == ["status"]
    assert "status" in strategy.prompt_profile.suggestions


def test_engine_strategy_includes_plugin_prompt_tips_for_namespaced_commands() -> None:
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(enabled_plugin_ids=["server"])
    strategy = AgentXBrowserStrategy(browser=_FakeBrowserAdapter(), plugin_registry=registry)

    strategy._refresh_skill_suggestions()
    strategy._refresh_prompt_tips()

    assert strategy.prompt_profile.tips["@server.overview"] == "Resume o estado operacional do host: saude, rede e servicos criticos."
    assert strategy.prompt_profile.tips["@server.streaming.health"] == "Checa systemd, compose e um endpoint HTTP de health se configurado."
    assert strategy.prompt_profile.tips["@linux.net.summary"] == "Mostra interfaces principais, rotas e DNS efetivo do host."


def test_engine_strategy_includes_plugin_prompt_tips_for_focused_commands(tmp_path: Path) -> None:
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(enabled_plugin_ids=["server"])
    strategy = AgentXBrowserStrategy(browser=_FakeBrowserAdapter(), plugin_registry=registry)
    runtime = EngineSessionRuntime(
        strategy=strategy,
        terminal=TerminalInput(strategy.prompt_profile),
        renderer=TerminalRenderer(),
        working_directory=tmp_path,
    )

    strategy.execute_command(strategy.parse_command("@focus streaming"), runtime.state)

    assert strategy.prompt_profile.tips["health"] == "Checa systemd, compose e um endpoint HTTP de health se configurado."


def test_engine_strategy_includes_plugin_prompt_tips_for_linux_focus(tmp_path: Path) -> None:
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(enabled_plugin_ids=["server"])
    strategy = AgentXBrowserStrategy(browser=_FakeBrowserAdapter(), plugin_registry=registry)
    runtime = EngineSessionRuntime(
        strategy=strategy,
        terminal=TerminalInput(strategy.prompt_profile),
        renderer=TerminalRenderer(),
        working_directory=tmp_path,
    )

    strategy.execute_command(strategy.parse_command("@focus linux"), runtime.state)

    assert strategy.prompt_profile.tips["net-summary"] == "Mostra interfaces principais, rotas e DNS efetivo do host."


def test_engine_strategy_handles_round_override_use_command(tmp_path: Path) -> None:
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(enabled_plugin_ids=["server"])
    strategy = AgentXBrowserStrategy(browser=_FakeBrowserAdapter(), plugin_registry=registry)
    runtime = EngineSessionRuntime(
        strategy=strategy,
        terminal=TerminalInput(strategy.prompt_profile),
        renderer=TerminalRenderer(),
        working_directory=tmp_path,
    )

    captured: dict[str, object] = {}

    def fake_run_natural_language(text: str, state: AgentState):
        captured["text"] = text
        captured["override"] = state.planning.round_override_namespace
        next_state = AgentState.model_validate(state.model_dump(mode="python"))
        next_state.planning.last_intent_inference = f"intent:{text}"
        return TextBlockResult(text="ok"), next_state

    setattr(strategy, "run_natural_language", fake_run_natural_language)

    handled, result = strategy.handle_session_input("@use streaming compare com o remoto", runtime.state)

    assert handled is True
    assert isinstance(result, TextBlockResult)
    assert result.text == "ok"
    assert captured["text"] == "compare com o remoto"
    assert captured["override"] == "streaming"
    assert runtime.state.planning.round_override_namespace is None
    assert runtime.state.planning.last_intent_inference == "intent:compare com o remoto"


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
    assert "@diffusion.health" in strategy.prompt_profile.suggestions
    assert "@diffusion.models" in strategy.prompt_profile.suggestions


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


def test_plugin_activation_preserves_nested_plugin_config(tmp_path: Path) -> None:
    config_path = tmp_path / "agentx_cli.toml"
    config_path.write_text(
        "\n".join(
            [
                "[plugins]",
                "enabled = []",
                "",
                "[plugins.server]",
                'user = "alien"',
                'hosts = ["192.168.0.110", "10.10.10.2", "169.254.54.16"]',
                "",
                "[plugins.server.network]",
                'wifi_hint_ip = "192.168.0.110"',
                'ethernet_hint_ip = "10.10.10.2"',
                'thunderbolt_hint_ip = "169.254.54.16"',
                "",
                "[plugins.server.streaming]",
                'service = "robflix"',
                'remote_path = "/opt/apps/robflix"',
                'local_path = "/tmp/robflix"',
                'data_root = "/srv/robflix"',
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

    result = strategy.execute_command(strategy.parse_command("@plugins enable server"), AgentState())
    updated = load_file_config(config_path)
    dumped = config_path.read_text()

    assert isinstance(result, StatusResult)
    assert result.message == "Plugin `server` enabled."
    assert "server" in updated["plugins"]["enabled"]
    assert updated["plugins"]["server"]["streaming"]["service"] == "robflix"
    assert "[plugins.server.streaming]" in dumped
