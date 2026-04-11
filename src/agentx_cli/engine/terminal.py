from __future__ import annotations

import atexit
from pathlib import Path
from typing import Callable

from agentx_cli.engine.runtime.strategy import AgentXPromptProfile
from agentx_cli.engine.shell.prompt import prompt_markup, style_input_line, toolbar_markup
from agentx_cli.engine.shell.theme import prompt_toolkit_style

HISTORY_PATH = Path.home() / ".langgraph_web_cli_history"


class TerminalInput:
    def __init__(self, profile: AgentXPromptProfile) -> None:
        self._working_directory_provider: Callable[[], Path] = Path.cwd
        self._sandbox_root_provider: Callable[[], Path] = Path.cwd
        self._impl = self._build_impl(
            profile,
            lambda: self._working_directory_provider(),
            lambda: self._sandbox_root_provider(),
        )

    def prompt(self) -> str:
        return self._impl.prompt()

    def set_working_directory_provider(self, provider: Callable[[], Path]) -> None:
        self._working_directory_provider = provider

    def set_sandbox_root_provider(self, provider: Callable[[], Path]) -> None:
        self._sandbox_root_provider = provider

    @staticmethod
    def _build_impl(
        profile: AgentXPromptProfile,
        working_directory_provider: Callable[[], Path],
        sandbox_root_provider: Callable[[], Path],
    ) -> "_PromptImplProtocol":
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
                text = document.text_before_cursor
                slash_candidate = _slash_completion_context(
                    text,
                    working_directory_provider(),
                    sandbox_root_provider(),
                )
                if slash_candidate is not None:
                    start_position, suggestions = slash_candidate
                    for suggestion, metadata in suggestions:
                        yield Completion(
                            suggestion,
                            start_position=start_position,
                            display=suggestion,
                            display_meta=metadata,
                        )
                    return

                text = text.lstrip()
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
        slash_candidate = _slash_completion_context(buffer, Path.cwd(), Path.cwd())
        if slash_candidate is not None:
            _start_position, suggestions = slash_candidate
            matches = [item for item, _meta in suggestions]
            if state < len(matches):
                return matches[state]
            return None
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


def _slash_completion_context(text_before_cursor: str, cwd: Path, sandbox_root: Path) -> tuple[int, list[tuple[str, str]]] | None:
    token_start = _slash_token_start(text_before_cursor)
    if token_start is None:
        return None
    token = text_before_cursor[token_start:]
    suggestions = _slash_suggestions(token, cwd, sandbox_root)
    if not suggestions:
        return None
    return -len(token), suggestions


def _slash_token_start(text_before_cursor: str) -> int | None:
    if not text_before_cursor:
        return None
    last_space = max(text_before_cursor.rfind(" "), text_before_cursor.rfind("\t"), text_before_cursor.rfind("\n"))
    token = text_before_cursor[last_space + 1 :]
    if token.startswith("/"):
        return last_space + 1
    return None


def _slash_suggestions(token: str, cwd: Path, sandbox_root: Path) -> list[tuple[str, str]]:
    base_dir, partial, prefix = _resolve_completion_directory(token, cwd, sandbox_root)
    if not base_dir.exists() or not base_dir.is_dir():
        return []
    suggestions: list[tuple[str, str]] = []
    for child in sorted(base_dir.iterdir(), key=lambda item: (not item.is_dir(), item.name.lower())):
        name = child.name + ("/" if child.is_dir() else "")
        if partial and not name.lower().startswith(partial.lower()):
            continue
        suggestions.append((prefix + name, "dir" if child.is_dir() else "file"))
    return suggestions


def _resolve_completion_directory(token: str, cwd: Path, sandbox_root: Path) -> tuple[Path, str, str]:
    if token == "/":
        return sandbox_root.resolve(), "", "/"

    raw = token[1:] if token.startswith("/") else token
    if "/" in raw:
        parent_part, partial = raw.rsplit("/", 1)
        base_dir = _bounded_completion_path(sandbox_root / parent_part, sandbox_root) if token.startswith("/") else _bounded_completion_path(cwd / parent_part, sandbox_root)
        prefix = "/" + parent_part.strip("/") + "/"
        return base_dir, partial, prefix

    if token.startswith("/"):
        return sandbox_root.resolve(), raw, "/"
    return cwd.resolve(), raw, "/"


def _bounded_completion_path(candidate: Path, sandbox_root: Path) -> Path:
    resolved = candidate.expanduser().resolve()
    try:
        resolved.relative_to(sandbox_root.resolve())
        return resolved
    except ValueError:
        return sandbox_root.resolve()
