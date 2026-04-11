from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class ParsedCommand(BaseModel):
    kind: Literal["browser_command", "generate", "record_command", "skill_command", "help_command", "task_command", "config_command", "plugin_command", "plugin_manager_command"]
    command: str
    args: dict[str, Any] = Field(default_factory=dict)
    raw_input: str
