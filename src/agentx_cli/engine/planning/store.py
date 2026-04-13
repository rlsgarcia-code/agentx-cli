from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .models import PlanningReplayEvent, ReplayBufferItem


class PlanningStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _initialize(self) -> None:
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS planning_turns (
                    event_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    conversation_id TEXT NOT NULL,
                    chat_turn_id INTEGER NOT NULL,
                    chat_message_index INTEGER NOT NULL,
                    history_window_ref TEXT NOT NULL,
                    history_window_snapshot TEXT NOT NULL,
                    intent_inference_at_t TEXT NOT NULL,
                    focused_namespaces TEXT NOT NULL,
                    mode_name TEXT,
                    mode_namespace_weights TEXT NOT NULL,
                    active_plugins TEXT NOT NULL,
                    active_namespaces TEXT NOT NULL,
                    candidate_actions TEXT NOT NULL,
                    chosen_action TEXT,
                    chosen_action_value REAL,
                    next_state_ref TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS execution_events (
                    event_id TEXT PRIMARY KEY,
                    planning_event_id TEXT,
                    event_type TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    conversation_id TEXT NOT NULL,
                    chat_turn_id INTEGER NOT NULL,
                    chat_message_index INTEGER NOT NULL,
                    history_window_ref TEXT NOT NULL,
                    history_window_snapshot TEXT NOT NULL,
                    intent_inference_at_t TEXT NOT NULL,
                    focused_namespaces TEXT NOT NULL,
                    mode_name TEXT,
                    mode_namespace_weights TEXT NOT NULL,
                    active_plugins TEXT NOT NULL,
                    active_namespaces TEXT NOT NULL,
                    executed_action TEXT,
                    execution_result TEXT,
                    reward REAL,
                    next_state_ref TEXT NOT NULL,
                    done INTEGER NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS feedback_events (
                    event_id TEXT PRIMARY KEY,
                    planning_event_id TEXT,
                    execution_event_id TEXT,
                    session_id TEXT NOT NULL,
                    conversation_id TEXT NOT NULL,
                    chat_turn_id INTEGER NOT NULL,
                    chat_message_index INTEGER NOT NULL,
                    feedback_kind TEXT NOT NULL,
                    feedback_payload TEXT NOT NULL,
                    reward REAL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS replay_buffer (
                    replay_id TEXT PRIMARY KEY,
                    planning_event_id TEXT,
                    execution_event_id TEXT NOT NULL UNIQUE,
                    feedback_event_id TEXT,
                    session_id TEXT NOT NULL,
                    conversation_id TEXT NOT NULL,
                    chat_turn_id INTEGER NOT NULL,
                    chat_message_index INTEGER NOT NULL,
                    intent_inference_at_t TEXT NOT NULL,
                    state_t TEXT NOT NULL,
                    action_t TEXT NOT NULL,
                    reward_t REAL NOT NULL,
                    next_state_t TEXT NOT NULL,
                    done INTEGER NOT NULL,
                    priority REAL NOT NULL,
                    priority_bucket TEXT NOT NULL DEFAULT 'standard',
                    feedback_kind TEXT,
                    source_kind TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS planning_replay_events (
                    event_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    conversation_id TEXT NOT NULL,
                    chat_turn_id INTEGER NOT NULL,
                    chat_message_index INTEGER NOT NULL,
                    history_window_ref TEXT NOT NULL,
                    history_window_snapshot TEXT NOT NULL,
                    intent_inference_at_t TEXT NOT NULL,
                    focused_namespaces TEXT NOT NULL,
                    mode_name TEXT,
                    mode_namespace_weights TEXT NOT NULL,
                    active_plugins TEXT NOT NULL,
                    active_namespaces TEXT NOT NULL,
                    candidate_actions TEXT NOT NULL,
                    chosen_action TEXT,
                    chosen_action_value REAL,
                    executed_action TEXT,
                    execution_result TEXT,
                    user_feedback TEXT NOT NULL,
                    reward REAL,
                    next_state_ref TEXT NOT NULL,
                    done INTEGER NOT NULL,
                    teacher_model TEXT,
                    student_policy_version TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_planning_turns_conversation_turn ON planning_turns(conversation_id, chat_turn_id, chat_message_index)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_execution_events_conversation_turn ON execution_events(conversation_id, chat_turn_id, chat_message_index)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_feedback_events_conversation_turn ON feedback_events(conversation_id, chat_turn_id, chat_message_index)"
            )
            columns = {
                row[1]
                for row in connection.execute("PRAGMA table_info(replay_buffer)").fetchall()
            }
            if "priority_bucket" not in columns:
                connection.execute("ALTER TABLE replay_buffer ADD COLUMN priority_bucket TEXT NOT NULL DEFAULT 'standard'")
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_replay_buffer_priority ON replay_buffer(priority DESC, chat_turn_id DESC, chat_message_index DESC)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_replay_buffer_bucket ON replay_buffer(priority_bucket, priority DESC, chat_turn_id DESC)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_planning_replay_conversation_turn ON planning_replay_events(conversation_id, chat_turn_id, chat_message_index)"
            )

    def record_event(self, event: PlanningReplayEvent) -> None:
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO planning_replay_events (
                    event_id, event_type, session_id, conversation_id, chat_turn_id, chat_message_index,
                    history_window_ref, history_window_snapshot, intent_inference_at_t,
                    focused_namespaces, mode_name, mode_namespace_weights, active_plugins, active_namespaces,
                    candidate_actions, chosen_action, chosen_action_value, executed_action, execution_result,
                    user_feedback, reward, next_state_ref, done, teacher_model, student_policy_version
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.event_id,
                    event.event_type,
                    event.session_id,
                    event.conversation_id,
                    event.chat_turn_id,
                    event.chat_message_index,
                    json.dumps(event.history_window_ref, ensure_ascii=True, sort_keys=True),
                    json.dumps(event.history_window_snapshot, ensure_ascii=True, sort_keys=True),
                    event.intent_inference_at_t,
                    json.dumps(event.focused_namespaces, ensure_ascii=True),
                    event.mode_name,
                    json.dumps(event.mode_namespace_weights, ensure_ascii=True, sort_keys=True),
                    json.dumps(event.active_plugins, ensure_ascii=True),
                    json.dumps(event.active_namespaces, ensure_ascii=True),
                    json.dumps(event.candidate_actions, ensure_ascii=True, sort_keys=True),
                    json.dumps(event.chosen_action, ensure_ascii=True, sort_keys=True) if event.chosen_action is not None else None,
                    event.chosen_action_value,
                    json.dumps(event.executed_action, ensure_ascii=True, sort_keys=True) if event.executed_action is not None else None,
                    json.dumps(event.execution_result, ensure_ascii=True, sort_keys=True) if event.execution_result is not None else None,
                    json.dumps(event.user_feedback, ensure_ascii=True, sort_keys=True),
                    event.reward,
                    json.dumps(event.next_state_ref, ensure_ascii=True, sort_keys=True),
                    1 if event.done else 0,
                    event.teacher_model,
                    event.student_policy_version,
                ),
            )

    def record_plan_turn(self, event: PlanningReplayEvent) -> None:
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO planning_turns (
                    event_id, session_id, conversation_id, chat_turn_id, chat_message_index,
                    history_window_ref, history_window_snapshot, intent_inference_at_t,
                    focused_namespaces, mode_name, mode_namespace_weights, active_plugins, active_namespaces,
                    candidate_actions, chosen_action, chosen_action_value, next_state_ref
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.event_id,
                    event.session_id,
                    event.conversation_id,
                    event.chat_turn_id,
                    event.chat_message_index,
                    json.dumps(event.history_window_ref, ensure_ascii=True, sort_keys=True),
                    json.dumps(event.history_window_snapshot, ensure_ascii=True, sort_keys=True),
                    event.intent_inference_at_t,
                    json.dumps(event.focused_namespaces, ensure_ascii=True),
                    event.mode_name,
                    json.dumps(event.mode_namespace_weights, ensure_ascii=True, sort_keys=True),
                    json.dumps(event.active_plugins, ensure_ascii=True),
                    json.dumps(event.active_namespaces, ensure_ascii=True),
                    json.dumps(event.candidate_actions, ensure_ascii=True, sort_keys=True),
                    json.dumps(event.chosen_action, ensure_ascii=True, sort_keys=True) if event.chosen_action is not None else None,
                    event.chosen_action_value,
                    json.dumps(event.next_state_ref, ensure_ascii=True, sort_keys=True),
                ),
            )
        self.record_event(event)

    def record_execution_event(self, event: PlanningReplayEvent) -> None:
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO execution_events (
                    event_id, planning_event_id, event_type, session_id, conversation_id, chat_turn_id, chat_message_index,
                    history_window_ref, history_window_snapshot, intent_inference_at_t,
                    focused_namespaces, mode_name, mode_namespace_weights, active_plugins, active_namespaces,
                    executed_action, execution_result, reward, next_state_ref, done
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.event_id,
                    event.planning_event_id,
                    event.event_type,
                    event.session_id,
                    event.conversation_id,
                    event.chat_turn_id,
                    event.chat_message_index,
                    json.dumps(event.history_window_ref, ensure_ascii=True, sort_keys=True),
                    json.dumps(event.history_window_snapshot, ensure_ascii=True, sort_keys=True),
                    event.intent_inference_at_t,
                    json.dumps(event.focused_namespaces, ensure_ascii=True),
                    event.mode_name,
                    json.dumps(event.mode_namespace_weights, ensure_ascii=True, sort_keys=True),
                    json.dumps(event.active_plugins, ensure_ascii=True),
                    json.dumps(event.active_namespaces, ensure_ascii=True),
                    json.dumps(event.executed_action, ensure_ascii=True, sort_keys=True) if event.executed_action is not None else None,
                    json.dumps(event.execution_result, ensure_ascii=True, sort_keys=True) if event.execution_result is not None else None,
                    event.reward,
                    json.dumps(event.next_state_ref, ensure_ascii=True, sort_keys=True),
                    1 if event.done else 0,
                ),
            )
        self.record_event(event)

    def record_feedback_event(self, event: PlanningReplayEvent) -> None:
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO feedback_events (
                    event_id, planning_event_id, execution_event_id, session_id, conversation_id,
                    chat_turn_id, chat_message_index, feedback_kind, feedback_payload, reward
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.event_id,
                    event.planning_event_id,
                    event.execution_event_id,
                    event.session_id,
                    event.conversation_id,
                    event.chat_turn_id,
                    event.chat_message_index,
                    event.feedback_kind or "feedback",
                    json.dumps(event.feedback_payload or {}, ensure_ascii=True, sort_keys=True),
                    event.reward,
                ),
            )
        self.record_event(event)

    def process_replay_backlog(self, limit: int = 128) -> int:
        processed = 0
        with sqlite3.connect(self.db_path) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT
                    ee.event_id AS execution_event_id,
                    ee.planning_event_id AS planning_event_id,
                    ee.event_type AS execution_event_type,
                    ee.session_id AS session_id,
                    ee.conversation_id AS conversation_id,
                    ee.chat_turn_id AS chat_turn_id,
                    ee.chat_message_index AS chat_message_index,
                    ee.intent_inference_at_t AS intent_inference_at_t,
                    ee.history_window_ref AS execution_history_window_ref,
                    ee.history_window_snapshot AS execution_history_window_snapshot,
                    ee.focused_namespaces AS focused_namespaces,
                    ee.mode_name AS mode_name,
                    ee.mode_namespace_weights AS mode_namespace_weights,
                    ee.active_plugins AS active_plugins,
                    ee.active_namespaces AS active_namespaces,
                    ee.executed_action AS executed_action,
                    ee.execution_result AS execution_result,
                    ee.reward AS execution_reward,
                    ee.next_state_ref AS execution_next_state_ref,
                    ee.done AS done,
                    pt.history_window_ref AS planning_history_window_ref,
                    pt.history_window_snapshot AS planning_history_window_snapshot,
                    pt.candidate_actions AS candidate_actions,
                    pt.chosen_action AS chosen_action,
                    pt.chosen_action_value AS chosen_action_value,
                    pt.next_state_ref AS planning_next_state_ref,
                    fe.event_id AS feedback_event_id,
                    fe.feedback_kind AS feedback_kind,
                    fe.feedback_payload AS feedback_payload,
                    fe.reward AS feedback_reward
                FROM execution_events ee
                LEFT JOIN planning_turns pt ON pt.event_id = ee.planning_event_id
                LEFT JOIN feedback_events fe ON fe.rowid = (
                    SELECT f2.rowid
                    FROM feedback_events f2
                    WHERE f2.execution_event_id = ee.event_id
                    ORDER BY f2.created_at DESC, f2.rowid DESC
                    LIMIT 1
                )
                ORDER BY ee.chat_turn_id DESC, ee.chat_message_index DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

            for row in rows:
                state_t = {
                    "conversation_id": row["conversation_id"],
                    "chat_turn_id": row["chat_turn_id"],
                    "chat_message_index": row["chat_message_index"],
                    "intent_inference_at_t": row["intent_inference_at_t"],
                    "focused_namespaces": json.loads(row["focused_namespaces"] or "[]"),
                    "mode_name": row["mode_name"],
                    "mode_namespace_weights": json.loads(row["mode_namespace_weights"] or "{}"),
                    "active_plugins": json.loads(row["active_plugins"] or "[]"),
                    "active_namespaces": json.loads(row["active_namespaces"] or "[]"),
                    "candidate_actions": json.loads(row["candidate_actions"] or "[]"),
                    "chosen_action": json.loads(row["chosen_action"] or "null"),
                    "chosen_action_value": row["chosen_action_value"],
                    "history_window_ref": json.loads(row["planning_history_window_ref"] or row["execution_history_window_ref"] or "{}"),
                    "history_window_snapshot": json.loads(row["planning_history_window_snapshot"] or row["execution_history_window_snapshot"] or "[]"),
                }
                action_t = json.loads(row["executed_action"] or "null") or {}
                execution_result = json.loads(row["execution_result"] or "null") or {}
                planning_next_state_ref = json.loads(row["planning_next_state_ref"] or "{}")
                execution_next_state_ref = json.loads(row["execution_next_state_ref"] or "{}")
                feedback_payload = json.loads(row["feedback_payload"] or "null") or {}
                reward_t = float(row["execution_reward"] or 0.0) + float(row["feedback_reward"] or 0.0)
                done = bool(row["done"])
                feedback_kind = row["feedback_kind"]
                priority_bucket, priority = self._priority_bucket_and_score(
                    reward_t=reward_t,
                    done=done,
                    feedback_kind=feedback_kind,
                    execution_result=execution_result,
                )
                next_state_t = {
                    "conversation_id": row["conversation_id"],
                    "chat_turn_id": row["chat_turn_id"],
                    "chat_message_index": row["chat_message_index"],
                    "history_window_ref": json.loads(row["execution_history_window_ref"] or "{}"),
                    "history_window_snapshot": json.loads(row["execution_history_window_snapshot"] or "[]"),
                    "planning_next_state_ref": planning_next_state_ref,
                    "execution_next_state_ref": execution_next_state_ref,
                    "execution_result": execution_result,
                    "feedback_payload": feedback_payload,
                }
                replay_id = f"replay_{row['execution_event_id']}"
                connection.execute(
                    """
                    INSERT OR REPLACE INTO replay_buffer (
                        replay_id, planning_event_id, execution_event_id, feedback_event_id,
                        session_id, conversation_id, chat_turn_id, chat_message_index,
                        intent_inference_at_t, state_t, action_t, reward_t, next_state_t,
                        done, priority, priority_bucket, feedback_kind, source_kind, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                    """,
                    (
                        replay_id,
                        row["planning_event_id"],
                        row["execution_event_id"],
                        row["feedback_event_id"],
                        row["session_id"],
                        row["conversation_id"],
                        row["chat_turn_id"],
                        row["chat_message_index"],
                        row["intent_inference_at_t"],
                        json.dumps(state_t, ensure_ascii=True, sort_keys=True),
                        json.dumps(action_t, ensure_ascii=True, sort_keys=True),
                        reward_t,
                        json.dumps(next_state_t, ensure_ascii=True, sort_keys=True),
                        1 if done else 0,
                        round(priority, 3),
                        priority_bucket,
                        feedback_kind,
                        row["execution_event_type"] or "execution",
                    ),
                )
                processed += 1
        return processed

    def sample_replay_batch(
        self,
        batch_size: int = 32,
        *,
        min_priority: float = 0.0,
        strategy: str = "priority",
    ) -> list[ReplayBufferItem]:
        with sqlite3.connect(self.db_path) as connection:
            connection.row_factory = sqlite3.Row
            if strategy == "diverse":
                rows = self._sample_diverse_rows(connection, batch_size=batch_size, min_priority=min_priority)
            else:
                rows = connection.execute(
                    """
                    SELECT
                        replay_id, planning_event_id, execution_event_id, feedback_event_id,
                        session_id, conversation_id, chat_turn_id, chat_message_index,
                        intent_inference_at_t, state_t, action_t, reward_t, next_state_t,
                        done, priority, priority_bucket, feedback_kind, source_kind
                    FROM replay_buffer
                    WHERE priority >= ?
                    ORDER BY priority DESC, chat_turn_id DESC, chat_message_index DESC
                    LIMIT ?
                    """,
                    (min_priority, batch_size),
                ).fetchall()
        return self._rows_to_items(rows)

    def replay_buffer_stats(self) -> dict[str, object]:
        with sqlite3.connect(self.db_path) as connection:
            connection.row_factory = sqlite3.Row
            summary = connection.execute(
                """
                SELECT
                    COUNT(*) AS total_items,
                    COALESCE(AVG(reward_t), 0.0) AS avg_reward,
                    COALESCE(MAX(priority), 0.0) AS max_priority,
                    COALESCE(MIN(priority), 0.0) AS min_priority
                FROM replay_buffer
                """
            ).fetchone()
            by_bucket = connection.execute(
                """
                SELECT priority_bucket, COUNT(*) AS count
                FROM replay_buffer
                GROUP BY priority_bucket
                ORDER BY count DESC, priority_bucket ASC
                """
            ).fetchall()
            by_feedback = connection.execute(
                """
                SELECT COALESCE(feedback_kind, '(none)') AS feedback_kind, COUNT(*) AS count
                FROM replay_buffer
                GROUP BY COALESCE(feedback_kind, '(none)')
                ORDER BY count DESC, feedback_kind ASC
                """
            ).fetchall()
        return {
            "total_items": int(summary["total_items"] or 0),
            "avg_reward": round(float(summary["avg_reward"] or 0.0), 3),
            "max_priority": round(float(summary["max_priority"] or 0.0), 3),
            "min_priority": round(float(summary["min_priority"] or 0.0), 3),
            "by_bucket": {row["priority_bucket"]: int(row["count"]) for row in by_bucket},
            "by_feedback": {row["feedback_kind"]: int(row["count"]) for row in by_feedback},
        }

    def export_replay_buffer(
        self,
        output_path: Path,
        *,
        batch_size: int | None = None,
        min_priority: float = 0.0,
        strategy: str = "priority",
    ) -> dict[str, object]:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        if batch_size is None:
            items = self._fetch_export_items(min_priority=min_priority)
        else:
            items = self.sample_replay_batch(batch_size=batch_size, min_priority=min_priority, strategy=strategy)
        with output_path.open("w", encoding="utf-8") as handle:
            for item in items:
                payload = {
                    "replay_id": item.replay_id,
                    "planning_event_id": item.planning_event_id,
                    "execution_event_id": item.execution_event_id,
                    "feedback_event_id": item.feedback_event_id,
                    "session_id": item.session_id,
                    "conversation_id": item.conversation_id,
                    "chat_turn_id": item.chat_turn_id,
                    "chat_message_index": item.chat_message_index,
                    "intent_inference_at_t": item.intent_inference_at_t,
                    "state_t": item.state_t,
                    "action_t": item.action_t,
                    "reward_t": item.reward_t,
                    "next_state_t": item.next_state_t,
                    "done": item.done,
                    "priority": item.priority,
                    "priority_bucket": item.priority_bucket,
                    "feedback_kind": item.feedback_kind,
                    "source_kind": item.source_kind,
                }
                handle.write(json.dumps(payload, ensure_ascii=True, sort_keys=True))
                handle.write("\n")
        return {
            "path": str(output_path),
            "exported_items": len(items),
            "strategy": strategy,
            "batch_size": batch_size,
            "min_priority": min_priority,
        }

    def clear_planning_buffer(self) -> dict[str, int]:
        tables = [
            "replay_buffer",
            "feedback_events",
            "execution_events",
            "planning_turns",
            "planning_replay_events",
        ]
        counts: dict[str, int] = {}
        with sqlite3.connect(self.db_path) as connection:
            for table in tables:
                row = connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
                counts[table] = int(row[0] if row else 0)
            for table in tables:
                connection.execute(f"DELETE FROM {table}")
        return counts

    @staticmethod
    def _priority_bucket_and_score(
        *,
        reward_t: float,
        done: bool,
        feedback_kind: str | None,
        execution_result: dict[str, object],
    ) -> tuple[str, float]:
        followed_suggestion = execution_result.get("followed_suggestion")
        status = str(execution_result.get("status") or "").lower()
        priority = abs(reward_t)

        if feedback_kind == "user_reject":
            return "explicit_reject", round(priority + 2.5, 3)
        if feedback_kind == "user_accept":
            return "explicit_accept", round(priority + 1.75, 3)
        if done or status == "error":
            return "failure", round(priority + 1.5, 3)
        if followed_suggestion is False:
            return "drift", round(priority + 0.75, 3)
        if followed_suggestion is True:
            return "positive_follow", round(priority + 0.25, 3)
        return "standard", round(priority, 3)

    @staticmethod
    def _sample_diverse_rows(connection: sqlite3.Connection, *, batch_size: int, min_priority: float) -> list[sqlite3.Row]:
        bucket_order = ["explicit_reject", "failure", "drift", "explicit_accept", "positive_follow", "standard"]
        rows_by_id: dict[str, sqlite3.Row] = {}
        per_bucket = max(1, batch_size // max(1, len(bucket_order)))
        for bucket in bucket_order:
            rows = connection.execute(
                """
                SELECT
                    replay_id, planning_event_id, execution_event_id, feedback_event_id,
                    session_id, conversation_id, chat_turn_id, chat_message_index,
                    intent_inference_at_t, state_t, action_t, reward_t, next_state_t,
                    done, priority, priority_bucket, feedback_kind, source_kind
                FROM replay_buffer
                WHERE priority >= ? AND priority_bucket = ?
                ORDER BY priority DESC, chat_turn_id DESC, chat_message_index DESC
                LIMIT ?
                """,
                (min_priority, bucket, per_bucket),
            ).fetchall()
            for row in rows:
                rows_by_id[row["replay_id"]] = row
        if len(rows_by_id) < batch_size:
            rows = connection.execute(
                """
                SELECT
                    replay_id, planning_event_id, execution_event_id, feedback_event_id,
                    session_id, conversation_id, chat_turn_id, chat_message_index,
                    intent_inference_at_t, state_t, action_t, reward_t, next_state_t,
                    done, priority, priority_bucket, feedback_kind, source_kind
                FROM replay_buffer
                WHERE priority >= ?
                ORDER BY priority DESC, chat_turn_id DESC, chat_message_index DESC
                LIMIT ?
                """,
                (min_priority, batch_size),
            ).fetchall()
            for row in rows:
                rows_by_id.setdefault(row["replay_id"], row)
                if len(rows_by_id) >= batch_size:
                    break
        return list(rows_by_id.values())[:batch_size]

    def _fetch_export_items(self, *, min_priority: float) -> list[ReplayBufferItem]:
        with sqlite3.connect(self.db_path) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT
                    replay_id, planning_event_id, execution_event_id, feedback_event_id,
                    session_id, conversation_id, chat_turn_id, chat_message_index,
                    intent_inference_at_t, state_t, action_t, reward_t, next_state_t,
                    done, priority, priority_bucket, feedback_kind, source_kind
                FROM replay_buffer
                WHERE priority >= ?
                ORDER BY priority DESC, chat_turn_id DESC, chat_message_index DESC
                """,
                (min_priority,),
            ).fetchall()
        return self._rows_to_items(rows)

    @staticmethod
    def _rows_to_items(rows: list[sqlite3.Row]) -> list[ReplayBufferItem]:
        items: list[ReplayBufferItem] = []
        for row in rows:
            items.append(
                ReplayBufferItem(
                    replay_id=row["replay_id"],
                    planning_event_id=row["planning_event_id"],
                    execution_event_id=row["execution_event_id"],
                    feedback_event_id=row["feedback_event_id"],
                    session_id=row["session_id"],
                    conversation_id=row["conversation_id"],
                    chat_turn_id=row["chat_turn_id"],
                    chat_message_index=row["chat_message_index"],
                    intent_inference_at_t=row["intent_inference_at_t"],
                    state_t=json.loads(row["state_t"] or "{}"),
                    action_t=json.loads(row["action_t"] or "{}"),
                    reward_t=float(row["reward_t"] or 0.0),
                    next_state_t=json.loads(row["next_state_t"] or "{}"),
                    done=bool(row["done"]),
                    priority=float(row["priority"] or 0.0),
                    priority_bucket=row["priority_bucket"] or "standard",
                    feedback_kind=row["feedback_kind"],
                    source_kind=row["source_kind"] or "execution",
                )
            )
        return items
