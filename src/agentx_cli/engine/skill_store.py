from __future__ import annotations

import json
import re
from pathlib import Path

from agentx_cli.engine.schemas import SkillDefinition


class SkillStoreError(RuntimeError):
    pass


class SkillStore:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or Path.cwd() / ".skills"
        self.root.mkdir(parents=True, exist_ok=True)

    def list_skill_names(self) -> list[str]:
        skill_names: list[str] = []
        for path in sorted(self.root.glob("*.json")):
            try:
                skill_names.append(self.load(path.stem).name)
            except SkillStoreError:
                skill_names.append(f"{path.stem} [corrompida]")
        return skill_names

    def load(self, name: str) -> SkillDefinition:
        path = self._path_for(name)
        if not path.exists():
            raise SkillStoreError(f"Skill `{name}` não encontrada.")
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            return SkillDefinition.model_validate(payload)
        except Exception as exc:  # noqa: BLE001
            raise SkillStoreError(f"Falha ao carregar skill `{name}`: arquivo corrompido.") from exc

    def save(self, skill: SkillDefinition) -> Path:
        path = self._path_for(skill.name)
        try:
            path.write_text(
                json.dumps(skill.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
        except Exception as exc:  # noqa: BLE001
            raise SkillStoreError(f"Falha ao salvar skill `{skill.name}`.") from exc
        return path

    def delete(self, name: str) -> None:
        path = self._path_for(name)
        if not path.exists():
            raise SkillStoreError(f"Skill `{name}` não encontrada.")
        try:
            path.unlink()
        except Exception as exc:  # noqa: BLE001
            raise SkillStoreError(f"Falha ao remover skill `{name}`.") from exc

    def exists(self, name: str) -> bool:
        return self._path_for(name).exists()

    def _path_for(self, name: str) -> Path:
        normalized = self._normalize_name(name)
        return self.root / f"{normalized}.json"

    @staticmethod
    def _normalize_name(name: str) -> str:
        normalized = re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip())
        normalized = re.sub(r"_+", "_", normalized).strip("_")
        if not normalized:
            raise SkillStoreError("Nome de skill inválido.")
        return normalized.lower()
