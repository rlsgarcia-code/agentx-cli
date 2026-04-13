from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class PluginSelectionDescriptor:
    plugin_id: str
    namespaces: list[str]
    purpose: str
    use_when: list[str] = field(default_factory=list)
    avoid_when: list[str] = field(default_factory=list)
    example_requests: list[str] = field(default_factory=list)
    available_use_cases: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class PluginUseCase:
    plugin_id: str
    use_case_id: str
    namespace: str
    summary: str
    when_to_use: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    typical_steps: list[str] = field(default_factory=list)
    command_preview: str = ""
    guardrails: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class PlanningActionCandidate:
    action_id: str
    plugin_id: str
    namespace: str
    summary: str
    command_preview: str
    value: float
    use_case_id: str = ""
    tags: list[str] = field(default_factory=list)
    guardrails: list[str] = field(default_factory=list)
    selection_origin: str = "policy"
    selection_confidence: float | None = None
    selected_by_user: bool = False


@dataclass(frozen=True)
class PlanningDecision:
    event_id: str
    conversation_id: str
    chat_turn_id: int
    chat_message_index: int
    history_window_ref: dict[str, int]
    intent_inference: str
    relevant_namespaces: list[str]
    candidate_actions: list[PlanningActionCandidate]
    chosen_action: PlanningActionCandidate | None
    system_context: str
    round_override_namespace: str | None = None


@dataclass(frozen=True)
class PlanningReplayEvent:
    event_id: str
    event_type: str
    session_id: str
    conversation_id: str
    chat_turn_id: int
    chat_message_index: int
    history_window_ref: dict[str, int]
    history_window_snapshot: list[dict[str, str]]
    intent_inference_at_t: str
    focused_namespaces: list[str]
    mode_name: str | None
    mode_namespace_weights: dict[str, float]
    active_plugins: list[str]
    active_namespaces: list[str]
    candidate_actions: list[dict[str, Any]]
    chosen_action: dict[str, Any] | None
    chosen_action_value: float | None
    executed_action: dict[str, Any] | None
    execution_result: dict[str, Any] | None
    user_feedback: dict[str, Any]
    reward: float | None
    next_state_ref: dict[str, Any]
    done: bool
    planning_event_id: str | None = None
    execution_event_id: str | None = None
    feedback_kind: str | None = None
    feedback_payload: dict[str, Any] | None = None
    teacher_model: str | None = None
    student_policy_version: str | None = None


@dataclass(frozen=True)
class ReplayBufferItem:
    replay_id: str
    planning_event_id: str | None
    execution_event_id: str
    feedback_event_id: str | None
    session_id: str
    conversation_id: str
    chat_turn_id: int
    chat_message_index: int
    intent_inference_at_t: str
    state_t: dict[str, Any]
    action_t: dict[str, Any]
    reward_t: float
    next_state_t: dict[str, Any]
    done: bool
    priority: float
    priority_bucket: str = "standard"
    feedback_kind: str | None = None
    source_kind: str = "execution"
