from __future__ import annotations

import os
import re
from typing import Any

from agentx_cli.engine.browser.adapter import BrowserAdapter
from agentx_cli.engine.browser_tools import BrowserTools
from agentx_cli.engine.prompts import FINAL_RESPONSE_PROMPT, INTENT_PROMPT, SYSTEM_PROMPT
from agentx_cli.engine.search_engines import detect_search_engine, infer_search_url
from agentx_cli.engine.schemas import AgentIntent, AgentState, GraphState


class AgentXLangGraphAgent:
    def __init__(self, browser: BrowserAdapter, max_iterations: int = 4) -> None:
        self.browser = browser
        self.tools = BrowserTools(browser)
        self.max_iterations = max_iterations
        self.model = self._build_model()
        self.graph = self._build_graph() if self.model is not None else None

    def run_turn(self, user_input: str, state: AgentState) -> tuple[str, AgentState]:
        if self.graph is None:
            return self._run_turn_without_model(user_input=user_input, state=state)
        payload = state.to_graph_state()
        payload["incoming_user_message"] = user_input
        result = self.graph.invoke(payload)
        next_state = AgentState.from_graph_state(result)
        response = next_state.final_response or "I could not produce a response."
        next_state.record_agent_message(response)
        next_state.task.status = "done" if next_state.task.error_message is None else next_state.task.status
        next_state.final_response = response
        return response, next_state

    def _build_graph(self):
        from langgraph.graph import END, START, StateGraph

        graph = StateGraph(GraphState)
        graph.add_node("ingest_user_message", self._ingest_user_message)
        graph.add_node("interpret_intent", self._interpret_intent)
        graph.add_node("decide_next_action", self._decide_next_action)
        graph.add_node("execute_tool", self._execute_tool)
        graph.add_node("observe_result", self._observe_result)
        graph.add_node("finalize_response", self._finalize_response)

        graph.add_edge(START, "ingest_user_message")
        graph.add_edge("ingest_user_message", "interpret_intent")
        graph.add_edge("interpret_intent", "decide_next_action")
        graph.add_conditional_edges(
            "decide_next_action",
            self._route_after_decision,
            {
                "execute_tool": "execute_tool",
                "finalize_response": "finalize_response",
            },
        )
        graph.add_edge("execute_tool", "observe_result")
        graph.add_edge("observe_result", "interpret_intent")
        graph.add_edge("finalize_response", END)
        return graph.compile()

    def _run_turn_without_model(self, user_input: str, state: AgentState) -> tuple[str, AgentState]:
        next_state = AgentState.model_validate(state.model_dump(mode="python"))
        next_state.record_user_message(user_input)
        next_state.task.current_goal = user_input
        next_state.task.current_plan = []
        next_state.task.current_step = None
        next_state.task.status = "running"
        next_state.task.error_message = None
        next_state.intent = None
        next_state.pending_tool_name = None
        next_state.pending_tool_args = {}
        next_state.last_tool_result = None
        next_state.final_response = None
        next_state.iteration_count = 0
        next_state.consecutive_failures = 0

        while next_state.iteration_count < self.max_iterations:
            intent = self._fallback_intent(next_state)
            next_state.intent = intent
            next_state.task.current_goal = intent.goal
            next_state.task.current_plan = intent.plan
            next_state.task.current_step = intent.current_step

            if next_state.consecutive_failures >= 2 or intent.action_type in {"answer_only", "finish"}:
                break

            tool_name = intent.tool_name
            tool_args = intent.tool_args
            if intent.needs_browser and not next_state.browser.browser_open and tool_name != "open_browser":
                tool_name = "open_browser"
                tool_args = {}

            if not tool_name:
                break

            result = self.tools.execute(tool_name, **tool_args)
            next_state.last_tool_result = {"tool_name": tool_name, **result}
            next_state.pending_tool_name = None
            next_state.pending_tool_args = {}
            next_state.iteration_count += 1
            next_state.apply_tool_result(tool_name, next_state.last_tool_result)

            if not result.get("success"):
                continue

        response = self._fallback_final_response(next_state)
        next_state.final_response = response
        next_state.record_agent_message(response)
        next_state.task.status = "done" if next_state.task.error_message is None else next_state.task.status
        return response, next_state

    def _ingest_user_message(self, raw_state: dict[str, Any]) -> dict[str, Any]:
        state = AgentState.from_graph_state(raw_state)
        incoming = raw_state.get("incoming_user_message", "").strip()
        state.record_user_message(incoming)
        state.task.current_goal = incoming
        state.task.current_plan = []
        state.task.current_step = None
        state.task.status = "running"
        state.task.error_message = None
        state.intent = None
        state.pending_tool_name = None
        state.pending_tool_args = {}
        state.last_tool_result = None
        state.final_response = None
        state.iteration_count = 0
        state.consecutive_failures = 0
        return state.to_graph_state()

    def _interpret_intent(self, raw_state: dict[str, Any]) -> dict[str, Any]:
        state = AgentState.from_graph_state(raw_state)
        if state.iteration_count >= self.max_iterations:
            state.intent = AgentIntent(
                needs_browser=False,
                action_type="finish",
                goal=state.task.current_goal or "",
                plan=state.task.current_plan,
                current_step="Finalize because the iteration limit was reached.",
                response_strategy="Answer with the best available context and mention the limit.",
            )
            return state.to_graph_state()

        intent = self._plan_with_model(state) or self._fallback_intent(state)
        state.intent = intent
        state.task.current_goal = intent.goal
        state.task.current_plan = intent.plan
        state.task.current_step = intent.current_step
        return state.to_graph_state()

    def _decide_next_action(self, raw_state: dict[str, Any]) -> dict[str, Any]:
        state = AgentState.from_graph_state(raw_state)
        intent = state.intent
        if not intent:
            state.final_response = "I could not determine the next action."
            return state.to_graph_state()

        if state.consecutive_failures >= 2:
            state.final_response = self._fallback_final_response(state)
            return state.to_graph_state()

        if intent.action_type in {"answer_only", "finish"}:
            return state.to_graph_state()

        tool_name = intent.tool_name
        tool_args = intent.tool_args
        if intent.needs_browser and not state.browser.browser_open and tool_name != "open_browser":
            tool_name = "open_browser"
            tool_args = {}

        state.pending_tool_name = tool_name
        state.pending_tool_args = tool_args
        return state.to_graph_state()

    def _route_after_decision(self, raw_state: dict[str, Any]) -> str:
        state = AgentState.from_graph_state(raw_state)
        if state.final_response or not state.pending_tool_name or state.intent is None:
            return "finalize_response"
        if state.intent.action_type in {"answer_only", "finish"}:
            return "finalize_response"
        return "execute_tool"

    def _execute_tool(self, raw_state: dict[str, Any]) -> dict[str, Any]:
        state = AgentState.from_graph_state(raw_state)
        tool_name = state.pending_tool_name
        if not tool_name:
            state.last_tool_result = {
                "success": False,
                "message": "No tool selected for execution.",
            }
            return state.to_graph_state()

        result = self.tools.execute(tool_name, **state.pending_tool_args)
        state.last_tool_result = {"tool_name": tool_name, **result}
        state.pending_tool_name = None
        state.pending_tool_args = {}
        state.iteration_count += 1
        return state.to_graph_state()

    def _observe_result(self, raw_state: dict[str, Any]) -> dict[str, Any]:
        state = AgentState.from_graph_state(raw_state)
        result = state.last_tool_result or {}
        tool_name = result.get("tool_name")
        if tool_name:
            state.apply_tool_result(tool_name, result)
        return state.to_graph_state()

    def _finalize_response(self, raw_state: dict[str, Any]) -> dict[str, Any]:
        state = AgentState.from_graph_state(raw_state)
        response = self._answer_with_model(state) or self._fallback_final_response(state)
        state.final_response = response
        if state.task.status != "failed":
            state.task.status = "done"
        return state.to_graph_state()

    def _plan_with_model(self, state: AgentState) -> AgentIntent | None:
        if self.model is None:
            return None

        conversation_excerpt = "\n".join(
            f"{message.role}: {message.content}" for message in state.conversation.messages[-6:]
        )
        browser_snapshot = {
            "browser_open": state.browser.browser_open,
            "current_url": state.browser.current_url,
            "current_title": state.browser.current_title,
            "page_text_excerpt": (state.browser.last_page_text or "")[:1500],
            "last_observation": state.browser.last_observation,
            "last_elements": [element.model_dump() for element in state.browser.last_interactive_elements[:10]],
        }
        try:
            structured = self.model.with_structured_output(AgentIntent)
            messages = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "system", "content": INTENT_PROMPT},
            ]
            if state.planning.current_system_context:
                messages.append({"role": "system", "content": state.planning.current_system_context})
            messages.append(
                {
                    "role": "user",
                    "content": (
                        f"Conversation:\n{conversation_excerpt or '(empty)'}\n\n"
                        f"Browser snapshot:\n{browser_snapshot}\n\n"
                        f"Current user goal:\n{state.conversation.last_user_message or ''}"
                    ),
                }
            )
            return structured.invoke(messages)
        except Exception:  # noqa: BLE001
            return None

    def _answer_with_model(self, state: AgentState) -> str | None:
        if self.model is None:
            return None

        conversation_excerpt = "\n".join(
            f"{message.role}: {message.content}" for message in state.conversation.messages[-8:]
        )
        browser_snapshot = {
            "current_url": state.browser.current_url,
            "current_title": state.browser.current_title,
            "last_page_text": (state.browser.last_page_text or "")[:3000],
            "last_observation": state.browser.last_observation,
            "error_message": state.task.error_message,
        }
        try:
            messages = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "system", "content": FINAL_RESPONSE_PROMPT},
            ]
            if state.planning.current_system_context:
                messages.append({"role": "system", "content": state.planning.current_system_context})
            messages.append(
                {
                    "role": "user",
                    "content": (
                        f"Conversation:\n{conversation_excerpt or '(empty)'}\n\n"
                        f"Runtime snapshot:\n{browser_snapshot}\n\n"
                        f"Respond to the latest user message."
                    ),
                }
            )
            response = self.model.invoke(messages)
            return getattr(response, "content", None)
        except Exception:  # noqa: BLE001
            return None

    def _fallback_intent(self, state: AgentState) -> AgentIntent:
        message = (state.conversation.last_user_message or "").strip()
        lower = message.lower()
        current_url = state.browser.current_url
        last_observation = state.browser.last_observation or {}

        if state.last_tool_result and not state.last_tool_result.get("success") and state.consecutive_failures >= 1:
            return AgentIntent(
                needs_browser=False,
                action_type="finish",
                goal=state.task.current_goal or message,
                plan=state.task.current_plan,
                current_step="Stop after repeated browser failure.",
                response_strategy="Explain the failure clearly.",
            )

        if state.last_tool_result and state.last_tool_result.get("success"):
            follow_up_intent = self._intent_after_successful_tool(state, message, lower)
            if follow_up_intent is not None:
                return follow_up_intent

        if self._is_open_browser_request(lower):
            if state.browser.browser_open:
                return AgentIntent(
                    needs_browser=False,
                    action_type="finish",
                    goal=message,
                    plan=["Confirm that the browser is already open."],
                    current_step="Answer directly.",
                    response_strategy="Confirm that the browser is already open.",
                )
            return AgentIntent(
                needs_browser=False,
                action_type="tool_call",
                goal=message,
                plan=["Open the browser.", "Confirm that it is ready."],
                current_step="Open the browser.",
                tool_name="open_browser",
                tool_args={},
                response_strategy="Confirm that the browser session is ready.",
            )

        direct_url = self._extract_url(message)
        if direct_url:
            return AgentIntent(
                needs_browser=True,
                action_type="tool_call",
                goal=message,
                plan=["Navigate to the requested URL.", "Answer using the resulting page."],
                current_step=f"Open {direct_url}.",
                tool_name="goto_url",
                tool_args={"url": direct_url},
                response_strategy="Summarize the resulting page when useful.",
            )

        if self._is_search_request(lower):
            query = self._search_query_from_message(message)
            engine = detect_search_engine(current_url)
            search_url = infer_search_url(
                query,
                current_url=current_url,
                default_engine=state.settings.default_search_engine,
            )
            return AgentIntent(
                needs_browser=True,
                action_type="tool_call",
                goal=message,
                plan=[
                    "Use the active search engine if one is already open, otherwise open a default search engine.",
                    "Use the resulting page context to respond.",
                ],
                current_step=f"Search {engine or 'google'} for {query}.",
                tool_name="goto_url",
                tool_args={"url": search_url},
                response_strategy="Report the best matching results.",
            )

        inferred_navigation = self._infer_navigation_target(message)
        if inferred_navigation:
            return AgentIntent(
                needs_browser=True,
                action_type="tool_call",
                goal=message,
                plan=["Resolve the requested site.", "Use the resulting page context to respond."],
                current_step=f"Resolve navigation target: {inferred_navigation}.",
                tool_name="goto_url",
                tool_args={"url": inferred_navigation},
                response_strategy="Confirm where the agent landed.",
            )

        if any(token in lower for token in ["primeiro resultado", "first result"]):
            results = last_observation.get("results") or []
            if results:
                return AgentIntent(
                    needs_browser=True,
                    action_type="tool_call",
                    goal=message,
                    plan=["Open the first search result.", "Read the destination page.", "Answer the user."],
                    current_step="Open the first result URL.",
                    tool_name="goto_url",
                    tool_args={"url": results[0]["url"]},
                    response_strategy="Summarize the destination page.",
                )

        if current_url and any(token in lower for token in ["clique", "click "]):
            target = self._target_after_keyword(message, ["clique em", "clique", "click"])
            if target:
                return AgentIntent(
                    needs_browser=True,
                    action_type="tool_call",
                    goal=message,
                    plan=["Click the requested target.", "Observe the result.", "Respond."],
                    current_step=f"Click {target}.",
                    tool_name="click",
                    tool_args={"target": target},
                    response_strategy="Describe the resulting page.",
                )

        if current_url and any(token in lower for token in ["digite", "type "]):
            target, text = self._extract_type_command(message)
            if target and text:
                return AgentIntent(
                    needs_browser=True,
                    action_type="tool_call",
                    goal=message,
                    plan=["Type into the current page field.", "Observe the result."],
                    current_step=f"Type text into {target}.",
                    tool_name="type_text",
                    tool_args={"target": target, "text": text},
                    response_strategy="Describe the updated state.",
                )

        if current_url and any(token in lower for token in ["pressione", "aperte", "press "]):
            key = self._target_after_keyword(message, ["pressione", "aperte", "press"])
            if key:
                return AgentIntent(
                    needs_browser=True,
                    action_type="tool_call",
                    goal=message,
                    plan=["Press the requested key.", "Observe the current page."],
                    current_step=f"Press {key}.",
                    tool_name="press_key",
                    tool_args={"key": key},
                    response_strategy="Describe the current state after the key press.",
                )

        if current_url and any(token in lower for token in ["scroll", "role", "rolar"]):
            direction = "down" if any(token in lower for token in ["down", "baixo"]) else "up"
            return AgentIntent(
                needs_browser=True,
                action_type="tool_call",
                goal=message,
                plan=["Scroll the page.", "Observe the current page."],
                current_step=f"Scroll {direction}.",
                tool_name="scroll",
                tool_args={"direction": direction},
                response_strategy="Confirm the scroll action.",
            )

        if current_url and any(token in lower for token in ["liste os elementos", "list interactive", "elementos interativos"]):
            return AgentIntent(
                needs_browser=True,
                action_type="tool_call",
                goal=message,
                plan=["List the visible interactive elements.", "Answer with the list."],
                current_step="Inspect interactive elements.",
                tool_name="list_interactive_elements",
                tool_args={},
                response_strategy="Return the visible controls.",
            )

        if current_url and self._is_search_results_request(lower):
            if not state.browser.last_page_text:
                return AgentIntent(
                    needs_browser=True,
                    action_type="tool_call",
                    goal=message,
                    plan=["Extract the current search results page text.", "List the main results."],
                    current_step="Extract the current page text.",
                    tool_name="extract_page_text",
                    tool_args={},
                    response_strategy="List the main search results from the current page.",
                )
            return AgentIntent(
                needs_browser=False,
                action_type="answer_only",
                goal=message,
                plan=["Answer from the current search results page text."],
                current_step="Use the extracted search results text.",
                response_strategy="List the main search results from the current page.",
            )

        if any(token in lower for token in ["volte", "go back", "back"]):
            return AgentIntent(
                needs_browser=True,
                action_type="tool_call",
                goal=message,
                plan=["Go back to the previous page.", "Answer with the updated page context."],
                current_step="Go back.",
                tool_name="go_back",
                tool_args={},
                response_strategy="Confirm the previous page.",
            )

        if current_url and any(
            token in lower
            for token in [
                "resuma",
                "sumarize",
                "summarize",
                "o que esta página",
                "what does this page",
                "esta página",
                "página atual",
                "fala sobre",
                "about ",
            ]
        ):
            if not state.browser.last_page_text:
                return AgentIntent(
                    needs_browser=True,
                    action_type="tool_call",
                    goal=message,
                    plan=["Extract the current page text.", "Answer the question about the page."],
                    current_step="Extract the current page text.",
                    tool_name="extract_page_text",
                    tool_args={},
                    response_strategy="Answer from the extracted page text.",
                )
            return AgentIntent(
                needs_browser=False,
                action_type="answer_only",
                goal=message,
                plan=["Answer from the current page context."],
                current_step="Use the extracted page text.",
                response_strategy="Answer from the extracted page text.",
            )

        if current_url and any(token in lower for token in ["url atual", "current url", "qual a url"]):
            return AgentIntent(
                needs_browser=True,
                action_type="tool_call",
                goal=message,
                plan=["Read the current page metadata.", "Answer with the current URL."],
                current_step="Read page metadata.",
                tool_name="get_page_metadata",
                tool_args={},
                response_strategy="Report the current URL.",
            )

        if current_url and any(token in lower for token in ["titulo", "título", "current title", "qual o título", "qual o titulo"]):
            return AgentIntent(
                needs_browser=True,
                action_type="tool_call",
                goal=message,
                plan=["Read the current page metadata.", "Answer with the current title."],
                current_step="Read page metadata.",
                tool_name="get_page_metadata",
                tool_args={},
                response_strategy="Report the current title.",
            )

        if current_url and state.browser.last_page_text:
            return AgentIntent(
                needs_browser=False,
                action_type="answer_only",
                goal=message,
                plan=["Answer from the current browser context when possible."],
                current_step="Use current page context.",
                response_strategy="Answer using the current page context.",
            )

        return AgentIntent(
            needs_browser=False,
            action_type="finish",
            goal=message,
            plan=["Respond directly without browser access."],
            current_step="Answer directly.",
            response_strategy="Answer from conversation only.",
        )

    def _fallback_final_response(self, state: AgentState) -> str:
        if state.task.error_message:
            return f"I could not complete the request: {state.task.error_message}"

        capabilities = self._capabilities_response(state.conversation.last_user_message or "")
        if capabilities is not None:
            return capabilities

        result = state.last_tool_result or state.browser.last_observation or {}
        if result.get("results"):
            lines = ["Top results:"]
            for item in result["results"][:5]:
                lines.append(f"- {item['title']}: {item['url']}")
            return "\n".join(lines)

        if state.browser.last_page_text:
            page_answer = self._answer_from_page_text(
                state.conversation.last_user_message or "",
                state.browser.last_page_text,
            )
            if page_answer:
                return page_answer
            return state.browser.last_page_text[:900].strip()

        if state.browser.current_url:
            title = state.browser.current_title or "Current page"
            return f"{title}\n{state.browser.current_url}"

        if state.browser.browser_open:
            return "Browser is open and ready."

        return "I do not have enough context yet to answer that."

    def _build_model(self):
        if not os.getenv("OPENAI_API_KEY"):
            return None
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"), temperature=0)

    def _intent_after_successful_tool(
        self,
        state: AgentState,
        message: str,
        lower: str,
    ) -> AgentIntent | None:
        tool_name = state.last_tool_result.get("tool_name")
        if tool_name == "open_browser":
            if self._is_open_browser_request(lower):
                return AgentIntent(
                    needs_browser=False,
                    action_type="finish",
                    goal=message,
                    plan=["Confirm that the browser is open."],
                    current_step="Answer directly.",
                    response_strategy="Confirm that the browser session is ready.",
                )
            return None

        if tool_name in {"goto_url", "click", "go_back"}:
            if any(token in lower for token in ["resuma", "resuma a página", "summarize", "sumarize", "o que esta página", "what does this page"]):
                return AgentIntent(
                    needs_browser=True,
                    action_type="tool_call",
                    goal=message,
                    plan=["Extract the current page text.", "Answer the user's question."],
                    current_step="Extract the current page text.",
                    tool_name="extract_page_text",
                    tool_args={},
                    response_strategy="Answer from the extracted page text.",
                )
            return AgentIntent(
                needs_browser=False,
                action_type="finish",
                goal=message,
                plan=["Confirm the current page after the browser action."],
                current_step="Answer directly.",
                response_strategy="Confirm the current title and URL.",
            )

        if tool_name in {"extract_page_text", "get_page_metadata", "list_interactive_elements", "type_text", "press_key", "scroll"}:
            return AgentIntent(
                needs_browser=False,
                action_type="answer_only",
                goal=message,
                plan=["Answer from the latest browser observation."],
                current_step="Answer directly.",
                response_strategy="Use the latest browser observation.",
            )

        return None

    @staticmethod
    def _is_search_request(lowered_text: str) -> bool:
        return any(
            token in lowered_text
            for token in [
                "research",
                "procure",
                "pesquise",
                "busque",
                "caixa de pesquisa",
                "caixa de busca",
                "search for",
                "search ",
                "find ",
            ]
        )

    @staticmethod
    def _extract_url(text: str) -> str | None:
        match = re.search(r"https?://\S+", text)
        if match:
            return match.group(0).rstrip(".,)")
        bare_domain = re.search(
            r"\b((?:[a-z0-9-]+\.)+[a-z]{2,})(?:/[^\s]*)?\b",
            text.lower(),
        )
        if bare_domain:
            return f"https://{bare_domain.group(1)}"
        return None

    @staticmethod
    def _search_query_from_message(text: str) -> str:
        stripped = text.strip()
        patterns = [
            r"(?:agora\s+)?(?:na\s+caixa\s+de\s+(?:pesquisa|busca)\s+)?(?:procure|pesquise|busque)\s+(?:por\s+)?(.+)$",
            r"(?:agora\s+)?(?:search\s+for|search|find)\s+(.+)$",
        ]
        for pattern in patterns:
            match = re.search(pattern, stripped, flags=re.IGNORECASE)
            if match:
                query = match.group(1).strip(" .")
                if query:
                    return query
        cleaned = re.sub(
            r"^(?:agora\s+)?(?:na\s+caixa\s+de\s+(?:pesquisa|busca)\s+)?",
            "",
            stripped,
            flags=re.IGNORECASE,
        ).strip()
        return cleaned or stripped

    def _infer_navigation_target(self, text: str) -> str | None:
        lowered = text.lower()
        navigation_markers = ["abra", "open", "vá para", "va para", "go to", "site", "website"]
        if not any(marker in lowered for marker in navigation_markers):
            return None

        known_site = self._known_site_url(text)
        if known_site:
            return known_site

        domain_match = re.search(r"\b((?:[a-z0-9-]+\.)+[a-z]{2,})(?:/[^\s]*)?\b", lowered)
        if domain_match:
            return f"https://{domain_match.group(1)}"
        return None

    @staticmethod
    def _target_after_keyword(text: str, keywords: list[str]) -> str | None:
        lowered = text.lower()
        for keyword in keywords:
            if keyword in lowered:
                start = lowered.index(keyword) + len(keyword)
                return text[start:].strip(" :\"'")
        return None

    @staticmethod
    def _quoted_text(text: str) -> str | None:
        match = re.search(r"['\"]([^'\"]+)['\"]", text)
        return match.group(1) if match else None

    @staticmethod
    def _is_open_browser_request(lowered_message: str) -> bool:
        return any(
            phrase in lowered_message
            for phrase in [
                "abra o browser",
                "abrir o browser",
                "abra o navegador",
                "abrir o navegador",
                "open browser",
                "open the browser",
                "abra o chromium",
                "abrir o chromium",
            ]
        )

    @staticmethod
    def _known_site_url(text: str) -> str | None:
        known_sites = {
            "hacker news": "https://news.ycombinator.com",
            "hn": "https://news.ycombinator.com",
            "github": "https://github.com",
            "openai": "https://openai.com",
            "langchain": "https://www.langchain.com",
            "python": "https://www.python.org",
            "google": "https://www.google.com",
            "youtube": "https://www.youtube.com",
            "wikipedia": "https://www.wikipedia.org",
            "langgraph docs": "https://langchain-ai.github.io/langgraph/",
            "langgraph": "https://langchain-ai.github.io/langgraph/",
        }
        lowered = text.lower()
        for name, url in known_sites.items():
            if name in lowered:
                return url
        return None

    @staticmethod
    def _extract_type_command(text: str) -> tuple[str | None, str | None]:
        quoted = AgentXLangGraphAgent._quoted_text(text)
        if quoted:
            before_quote = text.split(quoted)[0]
            target = AgentXLangGraphAgent._target_after_keyword(before_quote, ["digite em", "type in", "digite", "type"])
            target = target.strip(" :\"'") if target else "search"
            return target or "search", quoted

        match = re.search(r"(?:digite|type)\s+(\S+)\s+(.+)$", text, re.IGNORECASE)
        if match:
            return match.group(1), match.group(2).strip()
        return None, None

    @staticmethod
    def _answer_from_page_text(user_message: str, page_text: str) -> str | None:
        lowered = user_message.lower()
        if AgentXLangGraphAgent._is_search_results_request(lowered):
            results = AgentXLangGraphAgent._search_results_from_page_text(page_text)
            if results:
                return "Top results from the current page:\n" + "\n".join(f"- {item}" for item in results)
            return None
        if any(token in lowered for token in ["resuma", "sumarize", "summarize"]):
            excerpt = page_text[:900].strip()
            return f"Summary based on the current page:\n\n{excerpt}" if excerpt else None

        topic_match = re.search(r"(?:fala sobre|diz sobre|about)\s+([a-z0-9 _\\-./]+)\??$", lowered)
        if not topic_match:
            return None

        topic = topic_match.group(1).strip(" ?.!")
        if not topic:
            return None

        snippets: list[str] = []
        for paragraph in re.split(r"\n{2,}", page_text):
            if topic.lower() in paragraph.lower():
                snippets.append(paragraph.strip())
            if len(snippets) >= 2:
                break

        if not snippets:
            return f"I could not find mentions of `{topic}` in the extracted page text."

        answer = "\n\n".join(snippets)
        return f"About `{topic}`:\n\n{answer[:1200].strip()}"

    @staticmethod
    def _is_search_results_request(lowered_text: str) -> bool:
        return any(
            token in lowered_text
            for token in [
                "principais resultados",
                "resultados principais",
                "liste os resultados",
                "listar os resultados",
                "quais os resultados",
                "top results",
                "main results",
            ]
        )

    @staticmethod
    def _search_results_from_page_text(page_text: str) -> list[str]:
        candidates: list[str] = []
        ignored = {
            "google",
            "todos",
            "all",
            "images",
            "imagens",
            "videos",
            "vídeos",
            "maps",
            "shopping",
            "news",
            "notícias",
            "tools",
            "ferramentas",
        }
        for block in re.split(r"\n{2,}", page_text):
            lines = [re.sub(r"\s+", " ", line).strip() for line in block.splitlines()]
            lines = [line for line in lines if line]
            if not lines:
                continue
            title = lines[0]
            if len(title) < 12 or len(title) > 140:
                continue
            if title.lower() in ignored:
                continue
            if title.startswith("http://") or title.startswith("https://"):
                continue
            if title not in candidates:
                candidates.append(title)
            if len(candidates) >= 5:
                break
        return candidates

    @staticmethod
    def _capabilities_response(user_message: str) -> str | None:
        lowered = user_message.lower().strip()
        if not lowered:
            return None
        triggers = [
            "o que vc consegue fazer",
            "o que você consegue fazer",
            "o que consegue fazer",
            "what can you do",
            "como você pode ajudar",
            "ajuda",
            "help",
        ]
        if not any(trigger in lowered for trigger in triggers):
            return None
        return (
            "Posso navegar no browser com `@web.open`, `@web.goto`, `@web.search`, interagir com páginas com "
            "`@web.click`, `@web.type`, `@web.press`, `@web.extract`, travar namespaces com `@focus`, aplicar "
            "presets com `@mode`, gerenciar plugins com `@plugins list|enable|disable` e mostrar a referência "
            "com `@help`."
        )
