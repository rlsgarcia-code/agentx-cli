from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from agentx_cli.engine.planning import PlanningEngine
from agentx_cli.engine.schemas import AgentState
from agentx_plugin_sdk.loader import PluginLoader


def _load_registry():
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    return loader.load(enabled_plugin_ids=["server"])


def test_planning_engine_persists_conversation_and_chat_point(tmp_path: Path) -> None:
    registry = _load_registry()
    db_path = tmp_path / "planning.sqlite3"
    engine = PlanningEngine(plugin_registry=registry, db_path=db_path)
    state = AgentState()
    state.record_user_message("o streaming caiu ontem")
    state.record_agent_message("vamos investigar")

    decision = engine.plan_turn(state, "compare com o remoto e publique se estiver ok")

    assert decision.conversation_id == state.planning.conversation_id
    assert decision.chat_turn_id == 1
    assert decision.chat_message_index == 2
    assert decision.chosen_action is not None
    assert decision.chosen_action.namespace == "streaming"
    assert "streaming context:" in decision.system_context
    assert "streaming safe actions:" in decision.system_context

    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            "SELECT conversation_id, chat_turn_id, chat_message_index, intent_inference_at_t FROM planning_turns WHERE event_id = ?",
            (decision.event_id,),
        ).fetchone()

    assert row is not None
    assert row[0] == state.planning.conversation_id
    assert row[1] == 1
    assert row[2] == 2
    assert "publique" in row[3]


def test_planning_engine_records_direct_use_step(tmp_path: Path) -> None:
    registry = _load_registry()
    db_path = tmp_path / "planning.sqlite3"
    engine = PlanningEngine(plugin_registry=registry, db_path=db_path)
    state = AgentState()
    state.record_user_message("compare com o remoto antes")
    decision = engine.plan_direct_turn(
        state,
        raw_input="@streaming.publish --confirm",
        namespace="streaming",
        command_name="publish",
        selection_origin="user_direct",
    )
    state.record_user_message("@streaming.publish --confirm")
    state.record_agent_message("ok")

    engine.record_execution(
        state,
        event_type="plugin_command",
        raw_input="@streaming.publish --confirm",
        namespace="streaming",
        command_name="publish",
        result_status="ok",
        result_title="Streaming Publish",
        result_preview="ok",
    )

    assert state.planning.chat_turn_counter == 1

    with sqlite3.connect(db_path) as connection:
        planning_row = connection.execute(
            "SELECT chosen_action, candidate_actions FROM planning_turns WHERE event_id = ?",
            (decision.event_id,),
        ).fetchone()
        execution_row = connection.execute(
            "SELECT event_type, conversation_id, chat_turn_id, executed_action, reward FROM execution_events ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
        feedback_row = connection.execute(
            "SELECT feedback_kind, feedback_payload, reward FROM feedback_events ORDER BY created_at DESC LIMIT 1"
        ).fetchone()

    assert planning_row is not None
    assert json.loads(planning_row[0])["selection_origin"] == "user_direct"
    assert json.loads(planning_row[0])["selection_confidence"] == 0.25
    assert json.loads(planning_row[1])
    assert execution_row is not None
    assert execution_row[0] == "plugin_command"
    assert execution_row[1] == state.planning.conversation_id
    assert execution_row[2] == 1
    assert '"selection_origin": "user_direct"' in execution_row[3]
    assert execution_row[4] == 1.0

    assert feedback_row is not None
    assert feedback_row[0] == "implicit_follow"
    assert json.loads(feedback_row[1])["followed_suggestion"] is False
    assert feedback_row[2] == 0.0


def test_planning_engine_replay_uses_pre_and_post_state_windows(tmp_path: Path) -> None:
    registry = _load_registry()
    db_path = tmp_path / "planning.sqlite3"
    engine = PlanningEngine(plugin_registry=registry, db_path=db_path)
    state = AgentState()
    state.record_user_message("o streaming caiu")
    state.record_agent_message("vamos investigar")

    engine.plan_direct_turn(
        state,
        raw_input="@streaming.health",
        namespace="streaming",
        command_name="health",
        selection_origin="user_direct",
    )
    state.record_user_message("@streaming.health")
    state.record_agent_message("streaming ok")
    engine.record_execution(
        state,
        event_type="plugin_command",
        raw_input="@streaming.health",
        namespace="streaming",
        command_name="health",
        result_status="ok",
        result_title="Streaming Health",
        result_preview="streaming ok",
    )

    processed = engine.process_replay_backlog(limit=16)
    assert processed >= 1
    batch = engine.sample_replay_batch(batch_size=1)
    item = batch[0]
    pre_window = item.state_t["history_window_snapshot"]
    post_window = item.next_state_t["history_window_snapshot"]
    assert pre_window[-1]["content"] == "vamos investigar"
    assert all(message["content"] != "@streaming.health" for message in pre_window)
    assert any(message["content"] == "@streaming.health" for message in post_window)
    assert any(message["content"] == "streaming ok" for message in post_window)


def test_planning_engine_persists_mode_weights_from_resolver(tmp_path: Path) -> None:
    registry = _load_registry()
    db_path = tmp_path / "planning.sqlite3"
    engine = PlanningEngine(
        plugin_registry=registry,
        db_path=db_path,
        mode_namespace_weights_resolver=lambda state: {"streaming": 2.0, "linux": 0.4},
    )
    state = AgentState()
    state.focus.active_namespaces = ["streaming", "linux"]
    state.focus.mode_name = "ops"

    decision = engine.plan_turn(state, "publique e depois confira a saúde")

    assert decision.chosen_action is not None
    assert decision.chosen_action.namespace == "streaming"

    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            "SELECT mode_name, mode_namespace_weights FROM planning_turns WHERE event_id = ?",
            (decision.event_id,),
        ).fetchone()

    assert row is not None
    assert row[0] == "ops"
    assert json.loads(row[1]) == {"linux": 0.4, "streaming": 2.0}


