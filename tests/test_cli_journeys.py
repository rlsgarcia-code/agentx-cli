from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from agentx_cli.engine.browser_strategy.agentx_browser_strategy import AgentXBrowserStrategy
from agentx_cli.engine.planning import PlanningEngine
from agentx_cli.engine.runtime.session import EngineSessionRuntime
from agentx_cli.engine.schemas import AgentState
from agentx_cli.engine.shell.results import MultiBlockResult, SectionedListResult, StatusResult, TextBlockResult
from agentx_cli.engine.shell.renderer import TerminalRenderer
from agentx_cli.engine.terminal import TerminalInput
from agentx_cli.rl_ops.data import RlOpsDataService
from agentx_plugin_sdk.loader import PluginLoader
from tests.test_engine_plugin_integration import _FakeBrowserAdapter


class _AgentStub:
    def __init__(self, text: str = "stub") -> None:
        self.text = text

    def run_turn(self, user_input: str, state: AgentState):
        state.record_user_message(user_input)
        state.record_agent_message(self.text)
        state.final_response = self.text
        return TextBlockResult(text=self.text), state


def _server_runtime(tmp_path: Path) -> tuple[AgentXBrowserStrategy, EngineSessionRuntime, Path]:
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(enabled_plugin_ids=["server"])
    strategy = AgentXBrowserStrategy(browser=_FakeBrowserAdapter(), plugin_registry=registry)
    db_path = tmp_path / "planning.sqlite3"
    strategy.planning = PlanningEngine(plugin_registry=registry, db_path=db_path)
    runtime = EngineSessionRuntime(
        strategy=strategy,
        terminal=TerminalInput(strategy.prompt_profile),
        renderer=TerminalRenderer(),
        working_directory=tmp_path,
    )
    return strategy, runtime, db_path


def test_journey_server_diagnosis_generates_suggestion_and_persists_episode(tmp_path: Path) -> None:
    strategy, runtime, db_path = _server_runtime(tmp_path)
    strategy.execute_command(strategy.parse_command("@focus server"), runtime.state)
    strategy._agent = _AgentStub("host analysis complete")

    result, _ = strategy.run_natural_language("diagnostique o servidor, ele parece instavel", runtime.state)
    handled, feedback = strategy.handle_session_input("@plan accept", runtime.state)

    assert isinstance(result, MultiBlockResult)
    suggestion_blocks = [
        block
        for block in result.blocks
        if isinstance(block, SectionedListResult) and block.heading == "Próximo passo sugerido:"
    ]
    assert suggestion_blocks
    assert any(any("@server.overview" in item for item in block.items) for block in suggestion_blocks)
    assert handled is True
    assert isinstance(feedback, StatusResult)
    assert feedback.message == "Plano aceito."

    service = RlOpsDataService(db_path=db_path, scan_roots=[tmp_path])
    episodes = service.episodes(limit=10)
    assert episodes["episodes"]
    detail = service.episode_detail(runtime.state.planning.conversation_id)
    assert detail is not None
    assert detail["timeline"]
    assert detail["reward_total"] >= 1.0


def test_journey_round_override_prioritizes_streaming_over_linux_focus(tmp_path: Path) -> None:
    strategy, runtime, _ = _server_runtime(tmp_path)
    strategy.execute_command(strategy.parse_command("@focus linux"), runtime.state)
    strategy._agent = _AgentStub("override ok")

    handled, result = strategy.handle_session_input("@use streaming compare com o remoto", runtime.state)

    assert handled is True
    assert isinstance(result, MultiBlockResult)
    assert runtime.state.planning.last_suggested_action_id is not None
    assert runtime.state.planning.last_suggested_action_id.startswith("streaming:")
    assert "linux" in runtime.state.planning.last_relevant_namespaces
    assert "streaming" in runtime.state.planning.last_relevant_namespaces


def test_journey_streaming_publish_requires_confirm_then_executes_with_confirm(tmp_path: Path) -> None:
    strategy, runtime, _ = _server_runtime(tmp_path)
    plugin = next(plugin.instance for plugin in strategy.plugin_registry.active_plugins if plugin.manifest.id == "server")
    captured: dict[str, Any] = {}

    def fake_run_script(script_name: str, args: list[str]) -> subprocess.CompletedProcess[str]:
        captured["script_name"] = script_name
        captured["args"] = args
        return subprocess.CompletedProcess(
            args=["bash", script_name, *args],
            returncode=0,
            stdout="deploy ok\n",
            stderr="",
        )

    setattr(plugin, "_run_script", fake_run_script)

    error_result = strategy.execute_command(strategy.parse_command("@server.streaming.publish"), runtime.state)
    ok_result = strategy.execute_command(strategy.parse_command("@server.streaming.publish --confirm"), runtime.state)

    assert isinstance(error_result, MultiBlockResult)
    assert any(isinstance(block, StatusResult) and block.message == "Invalid Server Command" for block in error_result.blocks)
    assert any(isinstance(block, TextBlockResult) and "--confirm" in block.text for block in error_result.blocks)

    assert isinstance(ok_result, MultiBlockResult)
    assert any(isinstance(block, StatusResult) and block.message == "Streaming Publish" for block in ok_result.blocks)
    assert captured["script_name"] == "server_streaming_deploy.sh"
    assert "--confirm" in captured["args"]


def test_journey_streaming_focus_supports_implicit_status_command_after_nl_step(tmp_path: Path) -> None:
    strategy, runtime, db_path = _server_runtime(tmp_path)
    strategy.execute_command(strategy.parse_command("@focus streaming"), runtime.state)
    strategy._agent = _AgentStub("streaming diagnosis")
    plugin = next(plugin.instance for plugin in strategy.plugin_registry.active_plugins if plugin.manifest.id == "server")
    captured: dict[str, Any] = {}

    def fake_execute(request, runtime):
        captured["namespace"] = request.namespace
        captured["args"] = request.args
        from agentx_plugin_sdk.models import PluginRenderResult

        return PluginRenderResult(status="ok", title="Streaming Status", body="healthy", data={})

    setattr(plugin, "execute_command", fake_execute)

    strategy.run_natural_language("o streaming caiu e quero inspecionar", runtime.state)
    implicit = strategy.resolve_implicit_command("status", runtime.state)
    result = strategy.execute_command(implicit, runtime.state) if implicit is not None else None

    assert implicit is not None
    assert isinstance(result, MultiBlockResult)
    assert captured["namespace"] == "streaming"
    assert captured["args"] == ["status"]

    service = RlOpsDataService(db_path=db_path, scan_roots=[tmp_path])
    assert service.planning_runs(limit=10)["runs"]


def test_journey_linux_network_debug_flow_reflects_in_episode_and_run_views(tmp_path: Path) -> None:
    strategy, runtime, db_path = _server_runtime(tmp_path)
    strategy.execute_command(strategy.parse_command("@focus linux"), runtime.state)
    strategy._agent = _AgentStub("network debug started")

    result, _ = strategy.run_natural_language("veja a rota default e o dns do host", runtime.state)
    strategy.handle_session_input("@plan reject", runtime.state)

    assert isinstance(result, MultiBlockResult)
    assert runtime.state.planning.last_suggested_action_id is not None
    assert runtime.state.planning.last_suggested_action_id.startswith("linux:")

    service = RlOpsDataService(db_path=db_path, scan_roots=[tmp_path])
    run_detail = service.planning_run_detail(runtime.state.planning.conversation_id)
    episode_detail = service.episode_detail(runtime.state.planning.conversation_id)
    assert run_detail is not None
    assert episode_detail is not None
    assert run_detail["rejects"] >= 1
    assert episode_detail["timeline"]
