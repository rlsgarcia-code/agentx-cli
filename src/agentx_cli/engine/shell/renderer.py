from __future__ import annotations

import re

from agentx_cli.engine.runtime.strategy import AgentXPromptProfile
from agentx_cli.engine.shell.results import MultiBlockResult, PageSummaryResult, RenderResult, SectionedListResult, StatusResult, TextBlockResult
from agentx_cli.engine.shell.theme import ACCENT, CODE, ERROR, HEADING, HIGHLIGHT, MUTED, RESET, SUCCESS, WARNING


class TerminalRenderer:
    def startup_lines(self, profile: AgentXPromptProfile) -> list[str]:
        return [
            f"{ACCENT}{self.colorize_inline(profile.title)}{RESET}",
            f"{MUTED}{self.colorize_inline(profile.subtitle)}{RESET}" if profile.subtitle else "",
            f"{MUTED}Tips:{RESET} {self.colorize_inline(profile.tips_line)}" if profile.tips_line else "",
        ]

    def format_output(self, text: RenderResult) -> str:
        if isinstance(text, StatusResult):
            return self._format_status_result(text)
        if isinstance(text, PageSummaryResult):
            return f"{SUCCESS}{text.prefix}:{RESET} {self.colorize_inline(text.title)}\n{self.colorize_inline(text.url)}"
        if isinstance(text, TextBlockResult):
            return self._format_plain_text(text.text)
        if isinstance(text, SectionedListResult):
            lines = [f"{HEADING}{text.heading}{RESET}"]
            for item in text.items:
                normalized_item = item[2:] if item.startswith("- ") else item
                lines.append(f"{MUTED}- {RESET}{self.colorize_inline(normalized_item)}")
            return "\n".join(lines)
        if isinstance(text, MultiBlockResult):
            return "\n".join(
                block for block in [self.format_output(block) for block in text.blocks] if block
            )
        return self._format_plain_text(text)

    def format_info(self, text: str) -> str:
        return self._format_status_result(StatusResult(level="info", message=text))

    def format_error(self, text: str) -> str:
        return self._format_status_result(StatusResult(level="error", message=text))

    def format_warning(self, text: str) -> str:
        return self._format_status_result(StatusResult(level="warning", message=text))

    def _format_status_result(self, result: StatusResult) -> str:
        if result.level == "success":
            return f"{SUCCESS}{self.colorize_inline(result.message)}{RESET}"
        if result.level == "error":
            return f"{ERROR}Error:{RESET} {self.colorize_inline(result.message)}"
        if result.level == "warning":
            return f"{WARNING}Warning:{RESET} {self.colorize_inline(result.message)}"
        return f"{MUTED}{self.colorize_inline(result.message)}{RESET}"

    def _format_plain_text(self, text: str) -> str:
        lines = text.splitlines()
        if not lines:
            return ""

        formatted: list[str] = []
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("Error:"):
                formatted.append(f"{ERROR}Error:{RESET} {self.colorize_inline(stripped[6:].strip())}")
                continue
            if stripped.startswith("Warning:"):
                formatted.append(f"{WARNING}Warning:{RESET} {self.colorize_inline(stripped[8:].strip())}")
                continue
            if stripped in {
                "Interactive elements:",
                "Preview:",
                "Comandos disponíveis",
                "Navegação no browser",
                "Interação com a página",
                "Automação e produtividade",
                "Ajuda e saída",
                "Exemplos rápidos",
            }:
                formatted.append(f"{HEADING}{stripped}{RESET}")
                continue
            if re.match(r"^(Navigated|Search opened|Clicked|Went back):", stripped):
                head, _, rest = stripped.partition(":")
                formatted.append(f"{SUCCESS}{head}:{RESET} {self.colorize_inline(rest.strip())}")
                continue
            if re.match(r"^(Browser opened\.|Recording iniciado\.|Recording finalizado\.)$", stripped):
                formatted.append(f"{SUCCESS}{self.colorize_inline(stripped)}{RESET}")
                continue
            if stripped.startswith("- "):
                formatted.append(f"{MUTED}- {RESET}{self.colorize_inline(stripped[2:])}")
                continue
            formatted.append(self.colorize_inline(line))
        return "\n".join(formatted)

    def colorize_inline(self, text: str) -> str:
        text = re.sub(r"`([^`]+)`", lambda m: f"{CODE}`{m.group(1)}`{RESET}", text)
        text = re.sub(r"(https?://\S+|www\.\S+)", lambda m: f"{HIGHLIGHT}{m.group(1)}{RESET}", text)
        text = re.sub(r"(@[a-zA-Z0-9_-]+(?:\s+[a-zA-Z0-9_./:-]+)?)", lambda m: f"{ACCENT}{m.group(1)}{RESET}", text)
        return text
