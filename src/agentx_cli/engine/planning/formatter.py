from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class PlanningTargetFormatter:
    SUPPORTED_TASKS = ("next_step", "accept_reject", "action_ranking")

    def format_corpus(
        self,
        corpus_dir: Path,
        output_dir: Path,
        *,
        tasks: list[str] | None = None,
    ) -> dict[str, object]:
        selected_tasks = [task for task in (tasks or list(self.SUPPORTED_TASKS)) if task in self.SUPPORTED_TASKS]
        if not selected_tasks:
            raise ValueError("No supported tasks selected.")

        corpus_dir = self._resolve_corpus_dir(corpus_dir)
        manifest_path = corpus_dir / "manifest.json"
        train_path = corpus_dir / "train.jsonl"
        validation_path = corpus_dir / "validation.jsonl"
        if not manifest_path.exists() or not train_path.exists() or not validation_path.exists():
            raise ValueError("Corpus directory must contain manifest.json, train.jsonl, and validation.jsonl.")

        corpus_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        train_records = self._load_jsonl(train_path)
        validation_records = self._load_jsonl(validation_path)

        output_dir.mkdir(parents=True, exist_ok=True)
        version = datetime.now(timezone.utc).strftime("formatted_%Y%m%dT%H%M%SZ")
        formatted_dir = output_dir / version
        formatted_dir.mkdir(parents=True, exist_ok=True)

        task_outputs: dict[str, dict[str, object]] = {}
        for task in selected_tasks:
            task_train = self._format_records(train_records, task)
            task_validation = self._format_records(validation_records, task)
            task_train_path = formatted_dir / f"{task}_train.jsonl"
            task_validation_path = formatted_dir / f"{task}_validation.jsonl"
            self._write_jsonl(task_train_path, task_train)
            self._write_jsonl(task_validation_path, task_validation)
            task_outputs[task] = {
                "train_path": str(task_train_path),
                "validation_path": str(task_validation_path),
                "train_items": len(task_train),
                "validation_items": len(task_validation),
            }

        output_manifest = {
            "version": version,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "source_corpus_dir": str(corpus_dir),
            "source_manifest_path": str(manifest_path),
            "source_manifest_version": corpus_manifest.get("version"),
            "tasks": task_outputs,
        }
        output_manifest_path = formatted_dir / "manifest.json"
        output_manifest_path.write_text(
            json.dumps(output_manifest, ensure_ascii=True, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        return {
            "formatted_dir": str(formatted_dir),
            "manifest_path": str(output_manifest_path),
            "tasks": task_outputs,
            "version": version,
            "source_corpus_dir": str(corpus_dir),
        }

    @staticmethod
    def _resolve_corpus_dir(corpus_dir: Path) -> Path:
        if (corpus_dir / "manifest.json").exists():
            return corpus_dir
        candidates = sorted(
            [path.parent for path in corpus_dir.glob("*/manifest.json")],
            reverse=True,
        )
        if candidates:
            return candidates[0]
        return corpus_dir

    @staticmethod
    def _load_jsonl(path: Path) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            records.append(json.loads(line))
        return records

    def _format_records(self, records: list[dict[str, Any]], task: str) -> list[dict[str, Any]]:
        formatted: list[dict[str, Any]] = []
        for record in records:
            item = self._format_record(record, task)
            if item is not None:
                formatted.append(item)
        return formatted

    def _format_record(self, record: dict[str, Any], task: str) -> dict[str, Any] | None:
        state_t = dict(record.get("state_t") or {})
        action_t = dict(record.get("action_t") or {})
        if not state_t or not action_t:
            return None

        base = {
            "replay_id": record.get("replay_id"),
            "conversation_id": record.get("conversation_id"),
            "chat_turn_id": record.get("chat_turn_id"),
            "chat_message_index": record.get("chat_message_index"),
            "intent_inference_at_t": record.get("intent_inference_at_t"),
            "priority": record.get("priority"),
            "priority_bucket": record.get("priority_bucket"),
            "feedback_kind": record.get("feedback_kind"),
        }

        if task == "next_step":
            return {
                **base,
                "input": {
                    "intent": record.get("intent_inference_at_t"),
                    "focused_namespaces": state_t.get("focused_namespaces", []),
                    "active_namespaces": state_t.get("active_namespaces", []),
                    "candidate_actions": state_t.get("candidate_actions", []),
                },
                "target": {
                    "action_id": action_t.get("action_id"),
                    "namespace": action_t.get("namespace"),
                    "command_preview": action_t.get("command_preview"),
                },
            }

        if task == "accept_reject":
            label = 1 if str(record.get("feedback_kind") or "") in {"user_accept", "implicit_follow"} else 0
            return {
                **base,
                "input": {
                    "intent": record.get("intent_inference_at_t"),
                    "action": action_t,
                    "priority_bucket": record.get("priority_bucket"),
                },
                "target": {
                    "label": label,
                },
            }

        if task == "action_ranking":
            candidate_actions = list(state_t.get("candidate_actions") or [])
            if not candidate_actions:
                return None
            selected_action_id = str(action_t.get("action_id") or "")
            ranked_candidates = []
            for candidate in candidate_actions:
                candidate_dict = dict(candidate or {})
                ranked_candidates.append(
                    {
                        "action_id": candidate_dict.get("action_id"),
                        "command_preview": candidate_dict.get("command_preview"),
                        "namespace": candidate_dict.get("namespace"),
                        "selected": candidate_dict.get("action_id") == selected_action_id,
                    }
                )
            return {
                **base,
                "input": {
                    "intent": record.get("intent_inference_at_t"),
                    "candidate_actions": ranked_candidates,
                },
                "target": {
                    "selected_action_id": selected_action_id,
                },
            }

        return None

    @staticmethod
    def _write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
        with path.open("w", encoding="utf-8") as handle:
            for record in records:
                handle.write(json.dumps(record, ensure_ascii=True, sort_keys=True))
                handle.write("\n")