def test_planning_engine_builds_replay_buffer_and_updates_on_explicit_feedback(tmp_path: Path) -> None:
    registry = _load_registry()
    db_path = tmp_path / "planning.sqlite3"
    engine = PlanningEngine(plugin_registry=registry, db_path=db_path)
    state = AgentState()
    state.focus.active_namespaces = ["streaming"]

    decision = engine.plan_turn(state, "publique a nova versao")
    assert decision.chosen_action is not None

    engine.record_execution(
        state,
        event_type="natural_language_turn",
        raw_input="publique a nova versao",
        namespace="streaming",
        command_name=decision.chosen_action.action_id,
        result_status="ok",
        result_title="Natural Language Response",
        result_preview="ok",
    )
    engine.record_feedback(
        state,
        feedback_kind="user_accept",
        reward=1.0,
        payload={"note": "seguiu a sugestao"},
    )

    processed = engine.process_replay_backlog(limit=16)
    assert processed >= 1

    batch = engine.sample_replay_batch(batch_size=4)
    assert batch
    item = batch[0]
    assert item.conversation_id == state.planning.conversation_id
    assert item.intent_inference_at_t
    assert item.feedback_kind == "user_accept"
    assert item.reward_t >= 2.0
    assert item.state_t["chat_turn_id"] == state.planning.chat_turn_counter
    assert item.action_t["namespace"] == "streaming"
    assert item.priority_bucket == "explicit_accept"


