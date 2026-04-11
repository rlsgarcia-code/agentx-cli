from __future__ import annotations

import re
import shlex
from dataclasses import dataclass
from typing import Callable

from agentx_cli.engine.runtime.strategy import AgentXPromptProfile
from agentx_cli.engine.shell.results import MultiBlockResult, RenderResult, SectionedListResult, StatusResult, TextBlockResult
from agentx_cli.engine.schemas import AgentState, ParsedCommand

AGENTX_TASK_PROMPT_PROFILE = AgentXPromptProfile(
    suggestions=[
        "@help",
        '@add "Ship phase 5"',
        "@list",
        "@done 1",
        "@delete 1",
        "@clear",
        "exit",
        "quit",
    ],
    tips={
        "@add": "Add a task with free-form text.",
        "@list": "List all tasks and their current status.",
        "@done": "Mark a task as done by numeric id.",
        "@delete": "Delete a task by numeric id.",
        "@clear": "Remove all tasks.",
        "@help": "Show the task command reference.",
        "exit": "Quit the CLI.",
        "quit": "Quit the CLI.",
    },
    prompt_name="tasks",
    title="AgentX Task CLI",
    subtitle="Manage an in-memory task list with the same shell, prompt, tips, and renderer.",
    tips_line="use setas for history, Tab for autocomplete.",
)


@dataclass
class TaskItem:
    id: int
    title: str
    done: bool = False


class AgentXTaskStrategy:
    def __init__(self) -> None:
        self._prompt_profile = AGENTX_TASK_PROMPT_PROFILE
        self._tasks: list[TaskItem] = []
        self._next_id = 1

    @property
    def prompt_profile(self) -> AgentXPromptProfile:
        return self._prompt_profile

    def start_session(self, emit_info: Callable[[str], None]) -> None:
        return None

    def stop_session(self) -> None:
        return None

    def handle_session_input(self, text: str, state: AgentState) -> tuple[bool, RenderResult | None]:
        return False, None

    def parse_command(self, text: str) -> ParsedCommand:
        stripped = text.strip()
        if not stripped.startswith("@"):
            raise ValueError("Direct commands must start with `@`.")

        tokens = shlex.split(stripped)
        if not tokens:
            raise ValueError("Empty command.")

        command_token = tokens[0][1:].lower()
        rest = tokens[1:]

        if command_token == "help":
            if rest:
                raise ValueError("`@help` does not accept extra arguments.")
            return ParsedCommand(kind="help_command", command="help", raw_input=stripped)
        if command_token == "list":
            if rest:
                raise ValueError("`@list` does not accept extra arguments.")
            return ParsedCommand(kind="task_command", command="list", raw_input=stripped)
        if command_token == "clear":
            if rest:
                raise ValueError("`@clear` does not accept extra arguments.")
            return ParsedCommand(kind="task_command", command="clear", raw_input=stripped)
        if command_token == "add":
            if not rest:
                raise ValueError("Use `@add <task>`.")
            return ParsedCommand(kind="task_command", command="add", args={"title": " ".join(rest).strip()}, raw_input=stripped)
        if command_token in {"done", "delete"}:
            if len(rest) != 1 or not rest[0].isdigit():
                raise ValueError(f"Use `@{command_token} <task_id>`.")
            return ParsedCommand(
                kind="task_command",
                command=command_token,
                args={"task_id": int(rest[0])},
                raw_input=stripped,
            )

        raise ValueError(f"Unknown command: @{command_token}")

    def resolve_implicit_command(self, text: str, state: AgentState) -> ParsedCommand | None:
        return None

    def execute_command(self, command: ParsedCommand, state: AgentState) -> RenderResult:
        if command.kind == "help_command":
            return self.help_text()

        state.task.current_goal = command.raw_input
        state.task.current_step = command.command
        state.task.status = "done"

        if command.command == "add":
            title = str(command.args.get("title") or "").strip()
            task = TaskItem(id=self._next_id, title=title)
            self._next_id += 1
            self._tasks.append(task)
            return StatusResult(level="success", message=f"Added task {task.id}: `{task.title}`")

        if command.command == "list":
            return self._list_result()

        if command.command == "done":
            task = self._require_task(int(command.args["task_id"]))
            task.done = True
            return StatusResult(level="success", message=f"Completed task {task.id}: `{task.title}`")

        if command.command == "delete":
            task = self._require_task(int(command.args["task_id"]))
            self._tasks = [item for item in self._tasks if item.id != task.id]
            return StatusResult(level="success", message=f"Deleted task {task.id}: `{task.title}`")

        if command.command == "clear":
            cleared = len(self._tasks)
            self._tasks = []
            return StatusResult(level="warning", message=f"Cleared {cleared} task(s).")

        return StatusResult(level="error", message=f"Unsupported command: {command.command}")

    def run_natural_language(self, text: str, state: AgentState) -> tuple[RenderResult, AgentState]:
        state.record_user_message(text)
        lowered = text.strip().lower()
        result: RenderResult

        if lowered.startswith(("add ", "create task ", "remember to ")):
            title = re.sub(r"^(add|create task|remember to)\s+", "", text.strip(), flags=re.IGNORECASE).strip()
            result = self.execute_command(
                ParsedCommand(kind="task_command", command="add", args={"title": title}, raw_input=text),
                state,
            )
        elif lowered in {"list", "list tasks", "show tasks", "what are my tasks"}:
            result = self._list_result()
        elif match := re.match(r"^(done|complete|finish)\s+(\d+)$", lowered):
            result = self.execute_command(
                ParsedCommand(kind="task_command", command="done", args={"task_id": int(match.group(2))}, raw_input=text),
                state,
            )
        else:
            result = MultiBlockResult(
                blocks=[
                    TextBlockResult(text="I can manage a lightweight task list."),
                    self.help_text(),
                ]
            )

        rendered_preview = result.message if isinstance(result, StatusResult) else "Task strategy response"
        state.record_agent_message(rendered_preview)
        state.final_response = rendered_preview
        return result, state

    def handle_path_input(self, text: str, state: AgentState, runtime: object) -> RenderResult | None:
        return None

    def help_text(self) -> RenderResult:
        sections = [
            "Comandos disponíveis",
            "",
            "Task commands",
            "- @add <texto>: adiciona uma task",
            "- @list: lista tasks",
            "- @done <id>: marca uma task como concluída",
            "- @delete <id>: remove uma task",
            "- @clear: limpa todas as tasks",
            "- @help: mostra esta lista",
            "- exit ou quit: encerra o CLI",
            "",
            "Exemplos rápidos",
            '- @add "Ship phase 5"',
            "- @list",
            "- @done 1",
        ]
        return TextBlockResult(text="\n".join(sections))

    def _list_result(self) -> RenderResult:
        if not self._tasks:
            return TextBlockResult(text="No tasks yet.")
        items = [f"{task.id}. [{'x' if task.done else ' '}] {task.title}" for task in self._tasks]
        return SectionedListResult(heading="Tasks:", items=items)

    def _require_task(self, task_id: int) -> TaskItem:
        for task in self._tasks:
            if task.id == task_id:
                return task
        raise ValueError(f"Task {task_id} does not exist.")
