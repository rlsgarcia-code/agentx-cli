from __future__ import annotations

from typing import Any, Literal, TypedDict

from pydantic import BaseModel, Field


class AgentIntent(BaseModel):
    needs_browser: bool
    action_type: Literal["answer_only", "tool_call", "finish"]
    goal: str
    plan: list[str] = Field(default_factory=list)
    current_step: str
    tool_name: str | None = None
    tool_args: dict[str, Any] = Field(default_factory=dict)
    response_strategy: str


class GraphState(TypedDict, total=False):
    conversation: dict[str, Any]
    browser: dict[str, Any]
    task: dict[str, Any]
    generate: dict[str, Any]
    settings: dict[str, Any]
    recording: dict[str, Any]
    intent: dict[str, Any] | None
    pending_tool_name: str | None
    pending_tool_args: dict[str, Any]
    last_tool_result: dict[str, Any] | None
    final_response: str | None
    iteration_count: int
    consecutive_failures: int
    incoming_user_message: str