def test_planning_engine_supports_diverse_replay_sampling_and_stats(tmp_path: Path) -> None:
    registry = _load_registry()
    db_path = tmp_path / "planning.sqlite3"
    engine = PlanningEngine(plugin_registry=registry, db_path=db_path)
    state = AgentState()
    state.focus.active_namespaces = ["streaming"]

    decision = engine.plan_turn(state, "publique a nova versao")
    assert decision.chosen_action is not None
    engine.record_execution(
        state,
        event_type="natural_language_turn",
        raw_input="publique a nova versao",
        namespace="streaming",
        command_name=decision.chosen_action.action_id,
        result_status="ok",
        result_title="Natural Language Response",
        result_preview="ok",
    )
    engine.record_feedback(state, feedback_kind="user_accept", reward=1.0)

    decision = engine.plan_turn(state, "isso nao era o que eu queria")
    assert decision.chosen_action is not None
    engine.record_execution(
        state,
        event_type="natural_language_turn",
        raw_input="isso nao era o que eu queria",
        namespace="server",
        command_name="server.health",
        result_status="ok",
        result_title="Natural Language Response",
        result_preview="ok",
    )
    engine.record_feedback(state, feedback_kind="user_reject", reward=-1.0)

    processed = engine.process_replay_backlog(limit=32)
    assert processed >= 1

    stats = engine.replay_buffer_stats()
    assert stats["total_items"] >= 2
    assert "explicit_accept" in stats["by_bucket"]
    assert "explicit_reject" in stats["by_bucket"]

    batch = engine.sample_replay_batch(batch_size=4, strategy="diverse")
    buckets = {item.priority_bucket for item in batch}
    assert "explicit_accept" in buckets
    assert "explicit_reject" in buckets


def test_planning_engine_can_export_replay_dataset(tmp_path: Path) -> None:
    registry = _load_registry()
    db_path = tmp_path / "planning.sqlite3"
    engine = PlanningEngine(plugin_registry=registry, db_path=db_path)
    state = AgentState()
    state.focus.active_namespaces = ["streaming"]

    decision = engine.plan_turn(state, "publique a nova versao")
    assert decision.chosen_action is not None
    engine.record_execution(
        state,
        event_type="natural_language_turn",
        raw_input="publique a nova versao",
        namespace="streaming",
        command_name=decision.chosen_action.action_id,
        result_status="ok",
        result_title="Natural Language Response",
        result_preview="ok",
    )
    engine.record_feedback(state, feedback_kind="user_accept", reward=1.0)

    output_path = tmp_path / "planner_export.jsonl"
    summary = engine.export_replay_dataset(output_path, strategy="priority")

    assert summary["exported_items"] >= 1
    assert output_path.exists()
    lines = output_path.read_text().strip().splitlines()
    assert lines
    first = json.loads(lines[0])
    assert first["conversation_id"] == state.planning.conversation_id
    assert first["priority_bucket"] == "explicit_accept"


def test_planning_engine_can_curate_versioned_dataset_bundle(tmp_path: Path) -> None:
    registry = _load_registry()
    db_path = tmp_path / "planning.sqlite3"
    engine = PlanningEngine(plugin_registry=registry, db_path=db_path)
    state = AgentState()
    state.focus.active_namespaces = ["streaming"]

    decision = engine.plan_turn(state, "publique a nova versao")
    assert decision.chosen_action is not None
    engine.record_execution(
        state,
        event_type="natural_language_turn",
        raw_input="publique a nova versao",
        namespace="streaming",
        command_name=decision.chosen_action.action_id,
        result_status="ok",
        result_title="Natural Language Response",
        result_preview="ok",
    )
    engine.record_feedback(state, feedback_kind="user_accept", reward=1.0)

    output_dir = tmp_path / "planner_datasets"
    summary = engine.curate_dataset_bundle(output_dir, strategy="diverse", batch_size=32)

    bundle_dir = Path(str(summary["bundle_dir"]))
    manifest_path = Path(str(summary["manifest_path"]))
    dataset_path = Path(str(summary["dataset_path"]))
    assert bundle_dir.exists()
    assert manifest_path.exists()
    assert dataset_path.exists()

    manifest = json.loads(manifest_path.read_text())
    assert manifest["version"] == summary["version"]
    assert manifest["exported_items"] >= 1
    assert "bucket_counts" in manifest
    assert "reward_stats" in manifest


