from __future__ import annotations

from agentx_cli.engine.runtime.strategy import AgentXPromptProfile


def prompt_markup(profile: AgentXPromptProfile) -> str:
    return f"<prompt>{escape_markup(profile.prompt_name)}</prompt><prompt.chevron> ❯ </prompt.chevron>"


def toolbar_markup(text: str, profile: AgentXPromptProfile) -> str:
    stripped = text.strip()
    if not stripped:
        example = profile.suggestions[0] if profile.suggestions else "@help"
        navigate = profile.suggestions[2] if len(profile.suggestions) > 2 else "@web.goto https://example.com"
        return (
            f"<b>{escape_markup(example)}</b> to start, "
            f"<b>{escape_markup(navigate)}</b> to navigate, "
            "<b>Tab</b> for autocomplete."
        )

    command_key = stripped.split(maxsplit=1)[0].lower()
    tip = profile.tips.get(command_key)
    if tip:
        return f"<b>{escape_markup(command_key)}</b>  {escape_markup(tip)}"

    if command_key.startswith("/"):
        return "Slash paths browse files. Use Tab to navigate completions or Enter to open/attach."

    if not stripped.startswith("@"):
        return "Natural language is allowed. The agent will infer navigation or page interaction."

    return "Use quotes for labels with spaces. Example: @click \"Sign in\""


def style_input_line(line: str) -> list[tuple[str, str]]:
    if not line:
        return []

    fragments: list[tuple[str, str]] = []
    idx = 0
    length = len(line)
    while idx < length:
        char = line[idx]
        if idx == 0 and char == "@":
            end = idx + 1
            while end < length and not line[end].isspace():
                end += 1
            fragments.append(("class:command", line[idx:end]))
            idx = end
            continue
        if char == "/":
            end = idx + 1
            while end < length and not line[end].isspace():
                end += 1
            fragments.append(("class:url", line[idx:end]))
            idx = end
            continue
        if char in {'"', "'"}:
            end = idx + 1
            while end < length and line[end] != char:
                end += 1
            end = min(end + 1, length)
            fragments.append(("class:quoted", line[idx:end]))
            idx = end
            continue
        if line.startswith("http://", idx) or line.startswith("https://", idx) or line.startswith("www.", idx):
            end = idx
            while end < length and not line[end].isspace():
                end += 1
            fragments.append(("class:url", line[idx:end]))
            idx = end
            continue
        if char == "-" and idx + 1 < length and line[idx + 1].isalpha():
            end = idx + 1
            while end < length and not line[end].isspace():
                end += 1
            fragments.append(("class:option", line[idx:end]))
            idx = end
            continue
        fragments.append(("class:plain", char))
        idx += 1
    return fragments


def escape_markup(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
