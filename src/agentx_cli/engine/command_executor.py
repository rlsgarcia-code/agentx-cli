from __future__ import annotations

from datetime import datetime

from agentx_cli.engine.artifact_generator import ArtifactGenerator
from agentx_cli.engine.browser_tools import BrowserTools
from agentx_cli.engine.procedural_memory import is_generic_click_target, preview_steps
from agentx_cli.engine.search_engines import SUPPORTED_SEARCH_ENGINES, infer_search_url, normalize_search_engine
from agentx_cli.engine.shell.results import MultiBlockResult, PageSummaryResult, RenderResult, SectionedListResult, StatusResult, TextBlockResult
from agentx_cli.engine.schemas import AgentState, ParsedCommand, ProceduralStep, RecordingRawEvent, SkillDefinition
from agentx_cli.engine.skill_store import SkillStore, SkillStoreError


class CommandExecutor:
    COMMAND_TO_TOOL = {
        "open_browser": "open_browser",
        "goto": "goto_url",
        "search": "goto_url",
        "click": "click",
        "type": "type_text",
        "press": "press_key",
        "scroll": "scroll",
        "extract": "extract_page_text",
        "elements": "list_interactive_elements",
        "url": "get_page_metadata",
        "title": "get_page_metadata",
        "back": "go_back",
    }

    def __init__(self, tools: BrowserTools, generator: ArtifactGenerator) -> None:
        self.tools = tools
        self.generator = generator
        self.skill_store = SkillStore()

    def execute(self, command: ParsedCommand, state: AgentState) -> RenderResult:
        if command.kind == "help_command":
            state.task.current_goal = command.raw_input
            state.task.current_step = "help"
            state.task.status = "done"
            return self.help_text()

        if command.kind == "generate":
            artifact = self.generator.generate("@generate markdown", state)
            state.task.current_goal = "generate markdown artifact"
            state.task.current_step = "render markdown snapshot"
            state.task.status = "done"
            return artifact

        if command.kind == "record_command":
            return self._execute_record_command(command, state)

        if command.kind == "config_command":
            return self._execute_config_command(command, state)

        if command.kind == "skill_command":
            return self._execute_skill_command(command, state)

        return self._execute_browser_command(command, state)

    def save_pending_skill(self, state: AgentState, name: str) -> RenderResult:
        if not state.recording.recording_normalized_steps:
            raise SkillStoreError("Nenhum procedimento gravado disponível para salvar.")

        normalized_name = name.strip()
        if not normalized_name:
            raise SkillStoreError("Nome de skill inválido.")

        skill = SkillDefinition(
            name=normalized_name,
            description="Fluxo gravado no navegador",
            steps=state.recording.recording_normalized_steps,
            created_at=datetime.now(),
        )
        self.skill_store.save(skill)
        state.recording.last_saved_skill = skill.name
        self.clear_pending_recording(state)
        return StatusResult(level="success", message=f"Skill `{skill.name}` salva com {len(skill.steps)} passo(s).")

    def clear_pending_recording(self, state: AgentState) -> None:
        state.recording.session_mode = "idle"
        state.recording.recording_active = False
        state.recording.recording_started_at = None
        state.recording.recording_raw_events = []
        state.recording.recording_normalized_steps = []
        state.recording.pending_recording_preview = []
        state.recording.pending_skill_save_confirmation = False
        state.recording.pending_skill_name = None

    def _execute_record_command(self, command: ParsedCommand, state: AgentState) -> RenderResult:
        if command.command == "record_start":
            self.tools.adapter.start_recording()
            state.recording.session_mode = "recording"
            state.recording.recording_active = True
            state.recording.recording_started_at = datetime.now()
            state.recording.recording_raw_events = []
            state.recording.recording_normalized_steps = []
            state.recording.pending_recording_preview = []
            state.recording.pending_skill_save_confirmation = False
            state.recording.pending_skill_name = None
            state.task.current_goal = command.raw_input
            state.task.current_step = "record_start"
            state.task.status = "done"
            return StatusResult(
                level="success",
                message="Recording iniciado. Interaja com o navegador normalmente. Use @record stop para encerrar.",
            )

        result = self.tools.adapter.stop_recording()
        raw_events = [RecordingRawEvent.model_validate(item) for item in result.get("raw_events", [])]
        normalized_steps = [ProceduralStep.model_validate(item) for item in result.get("normalized_steps", [])]
        preview_lines = preview_steps(normalized_steps)

        state.recording.session_mode = "post_record_review"
        state.recording.recording_active = False
        state.recording.recording_started_at = None
        state.recording.recording_raw_events = raw_events
        state.recording.recording_normalized_steps = normalized_steps
        state.recording.pending_recording_preview = preview_lines
        state.recording.pending_skill_save_confirmation = True
        state.recording.pending_skill_name = None
        state.task.current_goal = command.raw_input
        state.task.current_step = "record_stop"
        state.task.status = "done"

        blocks: list[RenderResult] = [
            StatusResult(level="success", message="Recording finalizado."),
            TextBlockResult(text=f"Passos capturados: {len(normalized_steps)}"),
        ]
        if preview_lines:
            blocks.append(SectionedListResult(heading="Preview:", items=preview_lines))
        else:
            blocks.append(TextBlockResult(text="Nenhum passo útil e reproduzível foi capturado."))
        blocks.append(StatusResult(level="info", message="Deseja adicionar esse procedimento como uma nova skill? [y/N]"))
        return MultiBlockResult(blocks=blocks)

    def _execute_skill_command(self, command: ParsedCommand, state: AgentState) -> RenderResult:
        if command.command == "skill_list":
            skills = self.skill_store.list_skill_names()
            if not skills:
                return TextBlockResult(text="Nenhuma skill salva.")
            return SectionedListResult(heading="Skills salvas:", items=skills)

        if command.command == "skill_delete":
            name = str(command.args.get("name") or "").strip()
            self.skill_store.delete(name)
            if state.recording.last_saved_skill == name:
                state.recording.last_saved_skill = None
            return StatusResult(level="success", message=f"Skill `{name}` removida.")

        if command.command == "skill_run":
            skill = self.skill_store.load(str(command.args.get("name") or "").strip())
            return self._run_skill(skill, state)

        raise SkillStoreError(f"Unsupported skill command: {command.command}")

    def _execute_browser_command(self, command: ParsedCommand, state: AgentState) -> RenderResult:
        tool_name = self.COMMAND_TO_TOOL[command.command]
        tool_args = command.args
        if command.command == "search":
            query = str(command.args.get("query") or "").strip()
            tool_args = {
                "url": infer_search_url(
                    query,
                    current_url=state.browser.current_url,
                    default_engine=state.settings.default_search_engine,
                )
            }
        result = self.tools.execute(tool_name, **tool_args)
        state.task.current_goal = command.raw_input
        state.task.current_step = tool_name
        state.apply_tool_result(tool_name, result)

        if result.get("success"):
            state.task.status = "done"
        return self._format_result(command.command, result)

    def _run_skill(self, skill: SkillDefinition, state: AgentState) -> RenderResult:
        blocks: list[RenderResult] = [
            StatusResult(level="info", message=f"Executando skill `{skill.name}` com {len(skill.steps)} passo(s).")
        ]

        for index, step in enumerate(skill.steps, start=1):
            if self._should_skip_skill_step(step):
                blocks.append(TextBlockResult(text=f"[{index}/{len(skill.steps)}] passo ignorado: {preview_steps([step], limit=1)[0]}"))
                continue
            command = self._step_to_command(step, skill.name)
            output = self._execute_browser_command(command, state)
            blocks.append(TextBlockResult(text=f"[{index}/{len(skill.steps)}] {preview_steps([step], limit=1)[0]}"))
            blocks.append(output)
            if state.task.status == "failed":
                blocks.append(StatusResult(level="warning", message=f"Skill `{skill.name}` interrompida no passo {index}."))
                return MultiBlockResult(blocks=blocks)

        state.task.current_goal = f"@skill {skill.name}"
        state.task.current_step = "skill_run"
        state.task.status = "done"
        return MultiBlockResult(blocks=blocks)

    def _execute_config_command(self, command: ParsedCommand, state: AgentState) -> RenderResult:
        if command.command == "config_show":
            return TextBlockResult(text=f"default_search_engine = {state.settings.default_search_engine}")

        if command.command == "config_set_search_engine":
            requested_engine = str(command.args.get("engine") or "").strip().lower()
            if requested_engine not in SUPPORTED_SEARCH_ENGINES:
                raise SkillStoreError("Search engine inválido. Use www.google.com, google, duckduckgo, brave, bing ou yahoo.")
            engine = normalize_search_engine(requested_engine)
            state.settings.default_search_engine = engine
            state.task.current_goal = command.raw_input
            state.task.current_step = "config_set_search_engine"
            state.task.status = "done"
            return StatusResult(level="success", message=f"Default search engine definido para `{engine}`.")

        raise SkillStoreError(f"Unsupported config command: {command.command}")

    @staticmethod
    def _should_skip_skill_step(step: ProceduralStep) -> bool:
        if step.action == "click":
            return is_generic_click_target(str(step.args.get("target") or ""))
        return False

    def _step_to_command(self, step: ProceduralStep, skill_name: str) -> ParsedCommand:
        action_to_command = {
            "goto_url": "goto",
            "click": "click",
            "type_text": "type",
            "press_key": "press",
            "scroll": "scroll",
        }
        command_name = action_to_command.get(step.action)
        if not command_name:
            raise SkillStoreError(f"Skill `{skill_name}` contém passo não suportado: `{step.action}`.")
        return ParsedCommand(
            kind="browser_command",
            command=command_name,
            args=step.args,
            raw_input=f"@skill {skill_name} -> {step.action}",
        )

    def _format_result(self, command_name: str, result: dict[str, object]) -> RenderResult:
        if not result.get("success"):
            return StatusResult(level="error", message=str(result.get("message", "Command failed.")))

        if command_name == "open_browser":
            return StatusResult(level="success", message="Browser opened.")
        if command_name == "goto":
            return self._page_summary(result, prefix="Navigated")
        if command_name == "search":
            return self._page_summary(result, prefix="Search opened")
        if command_name == "click":
            return self._page_summary(result, prefix=f"Clicked `{result.get('target', '')}`")
        if command_name == "type":
            return TextBlockResult(text=f"Typed into `{result.get('target', '')}`: {result.get('typed_text', '')}")
        if command_name == "press":
            return TextBlockResult(text=f"Pressed `{result.get('key', '')}`.")
        if command_name == "scroll":
            return TextBlockResult(text=f"Scrolled {result.get('direction', '')} by {result.get('amount', '')}.")
        if command_name == "back":
            return self._page_summary(result, prefix="Went back")
        if command_name == "extract":
            text = str(result.get("text", "")).strip()
            excerpt = text[:1200].strip()
            if len(text) > 1200:
                excerpt += "\n\n[truncated]"
            return TextBlockResult(text=excerpt or "No page text was extracted.")
        if command_name == "elements":
            elements = result.get("elements") or []
            if not elements:
                return TextBlockResult(text="No interactive elements found.")
            lines: list[str] = []
            for element in elements[:20]:
                label = element.get("text") or element.get("aria_label") or element.get("id")
                role = element.get("role") or element.get("type")
                lines.append(f"- {label} [{role}]")
            return SectionedListResult(heading="Interactive elements:", items=lines)
        if command_name == "url":
            return TextBlockResult(text=str(result.get("url") or "No URL available."))
        if command_name == "title":
            return TextBlockResult(text=str(result.get("title") or "No title available."))

        return TextBlockResult(text=str(result.get("message") or "Command executed."))

    @staticmethod
    def _page_summary(result: dict[str, object], prefix: str) -> PageSummaryResult:
        title = result.get("title") or "(no title)"
        url = result.get("url") or "(no url)"
        return PageSummaryResult(prefix=prefix, title=str(title), url=str(url))

    @staticmethod
    def help_text() -> RenderResult:
        sections = [
            "Comandos disponíveis",
            "",
            "Navegação no browser",
            "- @web.open browser: abre o navegador",
            "- @web.goto <url>: vai direto para uma URL",
            "- @web.search <termos>: abre a busca no mecanismo atual ou no Google",
            "- @config show: mostra as configurações atuais da sessão",
            "- @config search-engine <engine>: define o search engine default da sessão",
            "- @web.back: volta para a página anterior",
            "- @web.url: mostra a URL atual",
            "- @web.title: mostra o título da página atual",
            "",
            "Interação com a página",
            "- @web.click <alvo>: clica em um botão, link ou elemento",
            '- @web.type <alvo> <texto>: digita em um campo. Use aspas se houver espaços',
            "- @web.press <tecla>: envia uma tecla, como Enter ou Tab",
            "- @web.scroll <up|down> [amount]: rola a página",
            "- @web.elements: lista elementos interativos detectados",
            "- @web.extract: extrai o texto principal da página",
            "",
            "Automação e produtividade",
            "- @focus <namespace[,namespace]>: trava namespaces para comandos implícitos",
            "- @focus clear: limpa o foco atual",
            "- @mode <web|local|research|image>: aplica um preset de foco",
            "- @generate markdown: gera um resumo em markdown da sessão",
            "- @record start: começa a gravar um fluxo no navegador",
            "- @record stop: encerra a gravação atual",
            "- @skill list: lista skills salvas",
            "- @skill run <nome>: executa uma skill salva",
            "- @skill delete <nome>: remove uma skill",
            "",
            "Ajuda e saída",
            "- @help: mostra esta lista de comandos",
            "- exit ou quit: encerra o CLI",
            "",
            "Aliases legados removidos",
            "- @goto <url> -> use @web.goto <url>",
            "- @search <termos> -> use @web.search <termos>",
            "- @click <alvo> -> use @web.click <alvo>",
            "- @type <alvo> <texto> -> use @web.type <alvo> <texto>",
            "- @press <tecla> -> use @web.press <tecla>",
            "- @scroll <up|down> [amount] -> use @web.scroll <up|down> [amount]",
            "- @back -> use @web.back",
            "- @elements -> use @web.elements",
            "- @extract -> use @web.extract",
            "- @url -> use @web.url",
            "- @title -> use @web.title",
            "",
            "Exemplos rápidos",
            "- @web.goto https://example.com",
            "- @focus web",
            '- goto https://example.com',
            '- click "Sign in"',
        ]
        return TextBlockResult(text="\n".join(sections))
