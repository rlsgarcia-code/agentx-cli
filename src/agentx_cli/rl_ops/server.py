from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
from datetime import datetime, timezone
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs, urlparse
from uuid import uuid4
from xml.etree import ElementTree as ET

from agentx_cli.config import load_config
from agentx_cli.engine.planning import PlanningEngine
from agentx_plugin_sdk.loader import PluginLoader, PluginRegistry

from .data import RlOpsDataService


class RlOpsJobManager:
    def __init__(
        self,
        engine: PlanningEngine,
        artifact_root: Path,
        *,
        project_root: Path | None = None,
        test_command_resolver: Callable[..., list[str]] | None = None,
    ) -> None:
        self.engine = engine
        self.artifact_root = artifact_root
        self.project_root = (project_root or Path.cwd()).resolve()
        self.test_runs_root = self.artifact_root / "test_runs"
        self.artifact_root.mkdir(parents=True, exist_ok=True)
        self.test_runs_root.mkdir(parents=True, exist_ok=True)
        self._jobs: dict[str, dict[str, object]] = {}
        self._lock = threading.Lock()
        self._test_command_resolver = test_command_resolver

    def list_jobs(self, limit: int = 20) -> dict[str, object]:
        with self._lock:
            jobs = list(self._jobs.values())
        jobs.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
        return {"jobs": jobs[:limit]}

    def get_job(self, job_id: str) -> dict[str, object] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return dict(job) if job is not None else None

    def submit(self, job_kind: str, payload: dict[str, object]) -> dict[str, object]:
        job_id = uuid4().hex
        job = {
            "job_id": job_id,
            "job_kind": job_kind,
            "status": "queued",
            "payload": payload,
            "created_at": self._timestamp(),
            "started_at": None,
            "finished_at": None,
            "result": None,
            "error": None,
        }
        with self._lock:
            self._jobs[job_id] = job
        thread = threading.Thread(target=self._run_job, args=(job_id,), daemon=True)
        thread.start()
        return dict(job)

    def _run_job(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs[job_id]
            job["status"] = "running"
            job["started_at"] = self._timestamp()
            payload = dict(job["payload"])
            job_kind = str(job["job_kind"])

        try:
            if job_kind == "curate":
                result = self.engine.curate_dataset_bundle(
                    self.artifact_root / "bundles",
                    strategy=str(payload.get("strategy", "diverse")),
                    batch_size=int(payload.get("batch_size", 256)),
                    min_priority=float(payload.get("min_priority", 0.0)),
                )
            elif job_kind == "build":
                bundles_root = Path(str(payload.get("bundles_root") or self.artifact_root / "bundles")).expanduser().resolve()
                result = self.engine.build_training_corpus(
                    bundles_root,
                    self.artifact_root / "corpora",
                    strategy=str(payload.get("strategy", "diverse")),
                    validation_ratio=float(payload.get("validation_ratio", 0.2)),
                    bundle_limit=int(payload["bundle_limit"]) if payload.get("bundle_limit") not in {None, ""} else None,
                    max_items=int(payload["max_items"]) if payload.get("max_items") not in {None, ""} else None,
                )
            elif job_kind == "format":
                corpus_dir = payload.get("corpus_dir")
                if not corpus_dir:
                    raise RuntimeError("Nenhum corpus_dir disponivel para formatacao.")
                tasks = payload.get("tasks")
                if isinstance(tasks, str):
                    tasks = [item.strip() for item in tasks.split(",") if item.strip()]
                result = self.engine.format_training_targets(
                    Path(str(corpus_dir)).expanduser().resolve(),
                    self.artifact_root / "targets",
                    tasks=list(tasks) if tasks else None,
                )
            elif job_kind == "tests":
                result = self._run_test_job(job_id, payload)
            else:
                raise RuntimeError(f"Unsupported job kind: {job_kind}")
        except Exception as exc:  # pragma: no cover - defensive path
            with self._lock:
                job = self._jobs[job_id]
                job["status"] = "failed"
                job["finished_at"] = self._timestamp()
                job["error"] = str(exc)
            return

        with self._lock:
            job = self._jobs[job_id]
            job["status"] = "failed" if isinstance(result, dict) and result.get("status") == "failed" else "completed"
            job["finished_at"] = self._timestamp()
            job["result"] = result

    @staticmethod
    def _timestamp() -> str:
        return datetime.now(timezone.utc).isoformat()

    def _run_test_job(self, job_id: str, payload: dict[str, object]) -> dict[str, object]:
        run_dir = self.test_runs_root / job_id
        run_dir.mkdir(parents=True, exist_ok=True)
        junit_path = run_dir / "junit.xml"
        log_path = run_dir / "stdout.log"
        group = str(payload.get("group", "core") or "core")
        keyword = str(payload.get("keyword", "") or "")
        command = self._resolve_test_command(group=group, keyword=keyword, junit_path=junit_path)
        manifest = {
            "run_id": job_id,
            "kind": "test_run",
            "group": group,
            "keyword": keyword,
            "status": "running",
            "command": command,
            "cwd": str(self.project_root),
            "created_at": self._timestamp(),
            "started_at": self._timestamp(),
            "finished_at": None,
            "return_code": None,
            "summary": None,
            "log_path": str(log_path),
            "junit_path": str(junit_path),
        }
        self._write_manifest(run_dir, manifest)
        completed = subprocess.run(
            command,
            cwd=self.project_root,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
        )
        log_path.write_text(completed.stdout or "", encoding="utf-8")
        summary = self._parse_junit_summary(junit_path)
        manifest["status"] = "completed" if completed.returncode == 0 else "failed"
        manifest["finished_at"] = self._timestamp()
        manifest["return_code"] = completed.returncode
        manifest["summary"] = summary
        self._write_manifest(run_dir, manifest)
        return manifest

    def _resolve_test_command(self, *, group: str, keyword: str, junit_path: Path) -> list[str]:
        if callable(self._test_command_resolver):
            return list(self._test_command_resolver(group=group, keyword=keyword, junit_path=junit_path))
        command = [
            sys.executable,
            str(self.project_root / "scripts" / "test_matrix.py"),
            "--group",
            group,
            "--quiet",
            "--maxfail",
            "1",
            "--junitxml",
            str(junit_path),
        ]
        if keyword.strip():
            command.extend(["--keyword", keyword.strip()])
        return command

    @staticmethod
    def _write_manifest(run_dir: Path, manifest: dict[str, object]) -> None:
        (run_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=True, indent=2, sort_keys=True), encoding="utf-8")

    @staticmethod
    def _parse_junit_summary(junit_path: Path) -> dict[str, object]:
        if not junit_path.exists():
            return {"tests": 0, "failures": 0, "errors": 0, "skipped": 0, "passed": 0, "duration_s": 0.0}
        try:
            root = ET.fromstring(junit_path.read_text(encoding="utf-8"))
        except (OSError, ET.ParseError):
            return {"tests": 0, "failures": 0, "errors": 0, "skipped": 0, "passed": 0, "duration_s": 0.0}
        suite = root
        if root.tag == "testsuites":
            suite = root.find("testsuite") or root
        tests = int(suite.attrib.get("tests", 0))
        failures = int(suite.attrib.get("failures", 0))
        errors = int(suite.attrib.get("errors", 0))
        skipped = int(suite.attrib.get("skipped", 0))
        duration_s = round(float(suite.attrib.get("time", 0.0)), 3)
        passed = max(0, tests - failures - errors - skipped)
        return {
            "tests": tests,
            "failures": failures,
            "errors": errors,
            "skipped": skipped,
            "passed": passed,
            "duration_s": duration_s,
        }


