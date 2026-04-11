from __future__ import annotations

import re
import shlex
from pathlib import Path
from typing import Any, Callable

from agentx_cli.config import load_config, set_plugin_activation
from agentx_cli.engine.browser.adapter import BrowserAdapter
from agentx_cli.engine.artifact_generator import ArtifactGenerator
from agentx_cli.engine.browser_tools import BrowserTools
from agentx_cli.engine.command_executor import CommandExecutor
from agentx_cli.engine.command_parser import CommandParser
from agentx_cli.engine.runtime.strategy import AgentXPromptProfile
from agentx_cli.engine.shell.results import MultiBlockResult, RenderResult, SectionedListResult, StatusResult, TextBlockResult
from agentx_cli.engine.schemas import AgentState, ParsedCommand
from agentx_plugin_sdk.loader import LoadedPlugin, PluginLoader, PluginRegistry
from agentx_plugin_sdk.models import PluginExecutionRequest, PluginRenderResult

AGENTX_BROWSER_PROMPT_PROFILE = AgentXPromptProfile(
    suggestions=[
        "@help",
        "@open browser",
        "@goto https://example.com",
        "@search langgraph docs",
        "@config show",
        "@config search-engine duckduckgo",
        '@click "Sign in"',
        '@type "Search docs" "langgraph state"',
        "@press Enter",
        "@scroll down",
        "@scroll up",
        "@back",
        "@extract",
        "@elements",
        "@url",
        "@title",
        "@generate markdown",
        "@record start",
        "@record stop",
        "@skill list",
        "@skill run ",
        "@skill delete ",
        "exit",
        "quit",
    ],
    tips={
        "@open": "Open a visible browser session.",
        "@goto": "Navigate directly to a URL like https://example.com.",
        "@search": "Open results in the current search engine, or the configured default engine.",
        "@config": "Show or update session settings such as the default search engine.",
        "@click": "Click a visible button, link, or labeled target.",
        "@type": "Type into a field. Quotes help when labels contain spaces.",
        "@press": "Send a key like Enter, Tab, or Escape.",
        "@scroll": "Scroll the current page up or down.",
        "@extract": "Extract readable text from the current page.",
        "@elements": "List interactive elements when clicking is ambiguous.",
        "@url": "Show the current page URL.",
        "@title": "Show the current page title.",
        "@record": "Start or stop recording a browser workflow.",
        "@skill": "Run, list, or delete saved browser skills.",
        "@generate": "Generate a markdown summary artifact.",
        "@help": "Show the command reference.",
        "exit": "Quit the CLI.",
        "quit": "Quit the CLI.",
    },
    prompt_name="agentx-browser",
    title="AgentX Browser CLI",
    subtitle="Type natural language or a browser command like @open browser, @goto https://example.com, @help, or exit.",
    tips_line="use setas for history, Tab for autocomplete.",
)


