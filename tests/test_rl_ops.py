from __future__ import annotations

import json
import sys
import threading
import time
import urllib.parse
import urllib.request
from functools import partial
from http.server import ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path

from agentx_cli.engine.planning import PlanningEngine
from agentx_cli.engine.schemas import AgentState
from agentx_cli.rl_ops.data import RlOpsDataService
from agentx_cli.rl_ops.server import RlOpsJobManager, RlOpsRequestHandler
from agentx_plugin_sdk.loader import PluginLoader


def _load_registry():
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    return loader.load(enabled_plugin_ids=["server"])


def _populate_artifacts(tmp_path: Path) -> tuple[Path, Path]:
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
    engine.curate_dataset_bundle(bundles_root, strategy="diverse", batch_size=32)
    corpus_root = tmp_path / "planner_training"
    corpus_summary = engine.build_training_corpus(bundles_root, corpus_root, strategy="diverse", validation_ratio=0.5)
    corpus_dir = Path(str(corpus_summary["corpus_dir"]))
    targets_root = tmp_path / "planner_targets"
    engine.format_training_targets(corpus_dir, targets_root)
    return db_path, tmp_path


def _make_fake_test_runner(tmp_path: Path):
    runner_path = tmp_path / "fake_test_runner.py"
    runner_path.write_text(
        """
import pathlib
import sys

junit_path = pathlib.Path(sys.argv[1])
junit_path.write_text('<testsuite tests="3" failures="1" errors="0" skipped="1" time="0.123"></testsuite>', encoding='utf-8')
print('fake test runner executed')
sys.exit(1)
""".strip()
        + "\n",
        encoding="utf-8",
    )

    def _resolver(*, group: str, keyword: str, junit_path: Path):
        return [sys.executable, str(runner_path), str(junit_path), group, keyword]

    return _resolver


def test_rl_ops_data_service_aggregates_pipeline_state(tmp_path: Path) -> None:
    db_path, scan_root = _populate_artifacts(tmp_path)
    service = RlOpsDataService(db_path=db_path, scan_roots=[scan_root])

    dashboard = service.dashboard()
    replay = service.replay_buffer(limit=20)
    episodes = service.episodes(limit=20)
    datasets = service.datasets()
    runs = service.planning_runs(limit=20)

    assert dashboard["status_cards"]
    assert replay["stats"]["total_items"] >= 1
    assert replay["transitions"]
    assert episodes["episodes"]
    assert datasets["bundles"]
    assert datasets["corpora"]
    assert datasets["targets"]
    assert runs["runs"]

    detail = service.replay_transition_detail(replay["transitions"][0]["replay_id"])
    assert detail is not None
    assert detail["planning_turn"] is not None
    assert detail["execution_event"] is not None
    assert service.ingestion(limit=10)["events"]
    artifact = service.datasets()["bundles"][0]
    artifact_detail = service.artifact_detail(str(artifact["path"]))
    assert artifact_detail is not None
    run_detail = service.planning_run_detail(runs["runs"][0]["conversation_id"])
    assert run_detail is not None
    assert run_detail["timeline"]
    episode_detail = service.episode_detail(episodes["episodes"][0]["conversation_id"])
    assert episode_detail is not None
    assert "reward_total" in episode_detail
    assert service.admin()["db_exists"] is True

    test_runs_root = scan_root / "test_runs" / "run_demo"
    test_runs_root.mkdir(parents=True, exist_ok=True)
    (test_runs_root / "manifest.json").write_text(
        json.dumps(
            {
                "kind": "test_run",
                "run_id": "run_demo",
                "group": "core",
                "status": "completed",
                "created_at": "2026-04-12T00:00:00+00:00",
                "summary": {"tests": 4, "passed": 4, "failures": 0, "errors": 0, "skipped": 0, "duration_s": 0.11},
            }
        ),
        encoding="utf-8",
    )
    (test_runs_root / "stdout.log").write_text("ok\\n", encoding="utf-8")
    tests = service.test_runs(limit=10)
    assert tests["runs"]
    assert tests["counts"]["passed"] == 1
    test_detail = service.test_run_detail("run_demo")
    assert test_detail is not None
    assert "log_tail" in test_detail


