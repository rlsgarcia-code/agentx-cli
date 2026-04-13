from __future__ import annotations

import os
import re
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import uuid4

from agentx_cli.engine.schema.common import MessageEntry
from agentx_cli.engine.schemas import AgentState
from agentx_plugin_sdk.loader import LoadedPlugin, PluginRegistry
from agentx_plugin_sdk.models import PluginUsageContextRequest

from .models import PlanningActionCandidate, PlanningDecision, PlanningReplayEvent, PluginSelectionDescriptor, PluginUseCase, ReplayBufferItem
from .store import PlanningStore
from .curator import PlanningDatasetCurator
from .formatter import PlanningTargetFormatter
from .worker import PlanningTrainingWorker

_TOKEN_RE = re.compile(r"[a-z0-9_./-]+", re.IGNORECASE)


class PlanningEngine:
    def __init__(
        self,
        plugin_registry: PluginRegistry,
        db_path: Path | None = None,
        mode_namespace_weights_resolver: Callable[[AgentState], dict[str, float]] | None = None,
    ) -> None:
        self.plugin_registry = plugin_registry
        self.store = PlanningStore(db_path or self.default_db_path())
        self.curator = PlanningDatasetCurator(self.store)
        self.formatter = PlanningTargetFormatter()
        self.worker = PlanningTrainingWorker()
        self._mode_namespace_weights_resolver = mode_namespace_weights_resolver or self._default_mode_namespace_weights

    @staticmethod
    def default_db_path() -> Path:
        override = os.getenv("AGENTX_PLANNING_DB_PATH", "").strip()
        if override:
            return Path(override).expanduser().resolve()
        return (Path(tempfile.gettempdir()) / "agentx_cli" / "planning.sqlite3").resolve()

    def plan_turn(self, state: AgentState, user_input: str, *, round_override_namespace: str | None = None) -> PlanningDecision:
        chat_turn_id = state.planning.chat_turn_counter + 1
        chat_message_index = len(state.conversation.messages)
        history_window_snapshot = self._history_window_snapshot(state)
        history_window_ref = self._history_window_ref(state)
        relevant_namespaces = self._relevant_namespaces(state, user_input, round_override_namespace)
        intent = self._infer_intent(state, user_input, relevant_namespaces)
        candidates = self._rank_candidates(state, user_input, relevant_namespaces)
        chosen = candidates[0] if candidates else None
        system_context = self._build_system_context(state, user_input, intent, relevant_namespaces, chosen, candidates[:3], round_override_namespace)
        event_id = uuid4().hex
        return self._persist_plan_decision(
            state,
            event_id=event_id,
            chat_turn_id=chat_turn_id,
            chat_message_index=chat_message_index,
            history_window_ref=history_window_ref,
            history_window_snapshot=history_window_snapshot,
            intent=intent,
            relevant_namespaces=relevant_namespaces,
            candidates=candidates,
            chosen=chosen,
            system_context=system_context,
            round_override_namespace=round_override_namespace,
        )

    def plan_direct_turn(
        self,
        state: AgentState,
        *,
        raw_input: str,
        namespace: str | None,
        command_name: str,
        selection_origin: str,
    ) -> PlanningDecision:
        chat_turn_id = state.planning.chat_turn_counter + 1
        chat_message_index = len(state.conversation.messages)
        history_window_snapshot = self._history_window_snapshot(state)
        history_window_ref = self._history_window_ref(state)
        relevant_namespaces = self._direct_relevant_namespaces(state, namespace)
        candidate_space = self._candidate_space(state, relevant_namespaces)
        chosen = self._direct_candidate(
            state,
            raw_input=raw_input,
            namespace=namespace,
            command_name=command_name,
            selection_origin=selection_origin,
        )
        candidates = self._merge_candidate_space(candidate_space, chosen)
        intent = self._direct_intent(raw_input=raw_input, namespace=namespace, command_name=command_name, selection_origin=selection_origin)
        system_context = self._build_system_context(state, raw_input, intent, relevant_namespaces, chosen, candidates[:3], state.planning.round_override_namespace)
        event_id = uuid4().hex
        return self._persist_plan_decision(
            state,
            event_id=event_id,
            chat_turn_id=chat_turn_id,
            chat_message_index=chat_message_index,
            history_window_ref=history_window_ref,
            history_window_snapshot=history_window_snapshot,
            intent=intent,
            relevant_namespaces=relevant_namespaces,
            candidates=candidates,
            chosen=chosen,
            system_context=system_context,
            round_override_namespace=state.planning.round_override_namespace,
        )

    def record_execution(
        self,
        state: AgentState,
        *,
        event_type: str,
        raw_input: str,
        namespace: str | None,
        command_name: str,
        result_status: str,
        result_title: str,
        result_preview: str,
        advance_turn: bool = False,
    ) -> None:
        if advance_turn:
            state.planning.chat_turn_counter += 1
            state.planning.last_intent_inference = raw_input
        history_window_snapshot = self._history_window_snapshot(state)
        history_window_ref = self._history_window_ref(state)
        namespace_label = namespace or "global"
        followed_suggestion = self._matches_suggested_step(state, namespace_label, command_name, raw_input)
        if (state.planning.last_selection_origin or "") in {"user_direct", "focused_implicit", "user_recorded_skill"}:
            followed_suggestion = False
        chosen_action = {
            "action_id": f"{namespace_label}:{command_name}",
            "namespace": namespace_label,
            "summary": raw_input,
            "command_preview": raw_input,
            "selection_origin": state.planning.last_selection_origin or "unknown",
            "selection_confidence": state.planning.last_selection_confidence,
            "selected_by_user": (state.planning.last_selection_origin or "").startswith("user_") or state.planning.last_selection_origin in {"focused_implicit", "user_direct"},
        }
        reward = 1.0 if result_status == "ok" else -1.0
        if followed_suggestion:
            reward += 0.25
        event_id = uuid4().hex
        state.planning.last_execution_result = {
            "status": result_status,
            "title": result_title,
            "namespace": namespace_label,
            "command_name": command_name,
            "followed_suggestion": followed_suggestion,
            "selection_origin": state.planning.last_selection_origin,
        }

        self.store.record_execution_event(
            PlanningReplayEvent(
                event_id=event_id,
                event_type=event_type,
                session_id=state.planning.session_id,
                conversation_id=state.planning.conversation_id,
                planning_event_id=state.planning.last_planning_event_id,
                chat_turn_id=state.planning.chat_turn_counter,
                chat_message_index=len(state.conversation.messages),
                history_window_ref=history_window_ref,
                history_window_snapshot=history_window_snapshot,
                intent_inference_at_t=state.planning.last_intent_inference or "",
                focused_namespaces=list(state.focus.active_namespaces),
                mode_name=state.focus.mode_name,
                mode_namespace_weights=self._mode_namespace_weights(state),
                active_plugins=[plugin.manifest.id for plugin in self.plugin_registry.active_plugins],
                active_namespaces=self._all_active_namespaces(),
                candidate_actions=[],
                chosen_action=chosen_action,
                chosen_action_value=state.planning.last_chosen_action_value,
                executed_action=chosen_action,
                execution_result={
                    "status": result_status,
                    "title": result_title,
                    "preview": result_preview[:400],
                    "followed_suggestion": followed_suggestion,
                },
                user_feedback={"implicit_follow": followed_suggestion},
                reward=reward,
                next_state_ref={
                    "last_execution_title": result_title,
                    "post_history_window_ref": history_window_ref,
                    "post_history_window_snapshot": history_window_snapshot,
                    "selection_origin": state.planning.last_selection_origin,
                },
                done=result_status != "ok",
            )
        )
        state.planning.last_execution_event_id = event_id
        implicit_feedback_event_id = uuid4().hex
        self.store.record_feedback_event(
            PlanningReplayEvent(
                event_id=implicit_feedback_event_id,
                event_type="feedback",
                session_id=state.planning.session_id,
                conversation_id=state.planning.conversation_id,
                planning_event_id=state.planning.last_planning_event_id,
                execution_event_id=event_id,
                chat_turn_id=state.planning.chat_turn_counter,
                chat_message_index=len(state.conversation.messages),
                history_window_ref=history_window_ref,
                history_window_snapshot=history_window_snapshot,
                intent_inference_at_t=state.planning.last_intent_inference or "",
                focused_namespaces=list(state.focus.active_namespaces),
                mode_name=state.focus.mode_name,
                mode_namespace_weights=self._mode_namespace_weights(state),
                active_plugins=[plugin.manifest.id for plugin in self.plugin_registry.active_plugins],
                active_namespaces=self._all_active_namespaces(),
                candidate_actions=[],
                chosen_action=None,
                chosen_action_value=None,
                executed_action=None,
                execution_result=None,
                user_feedback={},
                reward=0.25 if followed_suggestion else 0.0,
                next_state_ref={},
                done=False,
                feedback_kind="implicit_follow",
                feedback_payload={
                    "followed_suggestion": followed_suggestion,
                    "suggested_action_id": state.planning.last_suggested_action_id,
                    "suggested_command_preview": state.planning.last_suggested_command_preview,
                    "executed_action_id": chosen_action["action_id"],
                    "selection_origin": state.planning.last_selection_origin,
                },
            )
        )
        state.planning.last_feedback_event_id = implicit_feedback_event_id
        self.store.process_replay_backlog(limit=32)

    def record_feedback(
        self,
        state: AgentState,
        *,
        feedback_kind: str,
        reward: float,
        payload: dict[str, Any] | None = None,
        advance_turn: bool = False,
    ) -> str:
        if advance_turn:
            state.planning.chat_turn_counter += 1
        history_window_snapshot = self._history_window_snapshot(state)
        history_window_ref = self._history_window_ref(state)
        event_id = uuid4().hex
        self.store.record_feedback_event(
            PlanningReplayEvent(
                event_id=event_id,
                event_type="feedback",
                session_id=state.planning.session_id,
                conversation_id=state.planning.conversation_id,
                planning_event_id=state.planning.last_planning_event_id,
                execution_event_id=state.planning.last_execution_event_id,
                chat_turn_id=state.planning.chat_turn_counter,
                chat_message_index=len(state.conversation.messages),
                history_window_ref=history_window_ref,
                history_window_snapshot=history_window_snapshot,
                intent_inference_at_t=state.planning.last_intent_inference or "",
                focused_namespaces=list(state.focus.active_namespaces),
                mode_name=state.focus.mode_name,
                mode_namespace_weights=self._mode_namespace_weights(state),
                active_plugins=[plugin.manifest.id for plugin in self.plugin_registry.active_plugins],
                active_namespaces=self._all_active_namespaces(),
                candidate_actions=[],
                chosen_action=None,
                chosen_action_value=None,
                executed_action=None,
                execution_result=None,
                user_feedback={},
                reward=reward,
                next_state_ref={},
                done=False,
                feedback_kind=feedback_kind,
                feedback_payload=payload or {},
            )
        )
        state.planning.last_feedback_event_id = event_id
        self.store.process_replay_backlog(limit=32)
        return event_id

    def process_replay_backlog(self, limit: int = 128) -> int:
        return self.store.process_replay_backlog(limit=limit)

    def sample_replay_batch(
        self,
        batch_size: int = 32,
        *,
        min_priority: float = 0.0,
        strategy: str = "priority",
    ) -> list[ReplayBufferItem]:
        return self.store.sample_replay_batch(batch_size=batch_size, min_priority=min_priority, strategy=strategy)

    def replay_buffer_stats(self) -> dict[str, object]:
        return self.store.replay_buffer_stats()

    def export_replay_dataset(
        self,
        output_path: Path,
        *,
        batch_size: int | None = None,
        min_priority: float = 0.0,
        strategy: str = "priority",
    ) -> dict[str, object]:
        return self.store.export_replay_buffer(
            output_path,
            batch_size=batch_size,
            min_priority=min_priority,
            strategy=strategy,
        )

    def curate_dataset_bundle(
        self,
        output_dir: Path,
        *,
        strategy: str = "diverse",
        batch_size: int = 256,
        min_priority: float = 0.0,
    ) -> dict[str, object]:
        return self.curator.curate_dataset_bundle(
            output_dir,
            strategy=strategy,
            batch_size=batch_size,
            min_priority=min_priority,
        )

    def build_training_corpus(
        self,
        bundles_root: Path,
        output_dir: Path,
        *,
        strategy: str = "diverse",
        validation_ratio: float = 0.2,
        bundle_limit: int | None = None,
        max_items: int | None = None,
    ) -> dict[str, object]:
        return self.worker.build_training_corpus(
            bundles_root,
            output_dir,
            strategy=strategy,
            validation_ratio=validation_ratio,
            bundle_limit=bundle_limit,
            max_items=max_items,
        )

    def format_training_targets(
        self,
        corpus_dir: Path,
        output_dir: Path,
        *,
        tasks: list[str] | None = None,
    ) -> dict[str, object]:
        return self.formatter.format_corpus(corpus_dir, output_dir, tasks=tasks)

    def clear_planning_buffer(self) -> dict[str, int]:
        return self.store.clear_planning_buffer()

    def _persist_plan_decision(
        self,
        state: AgentState,
        *,
        event_id: str,
        chat_turn_id: int,
        chat_message_index: int,
        history_window_ref: dict[str, int],
        history_window_snapshot: list[dict[str, str]],
        intent: str,
        relevant_namespaces: list[str],
        candidates: list[PlanningActionCandidate],
        chosen: PlanningActionCandidate | None,
        system_context: str,
        round_override_namespace: str | None,
    ) -> PlanningDecision:
        state.planning.chat_turn_counter = chat_turn_id
        state.planning.current_system_context = system_context
        state.planning.last_intent_inference = intent
        state.planning.last_chosen_action = chosen.action_id if chosen is not None else None
        state.planning.last_chosen_action_value = chosen.value if chosen is not None else None
        state.planning.last_suggested_action_id = chosen.action_id if chosen is not None else None
        state.planning.last_suggested_namespace = chosen.namespace if chosen is not None else None
        state.planning.last_suggested_step_summary = chosen.summary if chosen is not None else None
        state.planning.last_suggested_command_preview = chosen.command_preview if chosen is not None else None
        state.planning.last_selection_origin = chosen.selection_origin if chosen is not None else None
        state.planning.last_selection_confidence = chosen.selection_confidence if chosen is not None else None
        state.planning.last_candidate_actions = [self._candidate_dict(item) or {} for item in candidates[:5]]
        state.planning.last_relevant_namespaces = relevant_namespaces
        state.planning.last_history_window_ref = history_window_ref
        state.planning.last_planning_event_id = event_id

        self.store.record_plan_turn(
            PlanningReplayEvent(
                event_id=event_id,
                event_type="plan_turn",
                session_id=state.planning.session_id,
                conversation_id=state.planning.conversation_id,
                chat_turn_id=chat_turn_id,
                chat_message_index=chat_message_index,
                history_window_ref=history_window_ref,
                history_window_snapshot=history_window_snapshot,
                intent_inference_at_t=intent,
                focused_namespaces=list(state.focus.active_namespaces),
                mode_name=state.focus.mode_name,
                mode_namespace_weights=self._mode_namespace_weights(state),
                active_plugins=[plugin.manifest.id for plugin in self.plugin_registry.active_plugins],
                active_namespaces=self._all_active_namespaces(),
                candidate_actions=[self._candidate_dict(item) for item in candidates[:8]],
                chosen_action=self._candidate_dict(chosen) if chosen is not None else None,
                chosen_action_value=chosen.value if chosen is not None else None,
                executed_action=None,
                execution_result=None,
                user_feedback={"round_override_namespace": round_override_namespace},
                reward=None,
                next_state_ref={
                    "last_planning_event_id": event_id,
                    "last_suggested_action_id": state.planning.last_suggested_action_id,
                    "last_suggested_command_preview": state.planning.last_suggested_command_preview,
                },
                done=False,
            )
        )

        return PlanningDecision(
            event_id=event_id,
            conversation_id=state.planning.conversation_id,
            chat_turn_id=chat_turn_id,
            chat_message_index=chat_message_index,
            history_window_ref=history_window_ref,
            intent_inference=intent,
            relevant_namespaces=relevant_namespaces,
            candidate_actions=candidates[:8],
            chosen_action=chosen,
            system_context=system_context,
            round_override_namespace=round_override_namespace,
        )

    def _relevant_namespaces(self, state: AgentState, user_input: str, round_override_namespace: str | None) -> list[str]:
        active = self._all_active_namespaces()
        relevant: list[str] = []
        if round_override_namespace and round_override_namespace in active:
            relevant.append(round_override_namespace)
        for namespace in state.focus.active_namespaces:
            if namespace in active and namespace not in relevant:
                relevant.append(namespace)
        inferred = self._namespaces_from_text(user_input, active)
        for namespace in inferred:
            if namespace not in relevant:
                relevant.append(namespace)
        if not relevant:
            relevant = list(active)
        return relevant

    def _direct_relevant_namespaces(self, state: AgentState, namespace: str | None) -> list[str]:
        active = self._all_active_namespaces()
        relevant: list[str] = []
        normalized = (namespace or "").strip().lower()
        if normalized and normalized in active:
            relevant.append(normalized)
        for focused_namespace in state.focus.active_namespaces:
            if focused_namespace in active and focused_namespace not in relevant:
                relevant.append(focused_namespace)
        if not relevant:
            relevant = list(active)
        return relevant

    def _infer_intent(self, state: AgentState, user_input: str, relevant_namespaces: list[str]) -> str:
        recent_user_text = " ".join(
            message.content
            for message in state.conversation.messages[-6:]
            if message.role == "user"
        ).strip()
        basis = " | ".join(part for part in [recent_user_text, user_input.strip()] if part)
        if not basis:
            basis = "general assistance"
        namespace_hint = ",".join(relevant_namespaces) if relevant_namespaces else "general"
        return f"{basis[:220]} [{namespace_hint}]"

    @staticmethod
    def _direct_intent(*, raw_input: str, namespace: str | None, command_name: str, selection_origin: str) -> str:
        namespace_hint = (namespace or "global").strip().lower()
        return f"{selection_origin}:{raw_input.strip() or command_name} [{namespace_hint}]"

    def _rank_candidates(self, state: AgentState, user_input: str, relevant_namespaces: list[str]) -> list[PlanningActionCandidate]:
        query_text = " ".join(
            [message.content for message in state.conversation.messages[-4:] if message.role == "user"] + [user_input]
        )
        query_tokens = set(_TOKEN_RE.findall(query_text.lower()))
        candidates: list[PlanningActionCandidate] = []
        focus_set = set(state.focus.active_namespaces)
        mode_weights = self._mode_namespace_weights(state)

        for plugin in self.plugin_registry.active_plugins:
            for use_case in self._plugin_use_cases(plugin):
                if relevant_namespaces and use_case.namespace not in relevant_namespaces:
                    continue
                haystack = " ".join(
                    [
                        use_case.summary,
                        " ".join(use_case.when_to_use),
                        " ".join(use_case.tags),
                        " ".join(use_case.typical_steps),
                        use_case.command_preview,
                    ]
                ).lower()
                haystack_tokens = set(_TOKEN_RE.findall(haystack))
                overlap = len(query_tokens.intersection(haystack_tokens))
                value = float(overlap)
                if use_case.namespace in focus_set:
                    value += 2.0
                value += mode_weights.get(use_case.namespace, 0.0)
                if state.planning.round_override_namespace == use_case.namespace:
                    value += 4.0
                if state.planning.last_chosen_action and state.planning.last_chosen_action.startswith(f"{use_case.namespace}:"):
                    value += 0.5
                if value <= 0:
                    continue
                candidates.append(
                    PlanningActionCandidate(
                        action_id=f"{use_case.namespace}:{use_case.use_case_id}",
                        plugin_id=use_case.plugin_id,
                        namespace=use_case.namespace,
                        summary=use_case.summary,
                        command_preview=use_case.command_preview,
                        value=round(value, 3),
                        use_case_id=use_case.use_case_id,
                        tags=list(use_case.tags),
                        guardrails=list(use_case.guardrails),
                    )
                )

        candidates.sort(key=lambda item: (-item.value, item.namespace, item.action_id))
        return candidates

    def _candidate_space(self, state: AgentState, relevant_namespaces: list[str]) -> list[PlanningActionCandidate]:
        candidates: list[PlanningActionCandidate] = []
        focus_set = set(state.focus.active_namespaces)
        mode_weights = self._mode_namespace_weights(state)
        for plugin in self.plugin_registry.active_plugins:
            for use_case in self._plugin_use_cases(plugin):
                if relevant_namespaces and use_case.namespace not in relevant_namespaces:
                    continue
                value = 0.0
                if use_case.namespace in focus_set:
                    value += 2.0
                value += mode_weights.get(use_case.namespace, 0.0)
                if state.planning.round_override_namespace == use_case.namespace:
                    value += 4.0
                candidates.append(
                    PlanningActionCandidate(
                        action_id=f"{use_case.namespace}:{use_case.use_case_id}",
                        plugin_id=use_case.plugin_id,
                        namespace=use_case.namespace,
                        summary=use_case.summary,
                        command_preview=use_case.command_preview,
                        value=round(value, 3),
                        use_case_id=use_case.use_case_id,
                        tags=list(use_case.tags),
                        guardrails=list(use_case.guardrails),
                        selection_origin="candidate_space",
                    )
                )
        candidates.sort(key=lambda item: (-item.value, item.namespace, item.action_id))
        return candidates

    def _direct_candidate(
        self,
        state: AgentState,
        *,
        raw_input: str,
        namespace: str | None,
        command_name: str,
        selection_origin: str,
    ) -> PlanningActionCandidate:
        namespace_label = (namespace or "global").strip().lower() or "global"
        confidence = self._selection_confidence(selection_origin)
        return PlanningActionCandidate(
            action_id=f"{namespace_label}:{command_name}",
            plugin_id=namespace_label,
            namespace=namespace_label,
            summary=raw_input,
            command_preview=raw_input,
            value=confidence,
            use_case_id="direct",
            tags=["direct-command"],
            guardrails=[],
            selection_origin=selection_origin,
            selection_confidence=confidence,
            selected_by_user=selection_origin in {"user_direct", "focused_implicit", "user_recorded_skill"},
        )

    @staticmethod
    def _selection_confidence(selection_origin: str) -> float:
        if selection_origin == "user_recorded_skill":
            return 1.0
        if selection_origin == "focused_implicit":
            return 0.4
        if selection_origin == "user_direct":
            return 0.25
        if selection_origin == "plugin_nl":
            return 0.6
        return 0.75

    @staticmethod
    def _merge_candidate_space(
        candidate_space: list[PlanningActionCandidate],
        chosen: PlanningActionCandidate,
    ) -> list[PlanningActionCandidate]:
        merged = [chosen]
        seen = {chosen.action_id}
        for item in candidate_space:
            if item.action_id in seen:
                continue
            seen.add(item.action_id)
            merged.append(item)
        return merged

    def _build_system_context(
        self,
        state: AgentState,
        raw_input: str,
        intent: str,
        relevant_namespaces: list[str],
        chosen: PlanningActionCandidate | None,
        top_candidates: list[PlanningActionCandidate],
        round_override_namespace: str | None,
    ) -> str:
        lines = [
            "Planning context:",
            f"- conversation_id: {state.planning.conversation_id}",
            f"- focus: {', '.join(state.focus.active_namespaces) if state.focus.active_namespaces else '(none)'}",
            f"- mode: {state.focus.mode_name or '(none)'}",
            f"- round override: {round_override_namespace or '(none)'}",
            f"- inferred intent: {intent}",
            f"- relevant namespaces: {', '.join(relevant_namespaces) if relevant_namespaces else '(none)'}",
        ]
        if chosen is not None:
            lines.append(f"- suggested next step: {chosen.summary} [{chosen.command_preview}]")
            lines.append(f"- estimated action value: {chosen.value}")
            lines.append(f"- selection origin: {chosen.selection_origin}")
            if chosen.selection_confidence is not None:
                lines.append(f"- selection confidence: {chosen.selection_confidence}")
        if top_candidates:
            lines.append("- candidate steps:")
            for item in top_candidates[:3]:
                lines.append(f"  - {item.namespace}: {item.summary} [{item.command_preview}] (value={item.value})")
        lines.extend(self._plugin_usage_context_lines(raw_input=raw_input, intent=intent, relevant_namespaces=relevant_namespaces, chosen=chosen, state=state))
        lines.append("- use this as guidance, not as implicit authorization for guarded actions.")
        return "\n".join(lines)

    def _history_window_snapshot(self, state: AgentState, limit: int = 8) -> list[dict[str, str]]:
        window = state.conversation.messages[-limit:]
        return [{"role": message.role, "content": message.content} for message in window]

    def _history_window_ref(self, state: AgentState, limit: int = 8) -> dict[str, int]:
        end = len(state.conversation.messages)
        start = max(0, end - limit)
        return {"start_message_index": start, "end_message_index": max(start, end - 1)}

    def _all_active_namespaces(self) -> list[str]:
        namespaces: list[str] = []
        for plugin in self.plugin_registry.active_plugins:
            for namespace in self._plugin_namespaces(plugin):
                if namespace not in namespaces:
                    namespaces.append(namespace)
        return namespaces

    @staticmethod
    def _candidate_dict(candidate: PlanningActionCandidate | None) -> dict[str, Any] | None:
        if candidate is None:
            return None
        return {
            "action_id": candidate.action_id,
            "plugin_id": candidate.plugin_id,
            "namespace": candidate.namespace,
            "summary": candidate.summary,
            "command_preview": candidate.command_preview,
            "value": candidate.value,
            "use_case_id": candidate.use_case_id,
            "tags": list(candidate.tags),
            "guardrails": list(candidate.guardrails),
            "selection_origin": candidate.selection_origin,
            "selection_confidence": candidate.selection_confidence,
            "selected_by_user": candidate.selected_by_user,
        }

    def _mode_namespace_weights(self, state: AgentState) -> dict[str, float]:
        weights = self._mode_namespace_weights_resolver(state)
        if weights:
            normalized = {
                str(namespace).strip().lower(): float(value)
                for namespace, value in weights.items()
                if str(namespace).strip()
            }
            for namespace in state.focus.active_namespaces:
                normalized.setdefault(namespace, 1.0)
            return normalized
        return self._default_mode_namespace_weights(state)

    @staticmethod
    def _default_mode_namespace_weights(state: AgentState) -> dict[str, float]:
        return {namespace: 1.0 for namespace in state.focus.active_namespaces}

    @staticmethod
    def _matches_suggested_step(state: AgentState, namespace_label: str, command_name: str, raw_input: str) -> bool:
        suggested_action_id = (state.planning.last_suggested_action_id or "").strip().lower()
        suggested_namespace = (state.planning.last_suggested_namespace or "").strip().lower()
        suggested_preview = (state.planning.last_suggested_command_preview or "").strip().lower()
        normalized_input = raw_input.strip().lower()
        normalized_command = command_name.strip().lower()
        if suggested_action_id and normalized_command == suggested_action_id:
            return True
        if suggested_preview:
            preview = suggested_preview[1:] if suggested_preview.startswith("@") else suggested_preview
            if normalized_input == suggested_preview or normalized_input == preview:
                return True
            if normalized_input.startswith(f"{suggested_preview} ") or normalized_input.startswith(f"{preview} "):
                return True
        return bool(suggested_namespace and namespace_label == suggested_namespace)

    def _plugin_use_cases(self, plugin: LoadedPlugin) -> list[PluginUseCase]:
        getter = getattr(plugin.instance, "use_case_catalog", None)
        if callable(getter):
            items = []
            for raw in getter():
                items.append(
                    PluginUseCase(
                        plugin_id=plugin.manifest.id,
                        use_case_id=str(raw.get("use_case_id") or raw.get("id") or "general"),
                        namespace=str(raw.get("namespace") or self._plugin_namespaces(plugin)[0]),
                        summary=str(raw.get("summary") or raw.get("title") or plugin.manifest.description or plugin.manifest.name),
                        when_to_use=[str(item) for item in raw.get("when_to_use", [])],
                        tags=[str(item) for item in raw.get("tags", [])],
                        typical_steps=[str(item) for item in raw.get("typical_steps", [])],
                        command_preview=str(raw.get("command_preview") or ""),
                        guardrails=[str(item) for item in raw.get("guardrails", [])],
                    )
                )
            if items:
                return items

        descriptor = self._plugin_selection_descriptor(plugin)
        return [
            PluginUseCase(
                plugin_id=plugin.manifest.id,
                use_case_id="general",
                namespace=descriptor.namespaces[0] if descriptor.namespaces else plugin.manifest.id,
                summary=descriptor.purpose,
                when_to_use=list(descriptor.use_when),
                tags=list(descriptor.example_requests),
                typical_steps=[f"use {descriptor.namespaces[0]} capabilities"] if descriptor.namespaces else [],
                command_preview=f"@{descriptor.namespaces[0]}.help" if descriptor.namespaces else f"@{plugin.manifest.id}.help",
                guardrails=[],
            )
        ]

    def _plugin_selection_descriptor(self, plugin: LoadedPlugin) -> PluginSelectionDescriptor:
        getter = getattr(plugin.instance, "selection_descriptor", None)
        if callable(getter):
            raw = getter()
            return PluginSelectionDescriptor(
                plugin_id=plugin.manifest.id,
                namespaces=[str(item) for item in raw.get("namespaces", self._plugin_namespaces(plugin))],
                purpose=str(raw.get("purpose") or plugin.manifest.description or plugin.manifest.name),
                use_when=[str(item) for item in raw.get("use_when", [])],
                avoid_when=[str(item) for item in raw.get("avoid_when", [])],
                example_requests=[str(item) for item in raw.get("example_requests", [])],
                available_use_cases=[str(item) for item in raw.get("available_use_cases", [])],
            )
        return PluginSelectionDescriptor(
            plugin_id=plugin.manifest.id,
            namespaces=self._plugin_namespaces(plugin),
            purpose=plugin.manifest.description or plugin.manifest.name,
            use_when=[],
            avoid_when=[],
            example_requests=[],
            available_use_cases=[],
        )

    @staticmethod
    def _plugin_namespaces(plugin: LoadedPlugin) -> list[str]:
        primary_getter = getattr(plugin.instance, "namespace", None)
        primary = plugin.manifest.id
        if callable(primary_getter):
            primary = str(primary_getter()).strip().lower() or plugin.manifest.id
        getter = getattr(plugin.instance, "namespaces", None)
        if not callable(getter):
            return [primary]
        items = [primary]
        for raw in getter():
            namespace = str(raw).strip().lower()
            if namespace and namespace not in items:
                items.append(namespace)
        return items

    @staticmethod
    def _namespaces_from_text(text: str, active_namespaces: list[str]) -> list[str]:
        lowered = text.lower()
        inferred: list[str] = []
        for namespace in active_namespaces:
            if namespace in lowered and namespace not in inferred:
                inferred.append(namespace)
        if any(token in lowered for token in ["deploy", "rollback", "stream", "release", "health"]) and "streaming" in active_namespaces and "streaming" not in inferred:
            inferred.append("streaming")
        if any(token in lowered for token in ["server", "host", "disk", "cpu", "memory", "porta", "service"]) and "server" in active_namespaces and "server" not in inferred:
            inferred.append("server")
        if any(token in lowered for token in ["dns", "route", "systemd", "journal", "file", "ip ", "ping"]) and "linux" in active_namespaces and "linux" not in inferred:
            inferred.append("linux")
        return inferred

    def _plugin_usage_context_lines(
        self,
        *,
        raw_input: str,
        intent: str,
        relevant_namespaces: list[str],
        chosen: PlanningActionCandidate | None,
        state: AgentState,
    ) -> list[str]:
        lines: list[str] = []
        seen_namespaces: set[str] = set()
        namespaces = list(relevant_namespaces)
        if chosen is not None:
            namespaces = [item for item in namespaces if item != chosen.namespace]
            namespaces.insert(0, chosen.namespace)
        for namespace in namespaces[:2]:
            if namespace in seen_namespaces:
                continue
            seen_namespaces.add(namespace)
            plugin = self._plugin_for_namespace(namespace)
            if plugin is None:
                continue
            getter = getattr(plugin.instance, "usage_context", None)
            if not callable(getter):
                continue
            payload = getter(
                PluginUsageContextRequest(
                    namespace=namespace,
                    intent=intent,
                    raw_input=raw_input,
                    focused_namespaces=list(state.focus.active_namespaces),
                    mode_name=state.focus.mode_name,
                    relevant_namespaces=list(relevant_namespaces),
                    chosen_action_id=chosen.action_id if chosen is not None else None,
                    candidate_action_ids=[str(item.get("action_id")) for item in state.planning.last_candidate_actions if isinstance(item, dict) and item.get("action_id")] if state.planning.last_candidate_actions else [],
                )
            )
            if not payload:
                continue
            if isinstance(payload, str):
                lines.append(f"- {namespace} context: {payload}")
                continue
            if isinstance(payload, dict):
                summary = str(payload.get("summary") or "").strip()
                if summary:
                    lines.append(f"- {namespace} context: {summary}")
                safe_actions = [str(item).strip() for item in list(payload.get("safe_actions") or []) if str(item).strip()]
                guarded_actions = [str(item).strip() for item in list(payload.get("guarded_actions") or []) if str(item).strip()]
                if safe_actions:
                    lines.append(f"- {namespace} safe actions: {', '.join(safe_actions[:4])}")
                if guarded_actions:
                    lines.append(f"- {namespace} guarded actions: {', '.join(guarded_actions[:4])}")
            elif isinstance(payload, list):
                snippets = [str(item).strip() for item in payload if str(item).strip()]
                if snippets:
                    lines.append(f"- {namespace} context: {' | '.join(snippets[:3])}")
        return lines

    def _plugin_for_namespace(self, namespace: str) -> LoadedPlugin | None:
        normalized = namespace.strip().lower()
        for plugin in self.plugin_registry.active_plugins:
            if normalized in self._plugin_namespaces(plugin):
                return plugin
        return None
