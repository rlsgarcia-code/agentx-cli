from __future__ import annotations

import json
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any

from agentx_cli.engine.planning import PlanningEngine


class RlOpsDataService:
    def __init__(self, db_path: Path | None = None, scan_roots: list[Path] | None = None) -> None:
        self.db_path = (db_path or PlanningEngine.default_db_path()).expanduser().resolve()
        self.scan_roots = [path.expanduser().resolve() for path in (scan_roots or self.default_scan_roots())]

    @staticmethod
    def default_scan_roots() -> list[Path]:
        return [Path.cwd(), Path("/tmp")]

    def dashboard(self) -> dict[str, Any]:
        return {
            "status_cards": self._status_cards(),
            "latest_artifacts": self._latest_artifacts(),
            "latest_test_runs": self.test_runs(limit=6)["runs"],
            "recent_events": self._recent_events(),
            "bucket_distribution": self._distribution("priority_bucket"),
            "feedback_distribution": self._distribution("feedback_kind"),
            "alerts": self._alerts(),
        }

    def ingestion(self, limit: int = 100) -> dict[str, Any]:
        if not self.db_path.exists():
            return {"counts": [], "events": []}
        with sqlite3.connect(self.db_path) as connection:
            connection.row_factory = sqlite3.Row
            counts = [
                {"key": "planning_turns", "count": int(self._fetch_scalar(connection, "SELECT COUNT(*) FROM planning_turns"))},
                {"key": "execution_events", "count": int(self._fetch_scalar(connection, "SELECT COUNT(*) FROM execution_events"))},
                {"key": "feedback_events", "count": int(self._fetch_scalar(connection, "SELECT COUNT(*) FROM feedback_events"))},
                {"key": "replay_items", "count": int(self._fetch_scalar(connection, "SELECT COUNT(*) FROM replay_buffer"))},
            ]
            rows = connection.execute(
                """
                SELECT event_id, event_kind, conversation_id, chat_turn_id, chat_message_index, summary, created_at
                FROM (
                    SELECT
                        event_id,
                        'planning' AS event_kind,
                        conversation_id,
                        chat_turn_id,
                        chat_message_index,
                        intent_inference_at_t AS summary,
                        created_at
                    FROM planning_turns
                    UNION ALL
                    SELECT
                        event_id,
                        'execution' AS event_kind,
                        conversation_id,
                        chat_turn_id,
                        chat_message_index,
                        COALESCE(json_extract(execution_result, '$.title'), event_type) AS summary,
                        created_at
                    FROM execution_events
                    UNION ALL
                    SELECT
                        event_id,
                        'feedback' AS event_kind,
                        conversation_id,
                        chat_turn_id,
                        chat_message_index,
                        feedback_kind AS summary,
                        created_at
                    FROM feedback_events
                )
                ORDER BY created_at DESC, chat_turn_id DESC, chat_message_index DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return {
            "counts": counts,
            "events": [
                {
                    "event_id": row["event_id"],
                    "event_kind": row["event_kind"],
                    "conversation_id": row["conversation_id"],
                    "chat_turn_id": int(row["chat_turn_id"] or 0),
                    "chat_message_index": int(row["chat_message_index"] or 0),
                    "summary": str(row["summary"] or "")[:220],
                    "created_at": row["created_at"],
                }
                for row in rows
            ],
        }

    def replay_buffer(self, limit: int = 80) -> dict[str, Any]:
        stats = self._replay_buffer_stats()
        transitions = self._replay_transitions(limit=limit)
        return {
            "stats": stats,
            "transitions": transitions,
            "quality": self._replay_quality(stats=stats, transitions=transitions),
            "snapshots": self.datasets()["bundles"][:12],
        }

    def replay_transition_detail(self, replay_id: str) -> dict[str, Any] | None:
        if not self.db_path.exists():
            return None
        with sqlite3.connect(self.db_path) as connection:
            connection.row_factory = sqlite3.Row
            row = connection.execute(
                """
                SELECT replay_id, planning_event_id, execution_event_id, feedback_event_id,
                       conversation_id, chat_turn_id, chat_message_index, intent_inference_at_t,
                       state_t, action_t, reward_t, next_state_t, done, priority, priority_bucket,
                       feedback_kind, source_kind
                FROM replay_buffer
                WHERE replay_id = ?
                """,
                (replay_id,),
            ).fetchone()
            if row is None:
                return None
            planning_row = None
            if row["planning_event_id"]:
                planning_row = connection.execute(
                    """
                    SELECT event_id, chosen_action, chosen_action_value, candidate_actions, mode_name, focused_namespaces
                    FROM planning_turns WHERE event_id = ?
                    """,
                    (row["planning_event_id"],),
                ).fetchone()
            execution_row = connection.execute(
                """
                SELECT event_id, event_type, executed_action, execution_result, reward, done
                FROM execution_events WHERE event_id = ?
                """,
                (row["execution_event_id"],),
            ).fetchone()
            feedback_row = None
            if row["feedback_event_id"]:
                feedback_row = connection.execute(
                    """
                    SELECT event_id, feedback_kind, feedback_payload, reward
                    FROM feedback_events WHERE event_id = ?
                    """,
                    (row["feedback_event_id"],),
                ).fetchone()
        return {
            "replay_id": row["replay_id"],
            "conversation_id": row["conversation_id"],
            "chat_turn_id": row["chat_turn_id"],
            "chat_message_index": row["chat_message_index"],
            "intent_inference_at_t": row["intent_inference_at_t"],
            "reward_t": row["reward_t"],
            "done": bool(row["done"]),
            "priority": row["priority"],
            "priority_bucket": row["priority_bucket"],
            "feedback_kind": row["feedback_kind"],
            "source_kind": row["source_kind"],
            "state_t": json.loads(row["state_t"] or "{}"),
            "action_t": json.loads(row["action_t"] or "{}"),
            "next_state_t": json.loads(row["next_state_t"] or "{}"),
            "planning_turn": self._decode_row(planning_row, {"chosen_action", "candidate_actions", "focused_namespaces"}),
            "execution_event": self._decode_row(execution_row, {"executed_action", "execution_result"}),
            "feedback_event": self._decode_row(feedback_row, {"feedback_payload"}),
        }

    def datasets(self) -> dict[str, list[dict[str, Any]]]:
        bundles: list[dict[str, Any]] = []
        corpora: list[dict[str, Any]] = []
        targets: list[dict[str, Any]] = []

        for root in self.scan_roots:
            if not root.exists():
                continue
            for manifest_path in root.rglob("manifest.json"):
                if manifest_path.parts.count(".git") or manifest_path.parts.count("node_modules"):
                    continue
                try:
                    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    continue
                classified = self._classify_manifest(manifest_path, manifest)
                if classified is None:
                    continue
                if classified["kind"] == "bundle":
                    bundles.append(classified)
                elif classified["kind"] == "corpus":
                    corpora.append(classified)
                elif classified["kind"] == "targets":
                    targets.append(classified)

        sort_key = lambda item: str(item.get("version") or item.get("created_at") or "")
        bundles.sort(key=sort_key, reverse=True)
        corpora.sort(key=sort_key, reverse=True)
        targets.sort(key=sort_key, reverse=True)
        return {"bundles": bundles[:50], "corpora": corpora[:50], "targets": targets[:50]}

    def test_runs(self, limit: int = 50, *, group: str = "all", status: str = "all", query: str = "") -> dict[str, Any]:
        root = self._test_runs_root()
        if not root.exists():
            return {"runs": [], "counts": {"total": 0, "passed": 0, "failed": 0}}
        items: list[dict[str, Any]] = []
        normalized_query = query.strip().lower()
        for manifest_path in sorted(root.glob("*/manifest.json"), reverse=True):
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if manifest.get("kind") != "test_run":
                continue
            if group != "all" and str(manifest.get("group") or "") != group:
                continue
            if status != "all" and str(manifest.get("status") or "") != status:
                continue
            haystack = " ".join(
                [
                    str(manifest.get("group") or ""),
                    str(manifest.get("status") or ""),
                    str(manifest.get("keyword") or ""),
                    str(manifest.get("run_id") or ""),
                ]
            ).lower()
            if normalized_query and normalized_query not in haystack:
                continue
            summary = manifest.get("summary") or {}
            items.append(
                {
                    "run_id": manifest.get("run_id"),
                    "group": manifest.get("group"),
                    "status": manifest.get("status"),
                    "keyword": manifest.get("keyword") or "",
                    "created_at": manifest.get("created_at"),
                    "started_at": manifest.get("started_at"),
                    "finished_at": manifest.get("finished_at"),
                    "return_code": manifest.get("return_code"),
                    "tests": int(summary.get("tests", 0)),
                    "passed": int(summary.get("passed", 0)),
                    "failed": int(summary.get("failures", 0)) + int(summary.get("errors", 0)),
                    "skipped": int(summary.get("skipped", 0)),
                    "duration_s": float(summary.get("duration_s", 0.0)),
                    "path": str(manifest_path.parent),
                }
            )
        items.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
        counts = {
            "total": len(items),
            "passed": sum(1 for item in items if item["status"] == "completed" and item["failed"] == 0),
            "failed": sum(1 for item in items if item["status"] == "failed" or item["failed"] > 0),
            "running": sum(1 for item in items if item["status"] in {"queued", "running"}),
        }
        return {"runs": items[:limit], "counts": counts}

    def test_run_detail(self, run_id: str) -> dict[str, Any] | None:
        manifest_path = self._test_runs_root() / run_id / "manifest.json"
        if not manifest_path.exists():
            return None
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        log_path = manifest_path.parent / "stdout.log"
        log_tail = ""
        if log_path.exists():
            try:
                lines = log_path.read_text(encoding="utf-8").splitlines()
                log_tail = "\n".join(lines[-80:])
            except OSError:
                log_tail = ""
        manifest["log_tail"] = log_tail
        manifest["path"] = str(manifest_path.parent)
        return manifest

    def artifact_detail(self, artifact_path: str) -> dict[str, Any] | None:
        resolved = Path(artifact_path).expanduser().resolve()
        if not resolved.exists() or not self._is_within_scan_roots(resolved):
            return None
        manifest_path = resolved / "manifest.json"
        manifest: dict[str, Any] | None = None
        if manifest_path.exists():
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                manifest = None
        files = []
        for path in sorted(resolved.iterdir(), key=lambda item: item.name):
            try:
                stat = path.stat()
            except OSError:
                continue
            if path.is_file():
                preview = ""
                if path.suffix in {".jsonl", ".json", ".txt"}:
                    try:
                        preview = "".join(path.read_text(encoding="utf-8").splitlines(True)[:3])[:1000]
                    except OSError:
                        preview = ""
                files.append(
                    {
                        "name": path.name,
                        "path": str(path),
                        "kind": "file",
                        "size": stat.st_size,
                        "preview": preview,
                    }
                )
            else:
                files.append(
                    {
                        "name": path.name,
                        "path": str(path),
                        "kind": "directory",
                        "size": stat.st_size,
                    }
                )
        return {
            "path": str(resolved),
            "manifest_path": str(manifest_path) if manifest_path.exists() else None,
            "manifest": manifest,
            "files": files,
        }

    def planning_runs(self, limit: int = 50) -> dict[str, Any]:
        if not self.db_path.exists():
            return {"runs": []}
        with sqlite3.connect(self.db_path) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT
                    pt.conversation_id AS conversation_id,
                    MAX(pt.chat_turn_id) AS last_turn,
                    MAX(pt.intent_inference_at_t) AS latest_intent,
                    COUNT(DISTINCT pt.event_id) AS planning_turns,
                    COUNT(DISTINCT ee.event_id) AS execution_events,
                    SUM(CASE WHEN fe.feedback_kind = 'user_accept' THEN 1 ELSE 0 END) AS accepts,
                    SUM(CASE WHEN fe.feedback_kind = 'user_reject' THEN 1 ELSE 0 END) AS rejects,
                    AVG(COALESCE(json_extract(pt.chosen_action, '$.value'), 0.0)) AS avg_value
                FROM planning_turns pt
                LEFT JOIN execution_events ee ON ee.planning_event_id = pt.event_id
                LEFT JOIN feedback_events fe ON fe.planning_event_id = pt.event_id
                GROUP BY pt.conversation_id
                ORDER BY last_turn DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        runs = []
        for row in rows:
            accepts = int(row["accepts"] or 0)
            rejects = int(row["rejects"] or 0)
            total_feedback = accepts + rejects
            runs.append(
                {
                    "conversation_id": row["conversation_id"],
                    "last_turn": int(row["last_turn"] or 0),
                    "latest_intent": str(row["latest_intent"] or "")[:180],
                    "planning_turns": int(row["planning_turns"] or 0),
                    "execution_events": int(row["execution_events"] or 0),
                    "accepts": accepts,
                    "rejects": rejects,
                    "accept_rate": round(accepts / total_feedback, 3) if total_feedback else None,
                    "avg_value": round(float(row["avg_value"] or 0.0), 3),
                }
            )
        return {"runs": runs}

    def episodes(self, limit: int = 50) -> dict[str, Any]:
        if not self.db_path.exists():
            return {"episodes": []}
        with sqlite3.connect(self.db_path) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT
                    pt.conversation_id AS conversation_id,
                    MIN(pt.created_at) AS started_at,
                    MAX(COALESCE(ee.created_at, pt.created_at)) AS ended_at,
                    MAX(pt.chat_turn_id) AS turn_count,
                    COUNT(DISTINCT pt.event_id) AS planning_turns,
                    COUNT(DISTINCT ee.event_id) AS execution_events,
                    COUNT(DISTINCT fe.event_id) AS feedback_events,
                    COALESCE((
                        SELECT SUM(ee2.reward)
                        FROM execution_events ee2
                        WHERE ee2.conversation_id = pt.conversation_id
                    ), 0.0) + COALESCE((
                        SELECT SUM(fe2.reward)
                        FROM feedback_events fe2
                        WHERE fe2.conversation_id = pt.conversation_id
                    ), 0.0) AS reward_total,
                    SUM(CASE WHEN fe.feedback_kind = 'user_accept' THEN 1 ELSE 0 END) AS accepts,
                    SUM(CASE WHEN fe.feedback_kind = 'user_reject' THEN 1 ELSE 0 END) AS rejects,
                    MAX(pt.intent_inference_at_t) AS latest_intent,
                    MAX(CASE WHEN ee.done = 1 THEN 1 ELSE 0 END) AS terminal_done
                FROM planning_turns pt
                LEFT JOIN execution_events ee ON ee.planning_event_id = pt.event_id
                LEFT JOIN feedback_events fe ON fe.planning_event_id = pt.event_id
                GROUP BY pt.conversation_id
                ORDER BY ended_at DESC, started_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        episodes = []
        for row in rows:
            accepts = int(row["accepts"] or 0)
            rejects = int(row["rejects"] or 0)
            terminal_reason = "completed" if int(row["terminal_done"] or 0) else "open"
            episodes.append(
                {
                    "conversation_id": row["conversation_id"],
                    "started_at": row["started_at"],
                    "ended_at": row["ended_at"],
                    "turn_count": int(row["turn_count"] or 0),
                    "planning_turns": int(row["planning_turns"] or 0),
                    "execution_events": int(row["execution_events"] or 0),
                    "feedback_events": int(row["feedback_events"] or 0),
                    "reward_total": round(float(row["reward_total"] or 0.0), 3),
                    "accepts": accepts,
                    "rejects": rejects,
                    "latest_intent": str(row["latest_intent"] or "")[:180],
                    "terminal_reason": terminal_reason,
                }
            )
        return {"episodes": episodes}

    def planning_run_detail(self, conversation_id: str) -> dict[str, Any] | None:
        if not self.db_path.exists():
            return None
        with sqlite3.connect(self.db_path) as connection:
            connection.row_factory = sqlite3.Row
            summary = connection.execute(
                """
                SELECT
                    pt.conversation_id AS conversation_id,
                    MAX(pt.chat_turn_id) AS last_turn,
                    MAX(pt.intent_inference_at_t) AS latest_intent,
                    COUNT(DISTINCT pt.event_id) AS planning_turns,
                    COUNT(DISTINCT ee.event_id) AS execution_events,
                    SUM(CASE WHEN fe.feedback_kind = 'user_accept' THEN 1 ELSE 0 END) AS accepts,
                    SUM(CASE WHEN fe.feedback_kind = 'user_reject' THEN 1 ELSE 0 END) AS rejects,
                    AVG(COALESCE(json_extract(pt.chosen_action, '$.value'), 0.0)) AS avg_value
                FROM planning_turns pt
                LEFT JOIN execution_events ee ON ee.planning_event_id = pt.event_id
                LEFT JOIN feedback_events fe ON fe.planning_event_id = pt.event_id
                WHERE pt.conversation_id = ?
                GROUP BY pt.conversation_id
                """,
                (conversation_id,),
            ).fetchone()
            if summary is None:
                return None
            timeline_rows = connection.execute(
                """
                SELECT event_id, event_kind, chat_turn_id, chat_message_index, created_at, payload
                FROM (
                    SELECT
                        event_id,
                        'planning' AS event_kind,
                        chat_turn_id,
                        chat_message_index,
                        created_at,
                        json_object(
                            'intent', intent_inference_at_t,
                            'chosen_action', chosen_action,
                            'value', chosen_action_value,
                            'focused_namespaces', focused_namespaces
                        ) AS payload
                    FROM planning_turns
                    WHERE conversation_id = ?
                    UNION ALL
                    SELECT
                        event_id,
                        'execution' AS event_kind,
                        chat_turn_id,
                        chat_message_index,
                        created_at,
                        json_object(
                            'event_type', event_type,
                            'executed_action', executed_action,
                            'execution_result', execution_result,
                            'reward', reward
                        ) AS payload
                    FROM execution_events
                    WHERE conversation_id = ?
                    UNION ALL
                    SELECT
                        event_id,
                        'feedback' AS event_kind,
                        chat_turn_id,
                        chat_message_index,
                        created_at,
                        json_object(
                            'feedback_kind', feedback_kind,
                            'feedback_payload', feedback_payload,
                            'reward', reward
                        ) AS payload
                    FROM feedback_events
                    WHERE conversation_id = ?
                )
                ORDER BY chat_turn_id ASC, chat_message_index ASC, created_at ASC
                """,
                (conversation_id, conversation_id, conversation_id),
            ).fetchall()
        accepts = int(summary["accepts"] or 0)
        rejects = int(summary["rejects"] or 0)
        total_feedback = accepts + rejects
        return {
            "conversation_id": summary["conversation_id"],
            "last_turn": int(summary["last_turn"] or 0),
            "latest_intent": str(summary["latest_intent"] or "")[:180],
            "planning_turns": int(summary["planning_turns"] or 0),
            "execution_events": int(summary["execution_events"] or 0),
            "accepts": accepts,
            "rejects": rejects,
            "accept_rate": round(accepts / total_feedback, 3) if total_feedback else None,
            "avg_value": round(float(summary["avg_value"] or 0.0), 3),
            "timeline": [
                {
                    "event_id": row["event_id"],
                    "event_kind": row["event_kind"],
                    "chat_turn_id": int(row["chat_turn_id"] or 0),
                    "chat_message_index": int(row["chat_message_index"] or 0),
                    "created_at": row["created_at"],
                    "payload": json.loads(row["payload"] or "{}"),
                }
                for row in timeline_rows
            ],
        }

    def episode_detail(self, conversation_id: str) -> dict[str, Any] | None:
        run_detail = self.planning_run_detail(conversation_id)
        if run_detail is None:
            return None
        if not self.db_path.exists():
            return None
        with sqlite3.connect(self.db_path) as connection:
            connection.row_factory = sqlite3.Row
            row = connection.execute(
                """
                SELECT
                    MIN(pt.created_at) AS started_at,
                    MAX(COALESCE(ee.created_at, pt.created_at)) AS ended_at,
                    COUNT(DISTINCT fe.event_id) AS feedback_events,
                    COALESCE((
                        SELECT SUM(ee2.reward)
                        FROM execution_events ee2
                        WHERE ee2.conversation_id = pt.conversation_id
                    ), 0.0) + COALESCE((
                        SELECT SUM(fe2.reward)
                        FROM feedback_events fe2
                        WHERE fe2.conversation_id = pt.conversation_id
                    ), 0.0) AS reward_total,
                    MAX(CASE WHEN ee.done = 1 THEN 1 ELSE 0 END) AS terminal_done
                FROM planning_turns pt
                LEFT JOIN execution_events ee ON ee.planning_event_id = pt.event_id
                LEFT JOIN feedback_events fe ON fe.planning_event_id = pt.event_id
                WHERE pt.conversation_id = ?
                GROUP BY pt.conversation_id
                """,
                (conversation_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            **run_detail,
            "started_at": row["started_at"],
            "ended_at": row["ended_at"],
            "feedback_events": int(row["feedback_events"] or 0),
            "reward_total": round(float(row["reward_total"] or 0.0), 3),
            "terminal_reason": "completed" if int(row["terminal_done"] or 0) else "open",
        }

    def admin(self) -> dict[str, Any]:
        datasets = self.datasets()
        tests = self.test_runs(limit=200)
        return {
            "db_path": str(self.db_path),
            "db_exists": self.db_path.exists(),
            "scan_roots": [str(path) for path in self.scan_roots],
            "artifact_counts": {
                "bundles": len(datasets["bundles"]),
                "corpora": len(datasets["corpora"]),
                "targets": len(datasets["targets"]),
                "test_runs": tests["counts"]["total"],
            },
        }

    def _status_cards(self) -> list[dict[str, Any]]:
        if not self.db_path.exists():
            return [
                {"label": "Replay Buffer", "value": 0, "hint": "database not found"},
                {"label": "Planning Turns", "value": 0, "hint": "database not found"},
            ]
        with sqlite3.connect(self.db_path) as connection:
            replay_items = self._fetch_scalar(connection, "SELECT COUNT(*) FROM replay_buffer")
            planning_turns = self._fetch_scalar(connection, "SELECT COUNT(*) FROM planning_turns")
            execution_events = self._fetch_scalar(connection, "SELECT COUNT(*) FROM execution_events")
            feedback_events = self._fetch_scalar(connection, "SELECT COUNT(*) FROM feedback_events")
            explicit_rejects = self._fetch_scalar(connection, "SELECT COUNT(*) FROM replay_buffer WHERE feedback_kind = 'user_reject'")
            avg_reward = self._fetch_scalar(connection, "SELECT COALESCE(AVG(reward_t), 0.0) FROM replay_buffer")
        return [
            {"label": "Replay Items", "value": int(replay_items), "hint": "valid transitions"},
            {"label": "Planning Turns", "value": int(planning_turns), "hint": "turn-level plans"},
            {"label": "Execution Events", "value": int(execution_events), "hint": "observed actions"},
            {"label": "Feedback Events", "value": int(feedback_events), "hint": "explicit + implicit"},
            {"label": "Explicit Rejects", "value": int(explicit_rejects), "hint": "user corrections"},
            {"label": "Avg Reward", "value": round(float(avg_reward or 0.0), 3), "hint": "replay mean"},
        ]

    def _latest_artifacts(self) -> list[dict[str, Any]]:
        datasets = self.datasets()
        items = []
        for kind in ("bundles", "corpora", "targets"):
            bucket = datasets[kind]
            if not bucket:
                continue
            latest = bucket[0]
            items.append(
                {
                    "kind": kind,
                    "version": latest.get("version"),
                    "path": latest.get("path"),
                    "created_at": latest.get("created_at"),
                }
            )
        return items

    def _recent_events(self, limit: int = 12) -> list[dict[str, Any]]:
        if not self.db_path.exists():
            return []
        with sqlite3.connect(self.db_path) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT event_id, event_type, conversation_id, chat_turn_id, reward, created_at
                FROM planning_replay_events
                ORDER BY created_at DESC, rowid DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            {
                "event_id": row["event_id"],
                "event_type": row["event_type"],
                "conversation_id": row["conversation_id"],
                "chat_turn_id": row["chat_turn_id"],
                "reward": row["reward"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def _alerts(self) -> list[dict[str, Any]]:
        stats = self._replay_buffer_stats()
        alerts: list[dict[str, Any]] = []
        total_items = int(stats.get("total_items", 0))
        by_bucket = stats.get("by_bucket", {})
        if total_items == 0:
            alerts.append({"level": "warning", "message": "Replay buffer ainda nao possui transicoes materializadas."})
        if total_items > 0 and isinstance(by_bucket, dict):
            top_bucket, top_count = max(by_bucket.items(), key=lambda item: item[1], default=("standard", 0))
            if top_count / max(total_items, 1) >= 0.75:
                alerts.append(
                    {
                        "level": "warning",
                        "message": f"Bucket {top_bucket} domina {round(top_count / total_items, 3)} do replay buffer.",
                    }
                )
        if not self.datasets()["bundles"]:
            alerts.append({"level": "info", "message": "Nenhum bundle curado encontrado nos scan roots atuais."})
        test_counts = self.test_runs(limit=200)["counts"]
        if test_counts["failed"] > 0:
            alerts.append({"level": "warning", "message": f"Existem {test_counts['failed']} test runs com falha para revisar."})
        return alerts[:6]

    def _distribution(self, column: str) -> list[dict[str, Any]]:
        if not self.db_path.exists():
            return []
        with sqlite3.connect(self.db_path) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                f"""
                SELECT COALESCE({column}, '(none)') AS key, COUNT(*) AS count
                FROM replay_buffer
                GROUP BY COALESCE({column}, '(none)')
                ORDER BY count DESC, key ASC
                """
            ).fetchall()
        return [{"key": row["key"], "count": int(row["count"] or 0)} for row in rows]

    def _replay_buffer_stats(self) -> dict[str, Any]:
        if not self.db_path.exists():
            return {"total_items": 0, "avg_reward": 0.0, "by_bucket": {}, "by_feedback": {}}
        with sqlite3.connect(self.db_path) as connection:
            total_items = self._fetch_scalar(connection, "SELECT COUNT(*) FROM replay_buffer")
            avg_reward = self._fetch_scalar(connection, "SELECT COALESCE(AVG(reward_t), 0.0) FROM replay_buffer")
            max_priority = self._fetch_scalar(connection, "SELECT COALESCE(MAX(priority), 0.0) FROM replay_buffer")
            min_priority = self._fetch_scalar(connection, "SELECT COALESCE(MIN(priority), 0.0) FROM replay_buffer")
        return {
            "total_items": int(total_items),
            "avg_reward": round(float(avg_reward or 0.0), 3),
            "max_priority": round(float(max_priority or 0.0), 3),
            "min_priority": round(float(min_priority or 0.0), 3),
            "by_bucket": self._distribution_map("priority_bucket"),
            "by_feedback": self._distribution_map("feedback_kind"),
        }

    def _replay_transitions(self, limit: int = 80) -> list[dict[str, Any]]:
        if not self.db_path.exists():
            return []
        with sqlite3.connect(self.db_path) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT replay_id, conversation_id, chat_turn_id, chat_message_index,
                       intent_inference_at_t, action_t, reward_t, done, priority,
                       priority_bucket, feedback_kind, source_kind
                FROM replay_buffer
                ORDER BY priority DESC, chat_turn_id DESC, chat_message_index DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        items = []
        for row in rows:
            action = json.loads(row["action_t"] or "{}")
            items.append(
                {
                    "replay_id": row["replay_id"],
                    "conversation_id": row["conversation_id"],
                    "chat_turn_id": int(row["chat_turn_id"] or 0),
                    "chat_message_index": int(row["chat_message_index"] or 0),
                    "intent_inference_at_t": str(row["intent_inference_at_t"] or "")[:140],
                    "action": action.get("command_preview") or action.get("action_id") or "(none)",
                    "reward_t": round(float(row["reward_t"] or 0.0), 3),
                    "done": bool(row["done"]),
                    "priority": round(float(row["priority"] or 0.0), 3),
                    "priority_bucket": row["priority_bucket"],
                    "feedback_kind": row["feedback_kind"],
                    "source_kind": row["source_kind"],
                }
            )
        return items

    def _replay_quality(self, *, stats: dict[str, Any], transitions: list[dict[str, Any]]) -> list[dict[str, Any]]:
        rewards = [float(item["reward_t"]) for item in transitions]
        abs_rewards = [abs(value) for value in rewards]
        buckets = Counter(str(item["priority_bucket"] or "standard") for item in transitions)
        recent_share = round((buckets.get("drift", 0) + buckets.get("failure", 0)) / len(transitions), 3) if transitions else 0.0
        return [
            {"label": "reward range", "value": f"{min(rewards):.3f} .. {max(rewards):.3f}" if rewards else "n/a"},
            {"label": "avg |reward|", "value": round(sum(abs_rewards) / len(abs_rewards), 3) if abs_rewards else 0.0},
            {"label": "drift+failure share", "value": recent_share},
            {"label": "bucket count", "value": len(stats.get("by_bucket", {}))},
        ]

    def _distribution_map(self, column: str) -> dict[str, int]:
        return {item["key"]: item["count"] for item in self._distribution(column)}

    def _is_within_scan_roots(self, path: Path) -> bool:
        try:
            resolved = path.resolve()
        except OSError:
            return False
        for root in self.scan_roots:
            try:
                resolved.relative_to(root)
                return True
            except ValueError:
                continue
        return False

    def _test_runs_root(self) -> Path:
        for root in self.scan_roots:
            candidate = root / "test_runs"
            if candidate.exists():
                return candidate
        fallback_root = self.scan_roots[-1] if self.scan_roots else Path.cwd()
        return fallback_root / "test_runs"

    @staticmethod
    def _fetch_scalar(connection: sqlite3.Connection, query: str) -> Any:
        row = connection.execute(query).fetchone()
        return row[0] if row else 0

    @staticmethod
    def _decode_row(row: sqlite3.Row | None, json_columns: set[str]) -> dict[str, Any] | None:
        if row is None:
            return None
        decoded: dict[str, Any] = {}
        for key in row.keys():
            value = row[key]
            if key in json_columns and value is not None:
                decoded[key] = json.loads(value)
            else:
                decoded[key] = value
        return decoded

    @staticmethod
    def _classify_manifest(manifest_path: Path, manifest: dict[str, Any]) -> dict[str, Any] | None:
        base = {
            "path": str(manifest_path.parent),
            "manifest_path": str(manifest_path),
            "version": manifest.get("version"),
            "created_at": manifest.get("created_at"),
        }
        if "tasks" in manifest and "source_corpus_dir" in manifest:
            return {
                **base,
                "kind": "targets",
                "tasks": list(manifest.get("tasks", {}).keys()),
                "source_corpus_dir": manifest.get("source_corpus_dir"),
            }
        if "train_path" in manifest and "validation_path" in manifest and "source_bundle_count" in manifest:
            return {
                **base,
                "kind": "corpus",
                "train_items": manifest.get("train_items", 0),
                "validation_items": manifest.get("validation_items", 0),
                "source_bundle_count": manifest.get("source_bundle_count", 0),
            }
        if "dataset_path" in manifest and "bucket_counts" in manifest:
            return {
                **base,
                "kind": "bundle",
                "exported_items": manifest.get("exported_items", 0),
                "bucket_counts": manifest.get("bucket_counts", {}),
            }
        return None
