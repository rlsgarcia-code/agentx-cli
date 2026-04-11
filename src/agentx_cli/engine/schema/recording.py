from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class RecordingRawEvent(BaseModel):
    timestamp: float
    source: Literal["manual", "system"] = "manual"
    event_type: Literal["goto", "click", "input", "press", "submit", "scroll"]
    data: dict[str, Any] = Field(default_factory=dict)


class ProceduralStep(BaseModel):
    action: Literal["goto_url", "click", "type_text", "press_key", "scroll"]
    args: dict[str, Any] = Field(default_factory=dict)


class SkillDefinition(BaseModel):
    name: str
    description: str = "Fluxo gravado no navegador"
    steps: list[ProceduralStep] = Field(default_factory=list)
    created_at: datetime | None = None


class RecordingState(BaseModel):
    session_mode: Literal["idle", "recording", "post_record_review"] = "idle"
    recording_active: bool = False
    recording_started_at: datetime | None = None
    recording_raw_events: list[RecordingRawEvent] = Field(default_factory=list)
    recording_normalized_steps: list[ProceduralStep] = Field(default_factory=list)
    pending_recording_preview: list[str] = Field(default_factory=list)
    pending_skill_save_confirmation: bool = False
    pending_skill_name: str | None = None
    last_saved_skill: str | None = None