def test_rl_ops_http_server_serves_dashboard_and_static_ui(tmp_path: Path) -> None:
    db_path, scan_root = _populate_artifacts(tmp_path)
    static_root = Path(str(files("agentx_cli.rl_ops").joinpath("static")))
    artifact_root = tmp_path / "ops_artifacts"
    artifact_root.mkdir(parents=True, exist_ok=True)
    registry = _load_registry()
    job_manager = RlOpsJobManager(
        PlanningEngine(plugin_registry=registry, db_path=db_path),
        artifact_root,
        project_root=Path(__file__).resolve().parents[1],
        test_command_resolver=_make_fake_test_runner(tmp_path),
    )
    handler = partial(
        RlOpsRequestHandler,
        static_root=static_root,
        data_service=RlOpsDataService(db_path=db_path, scan_roots=[scan_root, artifact_root]),
        job_manager=job_manager,
        artifact_root=artifact_root,
    )
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}"
        overview = json.loads(urllib.request.urlopen(f"{base}/api/overview").read().decode("utf-8"))
        replay = json.loads(urllib.request.urlopen(f"{base}/api/replay-buffer?limit=5").read().decode("utf-8"))
        episodes = json.loads(urllib.request.urlopen(f"{base}/api/episodes?limit=5").read().decode("utf-8"))
        episode_detail = json.loads(
            urllib.request.urlopen(f"{base}/api/episodes/{episodes['episodes'][0]['conversation_id']}").read().decode("utf-8")
        )
        ingestion = json.loads(urllib.request.urlopen(f"{base}/api/ingestion?limit=5").read().decode("utf-8"))
        runs = json.loads(urllib.request.urlopen(f"{base}/api/runs?limit=5").read().decode("utf-8"))
        run_detail = json.loads(
            urllib.request.urlopen(f"{base}/api/runs/{runs['runs'][0]['conversation_id']}").read().decode("utf-8")
        )
        datasets = json.loads(urllib.request.urlopen(f"{base}/api/datasets").read().decode("utf-8"))
        artifact_detail = json.loads(
            urllib.request.urlopen(
                f"{base}/api/artifacts/detail?path={urllib.parse.quote(datasets['bundles'][0]['path'])}"
            ).read().decode("utf-8")
        )
        admin = json.loads(urllib.request.urlopen(f"{base}/api/admin").read().decode("utf-8"))
        tests_before = json.loads(urllib.request.urlopen(f"{base}/api/tests?limit=5").read().decode("utf-8"))

        request = urllib.request.Request(
            f"{base}/api/jobs/curate",
            data=json.dumps({"strategy": "diverse", "batch_size": 8}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        job = json.loads(urllib.request.urlopen(request).read().decode("utf-8"))
        job_id = job["job_id"]
        deadline = time.time() + 5
        latest_job = job
        while time.time() < deadline:
            latest_job = json.loads(urllib.request.urlopen(f"{base}/api/jobs/{job_id}").read().decode("utf-8"))
            if latest_job["status"] in {"completed", "failed"}:
                break
            time.sleep(0.05)

        tests_request = urllib.request.Request(
            f"{base}/api/jobs/tests",
            data=json.dumps({"group": "core", "keyword": "focus"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        test_job = json.loads(urllib.request.urlopen(tests_request).read().decode("utf-8"))
        test_job_id = test_job["job_id"]
        deadline = time.time() + 5
        latest_test_job = test_job
        while time.time() < deadline:
            latest_test_job = json.loads(urllib.request.urlopen(f"{base}/api/jobs/{test_job_id}").read().decode("utf-8"))
            if latest_test_job["status"] in {"completed", "failed"}:
                break
            time.sleep(0.05)
        tests_after = json.loads(urllib.request.urlopen(f"{base}/api/tests?limit=5").read().decode("utf-8"))
        test_run_detail = json.loads(
            urllib.request.urlopen(f"{base}/api/tests/{test_job_id}").read().decode("utf-8")
        )

        clear_request = urllib.request.Request(
            f"{base}/api/admin/clear-buffer",
            data=json.dumps({"confirm": "CLEAR"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        cleared = json.loads(urllib.request.urlopen(clear_request).read().decode("utf-8"))
        replay_after_clear = json.loads(urllib.request.urlopen(f"{base}/api/replay-buffer?limit=5").read().decode("utf-8"))
        ingestion_after_clear = json.loads(urllib.request.urlopen(f"{base}/api/ingestion?limit=5").read().decode("utf-8"))
        html = urllib.request.urlopen(f"{base}/").read().decode("utf-8")

        assert overview["status_cards"]
        assert replay["transitions"]
        assert episodes["episodes"]
        assert episode_detail["timeline"]
        assert ingestion["events"]
        assert run_detail["timeline"]
        assert artifact_detail["manifest"] is not None
        assert admin["db_exists"] is True
        assert tests_before["counts"]["total"] == 0
        assert latest_job["status"] == "completed"
        assert latest_test_job["status"] == "failed"
        assert tests_after["counts"]["total"] == 1
        assert test_run_detail["summary"]["tests"] == 3
        assert cleared["status"] == "ok"
        assert replay_after_clear["stats"]["total_items"] == 0
        assert ingestion_after_clear["events"] == []
        assert "RL Ops" in html
    finally:
        server.shutdown()
        server.server_close()
