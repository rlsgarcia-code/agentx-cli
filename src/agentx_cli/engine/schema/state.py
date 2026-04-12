from __future__ import annotations

import os
from typing import Any, Literal

from pydantic import BaseModel, Field

from agentx_cli.engine.schema.browser import BrowserState, InteractiveElement
from agentx_cli.engine.schema.common import MessageEntry
from agentx_cli.engine.schema.planning import PlanningState
from agentx_cli.engine.schema.recording import RecordingState


class ConversationState(BaseModel):
    messages: list[MessageEntry] = Field(default_factory=list)
    last_user_message: str | None = None
    last_agent_message: str | None = None


class TaskState(BaseModel):
    current_goal: str | None = None
    current_plan: list[str] = Field(default_factory=list)
    current_step: str | None = None
    status: Literal["idle", "running", "waiting", "done", "failed"] = "idle"
    error_message: str | None = None


class GenerateState(BaseModel):
    last_generated_artifact: str | None = None
    last_generated_format: str | None = None


class SettingsState(BaseModel):
    default_search_engine: Literal["www.google.com", "duckduckgo", "brave", "bing", "yahoo"] = Field(
        default_factory=lambda: os.getenv("WEB_CLI_DEFAULT_SEARCH_ENGINE", "www.google.com").strip().lower() or "www.google.com"
    )


class FocusState(BaseModel):
    active_namespaces: list[str] = Field(default_factory=list)
    mode_name: str | None = None


class SlashNavigatorState(BaseModel):
    active: bool = False
    current_path: str | None = None
    entries: list[str] = Field(default_factory=list)


class AgentState(BaseModel):
    conversation: ConversationState = Field(default_factory=ConversationState)
    browser: BrowserState = Field(default_factory=BrowserState)
    task: TaskState = Field(default_factory=TaskState)
    generate: GenerateState = Field(default_factory=GenerateState)
    settings: SettingsState = Field(default_factory=SettingsState)
    focus: FocusState = Field(default_factory=FocusState)
    planning: PlanningState = Field(default_factory=PlanningState)
    slash_navigator: SlashNavigatorState = Field(default_factory=SlashNavigatorState)
    recording: RecordingState = Field(default_factory=RecordingState)
    intent: "AgentIntent | None" = None
    pending_tool_name: str | None = None
    pending_tool_args: dict[str, Any] = Field(default_factory=dict)
    last_tool_result: dict[str, Any] | None = None
    final_response: str | None = None
    iteration_count: int = 0
    consecutive_failures: int = 0

    def to_graph_state(self) -> dict[str, Any]:
        return self.model_dump(mode="python")

    @classmethod
    def from_graph_state(cls, state: dict[str, Any]) -> "AgentState":
        return cls.model_validate(state)

    def apply_tool_result(self, tool_name: str, result: dict[str, Any]) -> None:
        self.browser.last_action = tool_name
        self.browser.last_observation = result

        if result.get("success"):
            self.task.error_message = None
            self.task.status = "running"
            self.consecutive_failures = 0

            if result.get("browser_open") is True or tool_name == "open_browser":
                self.browser.browser_open = True

            if "url" in result:
                self.browser.current_url = result.get("url")
            if "title" in result:
                self.browser.current_title = result.get("title")

            if tool_name in {"goto_url", "click", "go_back"}:
                self.browser.last_page_text = None
                self.browser.last_interactive_elements = []

            if tool_name == "extract_page_text":
                self.browser.last_page_text = result.get("text")

            if tool_name == "list_interactive_elements":
                elements = result.get("elements", [])
                self.browser.last_interactive_elements = [
                    element if isinstance(element, InteractiveElement) else InteractiveElement.model_validate(element)
                    for element in elements
                ]
        else:
            self.task.error_message = result.get("message")
            self.task.status = "failed"
            self.consecutive_failures += 1

    def record_user_message(self, content: str) -> None:
        self.conversation.messages.append(MessageEntry(role="user", content=content))
        self.conversation.last_user_message = content

    def record_agent_message(self, content: str) -> None:
        self.conversation.messages.append(MessageEntry(role="assistant", content=content))
        self.conversation.last_agent_message = content

    def sync_from(self, other: "AgentState") -> None:
        validated = self.__class__.model_validate(other.model_dump(mode="python"))
        self.__dict__.clear()
        self.__dict__.update(validated.__dict__)
