from __future__ import annotations

from pathlib import Path

from agentx_cli.engine.runtime.strategy import AgentXCliStrategy
from agentx_cli.engine.schemas import AgentState
from agentx_cli.engine.shell.results import MultiBlockResult, RenderResult, SectionedListResult, StatusResult, TextBlockResult
from agentx_cli.engine.shell.renderer import TerminalRenderer
from agentx_cli.engine.terminal import TerminalInput


class EngineSessionRuntime:
    def __init__(
        self,
        strategy: AgentXCliStrategy,
        terminal: TerminalInput,
        renderer: TerminalRenderer,
        initial_state: AgentState | None = None,
        working_directory: Path | None = None,
        sandbox_root: Path | None = None,
    ) -> None:
        self.strategy = strategy
        self.terminal = terminal
        self.renderer = renderer
        self.state = initial_state or AgentState()
        self.sandbox_root = (sandbox_root or working_directory or Path.cwd()).resolve()
        self.working_directory = (working_directory or self.sandbox_root).resolve()
        setattr(self.strategy, "_session_runtime", self)
        self.terminal.set_working_directory_provider(lambda: self.working_directory)
        self.terminal.set_sandbox_root_provider(lambda: self.sandbox_root)

    def run(self) -> None:
        for line in self.renderer.startup_lines(self.strategy.prompt_profile):
            if line:
                print(line)

        self.strategy.start_session(lambda message: self._print_info(message, flush=True))

        try:
            while True:
                user_input = self.terminal.prompt()
                if not user_input:
                    continue
                if user_input.lower() in {"exit", "quit"}:
                    break

                handled, navigator_result = self._handle_slash_navigator_input(user_input)
                if handled:
                    if navigator_result is not None:
                        self._print_output(navigator_result)
                    continue

                if user_input.startswith("/"):
                    output = self._handle_basal_path_input(user_input)
                    if output is None:
                        output = self.strategy.handle_path_input(user_input, self.state, self)
                    if output is not None:
                        self._print_output(output)
                        continue

                try:
                    handled, session_result = self.strategy.handle_session_input(user_input, self.state)
                except (RuntimeError, ValueError) as exc:
                    self._print_error(str(exc))
                    handled, session_result = True, None
                if handled:
                    if session_result is not None:
                        self._print_output(session_result)
                    continue

                if user_input.startswith("@"):
                    try:
                        command = self.strategy.parse_command(user_input)
                        output = self.strategy.execute_command(command=command, state=self.state)
                        self._print_output(output)
                    except (RuntimeError, ValueError) as exc:
                        self._print_error(str(exc))
                    continue

                try:
                    implicit_command = self.strategy.resolve_implicit_command(user_input, self.state)
                except (RuntimeError, ValueError) as exc:
                    self._print_error(str(exc))
                    continue
                if implicit_command is not None:
                    try:
                        output = self.strategy.execute_command(command=implicit_command, state=self.state)
                        self._print_output(output)
                    except (RuntimeError, ValueError) as exc:
                        self._print_error(str(exc))
                    continue

                response, self.state = self.strategy.run_natural_language(text=user_input, state=self.state)
                self._print_output(response)
        finally:
            try:
                self.strategy.stop_session()
            except RuntimeError as exc:
                self._print_warning(str(exc))

    def _print_output(self, text: RenderResult) -> None:
        print(self.renderer.format_output(text))

    def _print_info(self, text: str, *, flush: bool = False) -> None:
        print(self.renderer.format_info(text), flush=flush)

    def _print_error(self, text: str) -> None:
        print(self.renderer.format_error(text))

    def _print_warning(self, text: str) -> None:
        print(self.renderer.format_warning(text))

    def _handle_basal_path_input(self, text: str) -> RenderResult:
        target = self._resolve_basal_path(text)
        if not target.exists():
            return StatusResult(level="error", message=f"Path does not exist: {target}")
        if target.is_dir():
            return self._open_slash_navigator(target)
        return self._attach_file(target)

    def _resolve_basal_path(self, raw: str) -> Path:
        cwd = self.working_directory.resolve()
        sandbox_root = self.sandbox_root.resolve()
        if raw == "/":
            return sandbox_root
        if raw.startswith("/"):
            return self._bounded_path(sandbox_root / raw[1:])
        expanded = Path(raw).expanduser()
        if expanded.is_absolute():
            return self._bounded_path(expanded)
        return self._bounded_path(cwd / expanded)

    def _open_slash_navigator(self, target: Path) -> RenderResult:
        resolved_target = self._bounded_path(target)
        self.working_directory = resolved_target
        entries = sorted(child.name + ("/" if child.is_dir() else "") for child in resolved_target.iterdir())
        self.state.slash_navigator.active = True
        self.state.slash_navigator.current_path = str(resolved_target)
        self.state.slash_navigator.entries = entries
        preview = [f"{index}. {name}" for index, name in enumerate(entries[:50], start=1)] or ["(empty)"]
        return MultiBlockResult(
            blocks=[
                StatusResult(level="success", message="Slash Navigator"),
                SectionedListResult(heading=str(resolved_target), items=preview),
                SectionedListResult(
                    heading="Navigator:",
                    items=[
                        "type a number to open an item",
                        "type .. to go to parent",
                        "type . to refresh",
                        "type cancel to exit navigator",
                    ],
                ),
            ]
        )

    def _handle_slash_navigator_input(self, user_input: str) -> tuple[bool, RenderResult | None]:
        navigator = self.state.slash_navigator
        if not navigator.active:
            return False, None
        stripped = user_input.strip()
        lowered = stripped.lower()
        if not stripped:
            return True, None
        if lowered in {"cancel", "esc"}:
            self._close_slash_navigator()
            return True, StatusResult(level="info", message="Slash navigator closed.")
        if stripped == ".":
            return True, self._open_slash_navigator(Path(navigator.current_path or self.working_directory))
        if stripped == "..":
            current = Path(navigator.current_path or self.working_directory).resolve()
            next_target = current.parent
            if self._is_outside_sandbox(next_target):
                next_target = self.sandbox_root
            return True, self._open_slash_navigator(next_target)
        if stripped.isdigit():
            index = int(stripped) - 1
            if index < 0 or index >= len(navigator.entries):
                return True, StatusResult(level="error", message=f"Invalid navigator selection: {stripped}")
            selected = navigator.entries[index]
            target = Path(navigator.current_path or self.working_directory).resolve() / selected.rstrip("/")
            if target.is_dir():
                return True, self._open_slash_navigator(target)
            return True, self._attach_file(target)
        if not stripped.startswith("@") and not stripped.startswith("/"):
            target = self._bounded_path(Path(navigator.current_path or self.working_directory).resolve() / stripped)
            if target.exists():
                if target.is_dir():
                    return True, self._open_slash_navigator(target)
                return True, self._attach_file(target)
        return False, None

    def _close_slash_navigator(self) -> None:
        self.state.slash_navigator.active = False
        self.state.slash_navigator.current_path = None
        self.state.slash_navigator.entries = []

    def _bounded_path(self, candidate: Path) -> Path:
        resolved = candidate.expanduser().resolve()
        if self._is_outside_sandbox(resolved):
            return self.sandbox_root
        return resolved

    def _is_outside_sandbox(self, candidate: Path) -> bool:
        try:
            candidate.relative_to(self.sandbox_root)
            return False
        except ValueError:
            return True

    def _attach_file(self, target: Path) -> RenderResult:
        bounded = self._bounded_path(target)
        if not bounded.exists():
            return StatusResult(level="error", message=f"Path does not exist: {bounded}")
        text_content = bounded.read_text(errors="replace")
        token_count = len(text_content.split())
        block = f"[file:{bounded.name} {token_count}tokens]"
        self.state.record_user_message(block)
        self._close_slash_navigator()
        return MultiBlockResult(
            blocks=[
                StatusResult(level="success", message="File Attached"),
                TextBlockResult(text=f"{block}\n{text_content[:800]}"),
                SectionedListResult(
                    heading="Details:",
                    items=[f"path: {bounded}", f"token_count: {token_count}"],
                ),
            ]
        )
