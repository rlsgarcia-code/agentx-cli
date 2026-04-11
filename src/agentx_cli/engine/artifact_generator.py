from __future__ import annotations

from agentx_cli.engine.schemas import AgentState


class ArtifactGenerator:
    def generate(self, command: str, state: AgentState) -> str:
        normalized = command.strip().lower()
        if normalized != "@generate markdown":
            return "Unsupported generate command. Only `@generate markdown` is available in v1."

        lines: list[str] = ["# Session Report", ""]

        if state.task.current_goal:
            lines.extend(["## Current Goal", state.task.current_goal, ""])

        if state.browser.last_action or state.browser.last_observation:
            lines.extend(["## Last Browser Action"])
            if state.browser.last_action:
                lines.append(f"- Action: `{state.browser.last_action}`")
            observation_message = None
            if state.browser.last_observation:
                observation_message = state.browser.last_observation.get("message")
            if observation_message:
                lines.append(f"- Observation: {observation_message}")
            lines.append("")

        if state.conversation.last_agent_message:
            lines.extend(["## Latest Agent Response", state.conversation.last_agent_message, ""])

        if state.browser.current_title or state.browser.current_url:
            lines.extend(["## Current Page"])
            if state.browser.current_title:
                lines.append(f"- Title: {state.browser.current_title}")
            if state.browser.current_url:
                lines.append(f"- URL: {state.browser.current_url}")
            lines.append("")

        if state.browser.last_page_text:
            excerpt = state.browser.last_page_text[:2000].strip()
            lines.extend(["## Page Excerpt", excerpt or "_No text extracted_", ""])

        if state.browser.last_interactive_elements:
            lines.append("## Interactive Elements")
            for element in state.browser.last_interactive_elements[:15]:
                label = element.text or element.aria_label or element.id
                lines.append(f"- {label} ({element.type})")
            lines.append("")

        if state.conversation.messages:
            lines.append("## Conversation Tail")
            for message in state.conversation.messages[-6:]:
                lines.append(f"- **{message.role}**: {message.content}")
            lines.append("")

        if len(lines) == 2:
            lines.extend(["No session context is available yet.", ""])

        artifact = "\n".join(lines).strip()
        state.generate.last_generated_artifact = artifact
        state.generate.last_generated_format = "markdown"
        return artifact
