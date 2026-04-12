from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class PlanningTrainingWorker:
    def build_training_corpus(
        self,
        bundles_root: Path,
        output_dir: Path,
        *,
        strategy: str = "diverse",
        validation_ratio: float = 0.2,
        bundle_limit: int | None = None,
        max_items: int | None = None,
    ) -> dict[str, object]:
        bundles = self._discover_bundles(bundles_root)
        if bundle_limit is not None:
            bundles = bundles[: max(1, bundle_limit)]
        records = self._load_records(bundles)
        records = self._deduplicate_records(records)
        if max_items is not None:
            records = records[: max(1, max_items)]

        train_records, validation_records = self._split_records(records, validation_ratio=validation_ratio)

        output_dir.mkdir(parents=True, exist_ok=True)
        version = datetime.now(timezone.utc).strftime("training_%Y%m%dT%H%M%SZ")
        corpus_dir = output_dir / version
        corpus_dir.mkdir(parents=True, exist_ok=True)

        train_path = corpus_dir / "train.jsonl"
        validation_path = corpus_dir / "validation.jsonl"
        manifest_path = corpus_dir / "manifest.json"

        self._write_jsonl(train_path, train_records)
        self._write_jsonl(validation_path, validation_records)

        manifest = self._build_manifest(
            version=version,
            bundles=bundles,
            strategy=strategy,
            validation_ratio=validation_ratio,
            max_items=max_items,
            train_records=train_records,
            validation_records=validation_records,
            train_path=train_path,
            validation_path=validation_path,
        )
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=True, indent=2, sort_keys=True) + "\n", encoding="utf-8")

        return {
            "corpus_dir": str(corpus_dir),
            "manifest_path": str(manifest_path),
            "train_path": str(train_path),
            "validation_path": str(validation_path),
            "version": version,
            "source_bundles": len(bundles),
            "train_items": len(train_records),
            "validation_items": len(validation_records),
            "validation_ratio": validation_ratio,
            "strategy": strategy,
        }

    @staticmethod
    def _discover_bundles(bundles_root: Path) -> list[dict[str, Any]]:
        if not bundles_root.exists():
            return []
        bundles: list[dict[str, Any]] = []
        for manifest_path in sorted(bundles_root.glob("*/manifest.json"), reverse=True):
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            train_path = manifest_path.parent / "train.jsonl"
            if not train_path.exists():
                continue
            bundles.append(
                {
                    "manifest_path": manifest_path,
                    "bundle_dir": manifest_path.parent,
                    "manifest": manifest,
                    "train_path": train_path,
                }
            )
        return bundles

    @staticmethod
    def _load_records(bundles: list[dict[str, Any]]) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        for bundle in bundles:
            manifest = dict(bundle["manifest"])
            train_path = Path(bundle["train_path"])
            for line in train_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                record = json.loads(line)
                record["_source_bundle_version"] = manifest.get("version")
                record["_source_bundle_dir"] = str(bundle["bundle_dir"])
                records.append(record)
        records.sort(
            key=lambda item: (
                -float(item.get("priority") or 0.0),
                str(item.get("_source_bundle_version") or ""),
                str(item.get("replay_id") or ""),
            )
        )
        return records

    @staticmethod
    def _deduplicate_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        by_replay_id: dict[str, dict[str, Any]] = {}
        for record in records:
            replay_id = str(record.get("replay_id") or "")
            if not replay_id:
                continue
            current = by_replay_id.get(replay_id)
            if current is None or float(record.get("priority") or 0.0) > float(current.get("priority") or 0.0):
                by_replay_id[replay_id] = record
        deduped = list(by_replay_id.values())
        deduped.sort(key=lambda item: (-float(item.get("priority") or 0.0), str(item.get("replay_id") or "")))
        return deduped

    @staticmethod
    def _split_records(records: list[dict[str, Any]], *, validation_ratio: float) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        ratio = min(max(validation_ratio, 0.0), 0.5)
        by_bucket: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for record in records:
            bucket = str(record.get("priority_bucket") or "standard")
            by_bucket[bucket].append(record)

        train_records: list[dict[str, Any]] = []
        validation_records: list[dict[str, Any]] = []
        for bucket in sorted(by_bucket):
            items = by_bucket[bucket]
            validation_count = int(round(len(items) * ratio))
            if len(items) > 1 and validation_count == 0 and ratio > 0:
                validation_count = 1
            validation_count = min(validation_count, max(0, len(items) - 1))
            validation_records.extend(items[:validation_count])
            train_records.extend(items[validation_count:])
        if len(records) > 1 and ratio > 0 and not validation_records and train_records:
            validation_records.append(train_records.pop())
        train_records.sort(key=lambda item: (-float(item.get("priority") or 0.0), str(item.get("replay_id") or "")))
        validation_records.sort(key=lambda item: (-float(item.get("priority") or 0.0), str(item.get("replay_id") or "")))
        return train_records, validation_records

    @staticmethod
    def _write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
        with path.open("w", encoding="utf-8") as handle:
            for record in records:
                handle.write(json.dumps(record, ensure_ascii=True, sort_keys=True))
                handle.write("\n")

    @staticmethod
    def _build_manifest(
        *,
        version: str,
        bundles: list[dict[str, Any]],
        strategy: str,
        validation_ratio: float,
        max_items: int | None,
        train_records: list[dict[str, Any]],
        validation_records: list[dict[str, Any]],
        train_path: Path,
        validation_path: Path,
    ) -> dict[str, Any]:
        combined = train_records + validation_records
        bucket_counts = Counter(str(record.get("priority_bucket") or "standard") for record in combined)
        feedback_counts = Counter(str(record.get("feedback_kind") or "(none)") for record in combined)
        return {
            "version": version,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "strategy": strategy,
            "validation_ratio": validation_ratio,
            "max_items": max_items,
            "source_bundle_count": len(bundles),
            "source_bundles": [str(bundle["bundle_dir"]) for bundle in bundles],
            "train_path": str(train_path),
            "validation_path": str(validation_path),
            "train_items": len(train_records),
            "validation_items": len(validation_records),
            "bucket_counts": dict(sorted(bucket_counts.items())),
            "feedback_counts": dict(sorted(feedback_counts.items())),
        }
