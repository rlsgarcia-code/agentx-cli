from __future__ import annotations

from agentx_cli.engine.schema.agent import AgentIntent, GraphState
from agentx_cli.engine.schema.browser import (
    BrowserSearchResults,
    BrowserState,
    InteractiveElement,
    InteractiveElementsResult,
    PageMetadata,
    PageTextResult,
    SearchResult,
    ToolResult,
)
from agentx_cli.engine.schema.commands import ParsedCommand
from agentx_cli.engine.schema.common import FinalAnswer, MessageEntry
from agentx_cli.engine.schema.planning import PlanningState
from agentx_cli.engine.schema.recording import ProceduralStep, RecordingRawEvent, RecordingState, SkillDefinition
from agentx_cli.engine.schema.state import AgentState, ConversationState, FocusState, GenerateState, SettingsState, SlashNavigatorState, TaskState


AgentState.model_rebuild()