def test_planning_engine_can_build_training_corpus_from_bundles(tmp_path: Path) -> None:
    registry = _load_registry()
    db_path = tmp_path / "planning.sqlite3"
    engine = PlanningEngine(plugin_registry=registry, db_path=db_path)
    state = AgentState()
    state.focus.active_namespaces = ["streaming"]

    decision = engine.plan_turn(state, "publique a nova versao")
    assert decision.chosen_action is not None
    engine.record_execution(
        state,
        event_type="natural_language_turn",
        raw_input="publique a nova versao",
        namespace="streaming",
        command_name=decision.chosen_action.action_id,
        result_status="ok",
        result_title="Natural Language Response",
        result_preview="ok",
    )
    engine.record_feedback(state, feedback_kind="user_accept", reward=1.0)

    decision = engine.plan_turn(state, "isso nao era o que eu queria")
    assert decision.chosen_action is not None
    engine.record_execution(
        state,
        event_type="natural_language_turn",
        raw_input="isso nao era o que eu queria",
        namespace="server",
        command_name="server.health",
        result_status="ok",
        result_title="Natural Language Response",
        result_preview="ok",
    )
    engine.record_feedback(state, feedback_kind="user_reject", reward=-1.0)

    bundles_root = tmp_path / "planner_bundles"
    engine.curate_dataset_bundle(bundles_root, strategy="diverse", batch_size=64)
    corpus_root = tmp_path / "planner_training"
    summary = engine.build_training_corpus(
        bundles_root,
        corpus_root,
        strategy="diverse",
        validation_ratio=0.5,
        bundle_limit=1,
    )

    train_path = Path(str(summary["train_path"]))
    validation_path = Path(str(summary["validation_path"]))
    manifest_path = Path(str(summary["manifest_path"]))
    assert train_path.exists()
    assert validation_path.exists()
    assert manifest_path.exists()
    manifest = json.loads(manifest_path.read_text())
    assert manifest["source_bundle_count"] == 1
    assert manifest["train_items"] >= 1
    assert manifest["validation_items"] >= 1


def test_planning_engine_can_format_training_targets(tmp_path: Path) -> None:
    registry = _load_registry()
    db_path = tmp_path / "planning.sqlite3"
    engine = PlanningEngine(plugin_registry=registry, db_path=db_path)
    state = AgentState()
    state.focus.active_namespaces = ["streaming"]

    decision = engine.plan_turn(state, "publique a nova versao")
    assert decision.chosen_action is not None
    engine.record_execution(
        state,
        event_type="natural_language_turn",
        raw_input="publique a nova versao",
        namespace="streaming",
        command_name=decision.chosen_action.action_id,
        result_status="ok",
        result_title="Natural Language Response",
        result_preview="ok",
    )
    engine.record_feedback(state, feedback_kind="user_accept", reward=1.0)

    bundles_root = tmp_path / "planner_bundles"
    engine.curate_dataset_bundle(bundles_root, strategy="diverse", batch_size=64)
    corpus_root = tmp_path / "planner_training"
    corpus_summary = engine.build_training_corpus(
        bundles_root,
        corpus_root,
        strategy="diverse",
        validation_ratio=0.5,
        bundle_limit=1,
    )

    corpus_dir = Path(str(corpus_summary["corpus_dir"]))
    targets_root = tmp_path / "planner_targets"
    summary = engine.format_training_targets(
        corpus_dir,
        targets_root,
        tasks=["next_step", "accept_reject", "action_ranking"],
    )

    formatted_dir = Path(str(summary["formatted_dir"]))
    manifest_path = Path(str(summary["manifest_path"]))
    assert formatted_dir.exists()
    assert manifest_path.exists()
    manifest = json.loads(manifest_path.read_text())
    assert "next_step" in manifest["tasks"]
    assert "accept_reject" in manifest["tasks"]
    assert "action_ranking" in manifest["tasks"]
    assert (formatted_dir / "next_step_train.jsonl").exists()
    assert (formatted_dir / "accept_reject_train.jsonl").exists()
    assert (formatted_dir / "action_ranking_train.jsonl").exists()
