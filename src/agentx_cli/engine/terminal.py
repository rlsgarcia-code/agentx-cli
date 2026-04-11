from __future__ import annotations

import atexit
from pathlib import Path

from agentx_cli.engine.runtime.strategy import AgentXPromptProfile
from agentx_cli.engine.shell.prompt import prompt_markup, style_input_line, toolbar_markup
from agentx_cli.engine.shell.theme import prompt_toolkit_style

HISTORY_PATH = Path.home() / ".langgraph_web_cli_history"


class TerminalInput:
    def __init__(self, profile: AgentXPromptProfile) -> None:
        self._impl = self._build_impl(profile)

    def prompt(self) -> str:
        return self._impl.prompt()

    @staticmethod
    def _build_impl(profile: AgentXPromptProfile) -> "_PromptImplProtocol":
        try:
            from prompt_toolkit.formatted_text import HTML
            from prompt_toolkit import PromptSession
            from prompt_toolkit.completion import Completer, Completion
            from prompt_toolkit.history import FileHistory
            from prompt_toolkit.patch_stdout import patch_stdout
            from prompt_toolkit.shortcuts import CompleteStyle
            from prompt_toolkit.styles import Style
            from prompt_toolkit.lexers import Lexer
            from prompt_toolkit.document import Document
        except ImportError:
            return _ReadlinePrompt()

        class CommandCompleter(Completer):
            def get_completions(self, document, complete_event):
                text = document.text_before_cursor.lstrip()
                lowered = text.lower()
                for suggestion in profile.suggestions:
                    if suggestion.lower().startswith(lowered):
                        command_key = suggestion.split(maxsplit=1)[0]
                        yield Completion(
                            suggestion,
                            start_position=-len(document.text_before_cursor),
                            display=suggestion,
                            display_meta=profile.tips.get(command_key, profile.tips.get(suggestion, "")),
                        )

        class CommandLexer(Lexer):
            def lex_document(self, document: Document):
                def get_line(lineno: int):
                    line = document.lines[lineno]
                    return style_input_line(line)

                return get_line

        class PromptToolkitPrompt:
            def __init__(self) -> None:
                HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
                self.style = Style.from_dict(prompt_toolkit_style())
                self.session = PromptSession(
                    history=FileHistory(str(HISTORY_PATH)),
                    completer=CommandCompleter(),
                    lexer=CommandLexer(),
                    complete_style=CompleteStyle.COLUMN,
                    reserve_space_for_menu=12,
                    style=self.style,
                )

            def prompt(self) -> str:
                with patch_stdout():
                    return self.session.prompt(
                        HTML(prompt_markup(profile)),
                        in_thread=True,
                        bottom_toolbar=lambda: HTML(toolbar_markup(self.session.default_buffer.text, profile)),
                    ).strip()

        return PromptToolkitPrompt()


class _ReadlinePrompt:
    def __init__(self) -> None:
        self._readline = None
        try:
            import readline
        except ImportError:
            return

        self._readline = readline
        HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
        if HISTORY_PATH.exists():
            try:
                readline.read_history_file(str(HISTORY_PATH))
            except OSError:
                pass

        readline.set_history_length(1000)
        readline.set_completer(self._complete)
        readline.parse_and_bind("tab: complete")
        readline.parse_and_bind("set show-all-if-ambiguous on")
        readline.parse_and_bind("set completion-ignore-case on")
        atexit.register(self._save_history)

    def prompt(self) -> str:
        return input("> ").strip()

    def _complete(self, text: str, state: int) -> str | None:
        buffer = self._readline.get_line_buffer() if self._readline else text
        matches = [item for item in profile.suggestions if item.lower().startswith(buffer.lower())]
        if state < len(matches):
            return matches[state]
        return None

    def _save_history(self) -> None:
        if not self._readline:
            return
        try:
            self._readline.write_history_file(str(HISTORY_PATH))
        except OSError:
            pass


class _PromptImplProtocol:
    def prompt(self) -> str:
        raise NotImplementedError