def run_server(
    *,
    host: str = "127.0.0.1",
    port: int = 8787,
    db_path: Path | None = None,
    scan_roots: list[Path] | None = None,
) -> None:
    static_root = files("agentx_cli.rl_ops").joinpath("static")
    artifact_root = Path(os.getenv("AGENTX_RL_OPS_ARTIFACT_ROOT", str(Path.cwd() / ".agentx-rl-ops"))).expanduser().resolve()
    resolved_scan_roots = [path.expanduser().resolve() for path in (scan_roots or RlOpsDataService.default_scan_roots())]
    if artifact_root not in resolved_scan_roots:
        resolved_scan_roots.append(artifact_root)
    data_service = RlOpsDataService(db_path=db_path, scan_roots=resolved_scan_roots)
    planning_engine = PlanningEngine(plugin_registry=_load_registry(Path.cwd()), db_path=data_service.db_path)
    handler = partial(
        RlOpsRequestHandler,
        static_root=Path(str(static_root)),
        data_service=data_service,
        job_manager=RlOpsJobManager(planning_engine, artifact_root, project_root=Path.cwd()),
        artifact_root=artifact_root,
    )
    server = ThreadingHTTPServer((host, port), handler)
    print(f"RL Ops Cockpit listening on http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the RL Ops cockpit web app.")
    parser.add_argument("--host", default=os.getenv("AGENTX_RL_OPS_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("AGENTX_RL_OPS_PORT", "8787")))
    parser.add_argument("--db-path", default=os.getenv("AGENTX_PLANNING_DB_PATH", ""))
    parser.add_argument("--scan-roots", default=os.getenv("AGENTX_RL_OPS_SCAN_ROOTS", ""))
    args = parser.parse_args()

    db_path = Path(args.db_path).expanduser().resolve() if args.db_path else None
    scan_roots = [Path(item).expanduser().resolve() for item in args.scan_roots.split(",") if item.strip()] or None
    run_server(host=args.host, port=args.port, db_path=db_path, scan_roots=scan_roots)


class RlOpsRequestHandler(SimpleHTTPRequestHandler):
    def __init__(
        self,
        *args,
        static_root: Path,
        data_service: RlOpsDataService,
        job_manager: RlOpsJobManager | None = None,
        artifact_root: Path | None = None,
        **kwargs,
    ) -> None:
        self.static_root = static_root
        self.data_service = data_service
        self.job_manager = job_manager
        self.artifact_root = artifact_root
        super().__init__(*args, directory=str(static_root), **kwargs)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/api/overview":
            self._write_json(self.data_service.dashboard())
            return
        if parsed.path == "/api/replay-buffer":
            limit = int(parse_qs(parsed.query).get("limit", ["80"])[0])
            self._write_json(self.data_service.replay_buffer(limit=limit))
            return
        if parsed.path.startswith("/api/replay-buffer/"):
            replay_id = parsed.path.rsplit("/", 1)[-1]
            detail = self.data_service.replay_transition_detail(replay_id)
            if detail is None:
                self.send_error(HTTPStatus.NOT_FOUND, "Replay item not found")
                return
            self._write_json(detail)
            return
        if parsed.path == "/api/ingestion":
            limit = int(parse_qs(parsed.query).get("limit", ["100"])[0])
            self._write_json(self.data_service.ingestion(limit=limit))
            return
        if parsed.path == "/api/datasets":
            self._write_json(self.data_service.datasets())
            return
        if parsed.path == "/api/tests":
            limit = int(parse_qs(parsed.query).get("limit", ["50"])[0])
            group = parse_qs(parsed.query).get("group", ["all"])[0]
            status = parse_qs(parsed.query).get("status", ["all"])[0]
            query = parse_qs(parsed.query).get("query", [""])[0]
            self._write_json(self.data_service.test_runs(limit=limit, group=group, status=status, query=query))
            return
        if parsed.path.startswith("/api/tests/"):
            run_id = parsed.path.rsplit("/", 1)[-1]
            detail = self.data_service.test_run_detail(run_id)
            if detail is None:
                self.send_error(HTTPStatus.NOT_FOUND, "Test run not found")
                return
            self._write_json(detail)
            return
        if parsed.path == "/api/episodes":
            limit = int(parse_qs(parsed.query).get("limit", ["50"])[0])
            self._write_json(self.data_service.episodes(limit=limit))
            return
        if parsed.path.startswith("/api/episodes/"):
            conversation_id = parsed.path.rsplit("/", 1)[-1]
            detail = self.data_service.episode_detail(conversation_id)
            if detail is None:
                self.send_error(HTTPStatus.NOT_FOUND, "Episode not found")
                return
            self._write_json(detail)
            return
        if parsed.path == "/api/artifacts/detail":
            raw_path = parse_qs(parsed.query).get("path", [""])[0]
            detail = self.data_service.artifact_detail(raw_path)
            if detail is None:
                self.send_error(HTTPStatus.NOT_FOUND, "Artifact not found")
                return
            self._write_json(detail)
            return
        if parsed.path == "/api/runs":
            limit = int(parse_qs(parsed.query).get("limit", ["50"])[0])
            self._write_json(self.data_service.planning_runs(limit=limit))
            return
        if parsed.path.startswith("/api/runs/"):
            conversation_id = parsed.path.rsplit("/", 1)[-1]
            detail = self.data_service.planning_run_detail(conversation_id)
            if detail is None:
                self.send_error(HTTPStatus.NOT_FOUND, "Run not found")
                return
            self._write_json(detail)
            return
        if parsed.path == "/api/admin":
            payload = self.data_service.admin()
            payload["artifact_root"] = str(self.artifact_root) if self.artifact_root else None
            self._write_json(payload)
            return
        if parsed.path == "/api/jobs":
            self._write_json(self.job_manager.list_jobs() if self.job_manager else {"jobs": []})
            return
        if parsed.path.startswith("/api/jobs/"):
            job_id = parsed.path.rsplit("/", 1)[-1]
            job = self.job_manager.get_job(job_id) if self.job_manager else None
            if job is None:
                self.send_error(HTTPStatus.NOT_FOUND, "Job not found")
                return
            self._write_json(job)
            return
        if parsed.path == "/":
            self.path = "/index.html"
        return super().do_GET()

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if not self.job_manager:
            self.send_error(HTTPStatus.NOT_IMPLEMENTED, "Job manager unavailable")
            return
        payload = self._read_json_body()
        if parsed.path == "/api/admin/clear-buffer":
            if str(payload.get("confirm") or "").strip().upper() != "CLEAR":
                self.send_error(HTTPStatus.BAD_REQUEST, "Confirmation token required")
                return
            counts = self.job_manager.engine.clear_planning_buffer()
            self._write_json({"status": "ok", "cleared_counts": counts})
            return
        if parsed.path == "/api/jobs/curate":
            self._write_json(self.job_manager.submit("curate", payload), status=HTTPStatus.ACCEPTED)
            return
        if parsed.path == "/api/jobs/build":
            if "bundles_root" not in payload:
                payload["bundles_root"] = str((self.artifact_root or Path.cwd()) / "bundles")
            self._write_json(self.job_manager.submit("build", payload), status=HTTPStatus.ACCEPTED)
            return
        if parsed.path == "/api/jobs/format":
            if not payload.get("corpus_dir"):
                latest_corpus = next(iter(self.data_service.datasets().get("corpora", [])), None)
                if latest_corpus:
                    payload["corpus_dir"] = latest_corpus.get("path")
            self._write_json(self.job_manager.submit("format", payload), status=HTTPStatus.ACCEPTED)
            return
        if parsed.path == "/api/jobs/tests":
            self._write_json(self.job_manager.submit("tests", payload), status=HTTPStatus.ACCEPTED)
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Unknown endpoint")

    def log_message(self, format: str, *args) -> None:  # noqa: A003
        return None

    def _write_json(self, payload: object, *, status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict[str, object]:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            self.send_error(HTTPStatus.BAD_REQUEST, "Invalid JSON body")
            raise
        return parsed if isinstance(parsed, dict) else {}


def _load_registry(project_root: Path) -> PluginRegistry:
    try:
        config = load_config(project_root=project_root)
        loader = PluginLoader(config.plugin_root)
        return loader.load(
            enabled_plugin_ids=config.enabled_plugins,
            plugin_configs=config.plugin_configs,
            disabled_plugin_ids=config.disabled_plugins,
        )
    except Exception:
        return PluginRegistry(discovered_plugins=[], active_plugins=[])
