from __future__ import annotations

import shlex

from agentx_cli.engine.schemas import ParsedCommand


class CommandParser:
    def parse(self, user_input: str) -> ParsedCommand:
        stripped = user_input.strip()
        if not stripped.startswith("@"):
            raise ValueError("Direct commands must start with `@`.")

        tokens = shlex.split(stripped)
        if not tokens:
            raise ValueError("Empty command.")

        command_token = tokens[0][1:].lower()
        rest = tokens[1:]

        if command_token == "generate":
            return self._parse_generate(stripped, rest)
        if command_token == "help":
            if rest:
                raise ValueError("`@help` does not accept extra arguments.")
            return ParsedCommand(kind="help_command", command="help", raw_input=stripped)
        if command_token == "open":
            return self._parse_open(stripped, rest)
        if command_token == "goto":
            return self._parse_single_arg("goto", "url", stripped, rest)
        if command_token == "search":
            return self._parse_joined_args("search", "query", stripped, rest)
        if command_token == "click":
            return self._parse_joined_args("click", "target", stripped, rest)
        if command_token == "type":
            return self._parse_type(stripped, rest)
        if command_token == "press":
            return self._parse_single_arg("press", "key", stripped, rest)
        if command_token == "scroll":
            return self._parse_scroll(stripped, rest)
        if command_token == "record":
            return self._parse_record(stripped, rest)
        if command_token == "config":
            return self._parse_config(stripped, rest)
        if command_token == "skill":
            return self._parse_skill(stripped, rest)
        if command_token in {"back", "extract", "elements", "url", "title"}:
            if rest:
                raise ValueError(f"`@{command_token}` does not accept extra arguments.")
            return ParsedCommand(kind="browser_command", command=command_token, raw_input=stripped)

        raise ValueError(f"Unknown command: @{command_token}")

    def _parse_generate(self, raw_input: str, args: list[str]) -> ParsedCommand:
        if len(args) != 1 or args[0].lower() != "markdown":
            raise ValueError("Unsupported generate command. Use `@generate markdown`.")
        return ParsedCommand(kind="generate", command="generate_markdown", raw_input=raw_input)

    def _parse_open(self, raw_input: str, args: list[str]) -> ParsedCommand:
        if len(args) != 1 or args[0].lower() != "browser":
            raise ValueError("Use `@open browser`.")
        return ParsedCommand(kind="browser_command", command="open_browser", raw_input=raw_input)

    def _parse_single_arg(
        self,
        command: str,
        field_name: str,
        raw_input: str,
        args: list[str],
    ) -> ParsedCommand:
        if len(args) != 1:
            raise ValueError(f"`@{command}` expects exactly one argument.")
        return ParsedCommand(
            kind="browser_command",
            command=command,
            args={field_name: args[0]},
            raw_input=raw_input,
        )

    def _parse_joined_args(
        self,
        command: str,
        field_name: str,
        raw_input: str,
        args: list[str],
    ) -> ParsedCommand:
        if not args:
            raise ValueError(f"`@{command}` requires arguments.")
        return ParsedCommand(
            kind="browser_command",
            command=command,
            args={field_name: " ".join(args).strip()},
            raw_input=raw_input,
        )

    def _parse_type(self, raw_input: str, args: list[str]) -> ParsedCommand:
        if len(args) < 2:
            raise ValueError("Use `@type <target> <text>`.")
        return ParsedCommand(
            kind="browser_command",
            command="type",
            args={"target": args[0], "text": " ".join(args[1:]).strip()},
            raw_input=raw_input,
        )

    def _parse_scroll(self, raw_input: str, args: list[str]) -> ParsedCommand:
        if not args or len(args) > 2:
            raise ValueError("Use `@scroll <up|down> [amount]`.")

        direction = args[0].lower()
        if direction not in {"up", "down"}:
            raise ValueError("Scroll direction must be `up` or `down`.")

        amount: int | None = None
        if len(args) == 2:
            try:
                amount = int(args[1])
            except ValueError as exc:
                raise ValueError("Scroll amount must be an integer.") from exc

        command_args = {"direction": direction}
        if amount is not None:
            command_args["amount"] = amount

        return ParsedCommand(
            kind="browser_command",
            command="scroll",
            args=command_args,
            raw_input=raw_input,
        )

    def _parse_record(self, raw_input: str, args: list[str]) -> ParsedCommand:
        if len(args) != 1 or args[0].lower() not in {"start", "stop"}:
            raise ValueError("Use `@record start` ou `@record stop`.")
        return ParsedCommand(
            kind="record_command",
            command=f"record_{args[0].lower()}",
            raw_input=raw_input,
        )

    def _parse_config(self, raw_input: str, args: list[str]) -> ParsedCommand:
        if not args:
            raise ValueError("Use `@config show` ou `@config search-engine <engine>`.")
        first = args[0].lower()
        if first == "show":
            if len(args) != 1:
                raise ValueError("Use `@config show`.")
            return ParsedCommand(kind="config_command", command="config_show", raw_input=raw_input)
        if first == "search-engine":
            if len(args) != 2:
                raise ValueError("Use `@config search-engine <www.google.com|google|duckduckgo|brave|bing|yahoo>`.")
            return ParsedCommand(
                kind="config_command",
                command="config_set_search_engine",
                args={"engine": args[1].lower()},
                raw_input=raw_input,
            )
        raise ValueError("Use `@config show` ou `@config search-engine <engine>`.")

    def _parse_skill(self, raw_input: str, args: list[str]) -> ParsedCommand:
        if not args:
            raise ValueError("Use `@skill list`, `@skill run <nome>` ou `@skill delete <nome>`.")

        first = args[0].lower()
        if first == "list":
            if len(args) != 1:
                raise ValueError("Use `@skill list`.")
            return ParsedCommand(kind="skill_command", command="skill_list", raw_input=raw_input)

        if first == "run":
            if len(args) < 2:
                raise ValueError("Use `@skill run <nome>`.")
            return ParsedCommand(
                kind="skill_command",
                command="skill_run",
                args={"name": " ".join(args[1:]).strip()},
                raw_input=raw_input,
            )

        if first == "delete":
            if len(args) < 2:
                raise ValueError("Use `@skill delete <nome>`.")
            return ParsedCommand(
                kind="skill_command",
                command="skill_delete",
                args={"name": " ".join(args[1:]).strip()},
                raw_input=raw_input,
            )

        return ParsedCommand(
            kind="skill_command",
            command="skill_run",
            args={"name": " ".join(args).strip()},
            raw_input=raw_input,
        )
