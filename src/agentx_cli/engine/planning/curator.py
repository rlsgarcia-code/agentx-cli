from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from .models import ReplayBufferItem
from .store import PlanningStore


class PlanningDatasetCurator:
    def __init__(self, store: PlanningStore) -> None:
        self.store = store

    def curate_dataset_bundle(
        self,
        output_dir: Path,
        *,
        strategy: str = "diverse",
        batch_size: int = 256,
        min_priority: float = 0.0,
    ) -> dict[str, object]:
        output_dir.mkdir(parents=True, exist_ok=True)
        version = datetime.now(timezone.utc).strftime("planner_%Y%m%dT%H%M%SZ")
        bundle_dir = output_dir / version
        bundle_dir.mkdir(parents=True, exist_ok=True)

        dataset_path = bundle_dir / "train.jsonl"
        export_summary = self.store.export_replay_buffer(
            dataset_path,
            batch_size=batch_size,
            min_priority=min_priority,
            strategy=strategy,
        )
        items = self.store.sample_replay_batch(
            batch_size=batch_size,
            min_priority=min_priority,
            strategy=strategy,
        )
        manifest = self._build_manifest(
            version=version,
            strategy=strategy,
            batch_size=batch_size,
            min_priority=min_priority,
            dataset_path=dataset_path,
            items=items,
            export_summary=export_summary,
        )
        manifest_path = bundle_dir / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=True, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return {
            "bundle_dir": str(bundle_dir),
            "manifest_path": str(manifest_path),
            "dataset_path": str(dataset_path),
            "version": version,
            "exported_items": export_summary["exported_items"],
            "strategy": strategy,
            "batch_size": batch_size,
            "min_priority": min_priority,
        }

    @staticmethod
    def _build_manifest(
        *,
        version: str,
        strategy: str,
        batch_size: int,
        min_priority: float,
        dataset_path: Path,
        items: list[ReplayBufferItem],
        export_summary: dict[str, object],
    ) -> dict[str, object]:
        bucket_counts = Counter(item.priority_bucket for item in items)
        feedback_counts = Counter(item.feedback_kind or "(none)" for item in items)
        rewards = [item.reward_t for item in items]
        priorities = [item.priority for item in items]
        conversation_ids = sorted({item.conversation_id for item in items})
        return {
            "version": version,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "dataset_path": str(dataset_path),
            "strategy": strategy,
            "batch_size": batch_size,
            "min_priority": min_priority,
            "exported_items": export_summary["exported_items"],
            "reward_stats": {
                "count": len(rewards),
                "avg": round(sum(rewards) / len(rewards), 3) if rewards else 0.0,
                "max": round(max(rewards), 3) if rewards else 0.0,
                "min": round(min(rewards), 3) if rewards else 0.0,
            },
            "priority_stats": {
                "count": len(priorities),
                "avg": round(sum(priorities) / len(priorities), 3) if priorities else 0.0,
                "max": round(max(priorities), 3) if priorities else 0.0,
                "min": round(min(priorities), 3) if priorities else 0.0,
            },
            "bucket_counts": dict(sorted(bucket_counts.items())),
            "feedback_counts": dict(sorted(feedback_counts.items())),
            "conversation_count": len(conversation_ids),
            "conversation_ids": conversation_ids,
        }
