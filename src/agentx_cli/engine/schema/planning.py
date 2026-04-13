from __future__ import annotations

from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


class PlanningState(BaseModel):
    session_id: str = Field(default_factory=lambda: uuid4().hex)
    conversation_id: str = Field(default_factory=lambda: uuid4().hex)
    chat_turn_counter: int = 0
    round_override_namespace: str | None = None
    current_system_context: str | None = None
    last_intent_inference: str | None = None
    last_chosen_action: str | None = None
    last_chosen_action_value: float | None = None
    last_suggested_action_id: str | None = None
    last_suggested_namespace: str | None = None
    last_suggested_step_summary: str | None = None
    last_suggested_command_preview: str | None = None
    last_selection_origin: str | None = None
    last_selection_confidence: float | None = None
    last_candidate_actions: list[dict[str, Any]] = Field(default_factory=list)
    last_relevant_namespaces: list[str] = Field(default_factory=list)
    last_history_window_ref: dict[str, int] = Field(default_factory=dict)
    last_planning_event_id: str | None = None
    last_execution_event_id: str | None = None
    last_feedback_event_id: str | None = None
    last_execution_result: dict[str, Any] = Field(default_factory=dict)