class AgentXBrowserStrategy:
    def __init__(
        self,
        browser: BrowserAdapter,
        plugin_registry: PluginRegistry | None = None,
        project_root: Path | None = None,
        config_path: Path | None = None,
    ) -> None:
        self.browser = browser
        self.tools = BrowserTools(browser)
        self.generator = ArtifactGenerator()
        self.parser = CommandParser()
        self.executor = CommandExecutor(tools=self.tools, generator=self.generator)
        self._agent: Any | None = None
        self._prompt_profile = AGENTX_BROWSER_PROMPT_PROFILE
        self.plugin_registry = plugin_registry or PluginRegistry()
        self.project_root = project_root or Path(__file__).resolve().parents[4]
        self.config_path = config_path or (self.project_root / "agentx_cli.toml")

    @property
    def prompt_profile(self) -> AgentXPromptProfile:
        return self._prompt_profile

    def start_session(self, emit_info: Callable[[str], None]) -> None:
        self.browser.set_recording_event_callback(emit_info)
        self._refresh_skill_suggestions()

    def stop_session(self) -> None:
        self.browser.close()

    def handle_session_input(self, text: str, state: AgentState) -> tuple[bool, RenderResult | None]:
        lowered = text.strip().lower()

        if state.recording.pending_skill_name == "__awaiting_name__":
            message = self.executor.save_pending_skill(state=state, name=text.strip())
            self._refresh_skill_suggestions()
            return True, message

        if state.recording.pending_skill_save_confirmation:
            if lowered in {"y", "yes", "s", "sim"}:
                state.recording.pending_skill_name = "__awaiting_name__"
                state.recording.pending_skill_save_confirmation = False
                return True, "Informe o nome da nova skill:"
            if lowered in {"", "n", "no", "nao", "não"}:
                self.executor.clear_pending_recording(state)
                return True, "Gravação descartada."
            return True, "Responda com `y` para salvar a skill ou `n` para descartar."

        if state.recording.session_mode == "recording":
            try:
                recording_command = self.parse_command(text) if text.startswith("@") else None
            except ValueError:
                recording_command = None
            if recording_command is None or recording_command.command != "record_stop":
                return True, "Recording ativo. Interaja com o navegador normalmente e use `@record stop` para encerrar."

        return False, None

    def parse_command(self, text: str) -> ParsedCommand:
        try:
            return self.parser.parse(text)
        except ValueError:
            plugin_command = self._parse_plugin_command(text)
            if plugin_command is not None:
                return plugin_command
            raise

    def handle_path_input(self, text: str, state: AgentState, runtime: object) -> RenderResult | None:
        target = self._resolve_command_path(text, runtime)
        if not target.exists():
            return StatusResult(level="error", message=f"Path does not exist: {target}")
        if target.is_dir():
            setattr(runtime, "working_directory", target)
            entries = sorted(child.name + ("/" if child.is_dir() else "") for child in target.iterdir())
            preview = entries[:50] or ["(empty)"]
            return MultiBlockResult(
                blocks=[
                    StatusResult(level="success", message="Directory Listing"),
                    SectionedListResult(heading=str(target), items=preview),
                ]
            )

        block, preview, token_count = self._build_file_block(target)
        state.record_user_message(block)
        return MultiBlockResult(
            blocks=[
                StatusResult(level="success", message="File Attached"),
                TextBlockResult(text=f"{block}\n{preview}"),
                SectionedListResult(
                    heading="Details:",
                    items=[f"path: {target}", f"token_count: {token_count}"],
                ),
            ]
        )

    def execute_command(self, command: ParsedCommand, state: AgentState) -> RenderResult:
        if command.kind == "plugin_manager_command":
            return self._execute_plugin_manager_command(command)
        if command.kind == "plugin_command":
            return self._execute_plugin_command(command)
        result = self.executor.execute(command=command, state=state)
        if command.kind == "skill_command":
            self._refresh_skill_suggestions()
        return result

    def run_natural_language(self, text: str, state: AgentState) -> tuple[RenderResult, AgentState]:
        expanded = self._expand_message_paths(text, self._runtime_working_directory())
        plugin_result = self._handle_plugin_natural_language(text)
        if plugin_result is not None:
            state.record_user_message(expanded)
            state.record_agent_message(self._plugin_result_preview(plugin_result))
            state.final_response = self._plugin_result_preview(plugin_result)
            state.task.status = "done"
            return self._render_plugin_result(plugin_result), state
        return self._get_agent().run_turn(user_input=expanded, state=state)

    def help_text(self) -> RenderResult:
        base_help = self.executor.help_text()
        plugin_help = [section for plugin in self.plugin_registry.active_plugins for section in self._plugin_help_sections(plugin)]
        if not plugin_help:
            return base_help
        return MultiBlockResult(
            blocks=[
                base_help,
                SectionedListResult(
                    heading="Plugin manager:",
                    items=[
                        "@plugins list",
                        "@plugins enable diffusion",
                        "@plugins disable core_shell",
                    ],
                ),
                SectionedListResult(heading="Plugin commands:", items=plugin_help),
            ]
        )

    def _refresh_skill_suggestions(self) -> None:
        skill_names = [name for name in self.executor.skill_store.list_skill_names() if not name.endswith(" [corrompida]")]
        static_suggestions = [
            "@help",
            "@open browser",
            "@goto https://example.com",
            "@search langgraph docs",
            "@config show",
            "@config search-engine duckduckgo",
            '@click "Sign in"',
            '@type "Search docs" "langgraph state"',
            "@press Enter",
            "@scroll down",
            "@scroll up",
            "@back",
            "@extract",
            "@elements",
            "@url",
            "@title",
            "@generate markdown",
            "@record start",
            "@record stop",
            "@skill list",
            "@skill run ",
            "@skill delete ",
            "@plugins list",
            "@plugins enable diffusion",
            "@plugins disable core_shell",
            "exit",
            "quit",
        ]
        plugin_suggestions = [
            suggestion
            for plugin in self.plugin_registry.active_plugins
            for suggestion in self._plugin_suggestions(plugin)
        ]
        dynamic_suggestions: list[str] = []
        for name in skill_names:
            dynamic_suggestions.append(f"@skill run {name}")
            dynamic_suggestions.append(f"@skill delete {name}")
        self._prompt_profile.suggestions[:] = static_suggestions + plugin_suggestions + dynamic_suggestions

    def _parse_plugin_command(self, text: str) -> ParsedCommand | None:
        stripped = text.strip()
        if not stripped.startswith("@"):
            return None
        tokens = shlex.split(stripped)
        if not tokens:
            return None
        plugin_id = tokens[0][1:].lower()
        if plugin_id == "plugins":
            return ParsedCommand(
                kind="plugin_manager_command",
                command="plugin_manager",
                args={"argv": tokens[1:]},
                raw_input=stripped,
            )
        plugin = self._active_plugin(plugin_id)
        if plugin is None:
            return None
        return ParsedCommand(
            kind="plugin_command",
            command="plugin_dispatch",
            args={"plugin_id": plugin_id, "argv": tokens[1:]},
            raw_input=stripped,
        )

    def _execute_plugin_command(self, command: ParsedCommand) -> RenderResult:
        plugin_id = str(command.args.get("plugin_id") or "").strip()
        plugin = self._active_plugin(plugin_id)
        if plugin is None:
            return StatusResult(level="error", message=f"No active plugin named `{plugin_id}`.")
        request = PluginExecutionRequest(
            raw_input=command.raw_input,
            command_name=f"@{plugin_id}",
            args=list(command.args.get("argv") or []),
        )
        execute = getattr(plugin.instance, "execute_command", None)
        if not callable(execute):
            return StatusResult(level="error", message=f"Plugin `{plugin_id}` does not implement execute_command().")
        result = execute(request, runtime=getattr(self, "_session_runtime", None))
        return self._render_plugin_result(result)

    def _execute_plugin_manager_command(self, command: ParsedCommand) -> RenderResult:
        argv = [str(item).strip() for item in list(command.args.get("argv") or []) if str(item).strip()]
        if not argv or argv[0] == "list":
            return self._list_plugins()

        action = argv[0].lower()
        if action not in {"enable", "disable"}:
            return StatusResult(level="error", message="Use `@plugins list`, `@plugins enable <id>`, or `@plugins disable <id>`.")
        if len(argv) < 2:
            return StatusResult(level="error", message=f"Plugin id required for `@plugins {action}`.")

        plugin_id = argv[1].lower()
        known_plugins = {plugin.manifest.id for plugin in self.plugin_registry.discovered_plugins}
        if plugin_id not in known_plugins:
            return StatusResult(level="error", message=f"Unknown plugin `{plugin_id}`.")

        set_plugin_activation(self.config_path, plugin_id, enabled=(action == "enable"))
        self._reload_plugins()
        state_word = "enabled" if action == "enable" else "disabled"
        return StatusResult(level="success", message=f"Plugin `{plugin_id}` {state_word}.")

    def _list_plugins(self) -> RenderResult:
        config = load_config(project_root=self.project_root, config_path=self.config_path)
        active_ids = {plugin.manifest.id for plugin in self.plugin_registry.active_plugins}
        disabled_ids = set(config.disabled_plugins)
        items: list[str] = []
        for plugin in self.plugin_registry.discovered_plugins:
            plugin_id = plugin.manifest.id
            status = "active" if plugin_id in active_ids else "inactive"
            if plugin_id in disabled_ids:
                status = "disabled"
            elif plugin.manifest.enabled_by_default and plugin_id not in active_ids:
                status = "available (default-off via config)"
            elif plugin_id not in active_ids:
                status = "available"
            mode = "default-on" if plugin.manifest.enabled_by_default else "opt-in"
            description = plugin.manifest.description or plugin.manifest.name
            items.append(f"{plugin_id}: {status}, {mode} - {description}")

        return MultiBlockResult(
            blocks=[
                StatusResult(level="info", message="Plugins"),
                SectionedListResult(heading="Installed:", items=items or ["(none)"]),
            ]
        )

    def _reload_plugins(self) -> None:
        config = load_config(project_root=self.project_root, config_path=self.config_path)
        loader = PluginLoader(plugin_root=config.plugin_root)
        self.plugin_registry = loader.load(
            enabled_plugin_ids=config.enabled_plugins,
            plugin_configs=config.plugin_configs,
            disabled_plugin_ids=config.disabled_plugins,
        )
        self._refresh_skill_suggestions()

    def _handle_plugin_natural_language(self, text: str) -> PluginRenderResult | None:
        for plugin in self.plugin_registry.active_plugins:
            handler = getattr(plugin.instance, "handle_natural_language", None)
            if not callable(handler):
                continue
            result = handler(text, getattr(self, "_session_runtime", self))
            if result is not None:
                return result
        return None

    def _active_plugin(self, plugin_id: str) -> LoadedPlugin | None:
        for plugin in self.plugin_registry.active_plugins:
            if plugin.manifest.id == plugin_id:
                return plugin
        return None

    def _plugin_suggestions(self, plugin: LoadedPlugin) -> list[str]:
        getter = getattr(plugin.instance, "prompt_suggestions", None)
        if not callable(getter):
            return []
        return list(getter())

    def _plugin_help_sections(self, plugin: LoadedPlugin) -> list[str]:
        getter = getattr(plugin.instance, "help_sections", None)
        if not callable(getter):
            return []
        return list(getter())

    def _render_plugin_result(self, result: PluginRenderResult) -> RenderResult:
        level_map = {
            "ok": "success",
            "attached": "success",
            "recorded": "info",
            "degraded": "warning",
            "error": "error",
        }
        level = level_map.get(result.status, "info")
        blocks: list[RenderResult] = [StatusResult(level=level, message=result.title)]
        if result.body:
            blocks.append(TextBlockResult(text=result.body))
        if result.data:
            items = [f"{key}: {value}" for key, value in result.data.items()]
            blocks.append(SectionedListResult(heading="Details:", items=items))
        if len(blocks) == 1:
            return blocks[0]
        return MultiBlockResult(blocks=blocks)

    @staticmethod
    def _plugin_result_preview(result: PluginRenderResult) -> str:
        if result.body:
            return result.body
        return result.title

    def _runtime_working_directory(self) -> Path:
        runtime = getattr(self, "_session_runtime", None)
        if runtime is None:
            return Path.cwd()
        return Path(getattr(runtime, "working_directory", Path.cwd())).resolve()

    def _resolve_command_path(self, raw: str, runtime: object) -> Path:
        cwd = Path(getattr(runtime, "working_directory", Path.cwd())).resolve()
        if raw == "/":
            return cwd
        return self._resolve_reference_path(raw, cwd)

    def _resolve_reference_path(self, token: str, cwd: Path) -> Path:
        if not token:
            return cwd
        if token.startswith("/"):
            absolute_candidate = Path(token).expanduser()
            if absolute_candidate.exists():
                return absolute_candidate.resolve()
            relative_candidate = (cwd / token[1:]).expanduser()
            return relative_candidate.resolve()
        raw = Path(token).expanduser()
        if raw.is_absolute():
            return raw.resolve()
        return (cwd / raw).resolve()

    def _build_file_block(self, target: Path) -> tuple[str, str, int]:
        text = target.read_text(errors="replace")
        token_count = len(text.split())
        block = f"[file:{target.name} {token_count}tokens]"
        preview = text[:800]
        return block, preview, token_count

    def _expand_message_paths(self, raw: str, cwd: Path) -> str:
        parts = re.findall(r"\s+|\S+", raw)
        expanded_parts: list[str] = []
        for part in parts:
            if part.isspace():
                expanded_parts.append(part)
                continue
            expanded_parts.append(self._expand_message_token(part, cwd))
        return "".join(expanded_parts)

    def _expand_message_token(self, token: str, cwd: Path) -> str:
        path_token, suffix = self._split_token_suffix(token)
        if not self._looks_like_path_reference(path_token):
            return token
        try:
            target = self._resolve_reference_path(path_token, cwd)
        except OSError:
            return token
        if not target.exists() or not target.is_file():
            return token
        block, _preview, _token_count = self._build_file_block(target)
        return f"{block}{suffix}"

    @staticmethod
    def _split_token_suffix(token: str) -> tuple[str, str]:
        suffix_chars = ".,;:!?)]}"
        core = token
        suffix = ""
        while core and core[-1] in suffix_chars:
            suffix = core[-1] + suffix
            core = core[:-1]
        return core, suffix

    @staticmethod
    def _looks_like_path_reference(token: str) -> bool:
        return token.startswith(("/", "./", "../", "~/"))

    def _get_agent(self):
        if self._agent is None:
            from agentx_cli.engine.agent_graph import AgentXLangGraphAgent

            self._agent = AgentXLangGraphAgent(browser=self.browser)
        return self._agent
