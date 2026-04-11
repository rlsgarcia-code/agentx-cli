from __future__ import annotations

from pathlib import Path

from agentx_cli.engine.runtime.strategy import AgentXCliStrategy
from agentx_cli.engine.schemas import AgentState
from agentx_cli.engine.shell.results import RenderResult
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
    ) -> None:
        self.strategy = strategy
        self.terminal = terminal
        self.renderer = renderer
        self.state = initial_state or AgentState()
        self.working_directory = (working_directory or Path.cwd()).resolve()
        setattr(self.strategy, "_session_runtime", self)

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

                if user_input.startswith("/"):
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
