from __future__ import annotations

import re
from typing import Any

from agentx_cli.engine.schemas import ProceduralStep, RecordingRawEvent

GENERIC_CLICK_TARGETS = {
    "body",
    "html",
    "main",
    "section",
    "article",
    "header",
    "footer",
    "nav",
    "div",
    "span",
    "p",
    "svg",
    "path",
    "img",
}


def normalize_recording_events(events: list[RecordingRawEvent]) -> list[ProceduralStep]:
    normalized: list[ProceduralStep] = []

    for event in events:
        step = _event_to_step(event)
        if step is None:
            continue

        if step.action == "goto_url":
            if normalized and normalized[-1].action == "goto_url" and normalized[-1].args.get("url") == step.args.get("url"):
                continue
            normalized.append(step)
            continue

        if (
            step.action == "type_text"
            and normalized
            and normalized[-1].action == "type_text"
            and normalized[-1].args.get("target") == step.args.get("target")
        ):
            normalized[-1] = step
            continue

        if (
            step.action == "scroll"
            and normalized
            and normalized[-1].action == "scroll"
            and normalized[-1].args.get("direction") == step.args.get("direction")
        ):
            previous_amount = int(normalized[-1].args.get("amount") or 0)
            current_amount = int(step.args.get("amount") or 0)
            normalized[-1] = ProceduralStep(
                action="scroll",
                args={
                    "direction": step.args.get("direction"),
                    "amount": previous_amount + current_amount,
                },
            )
            continue

        if normalized and normalized[-1].action == step.action and normalized[-1].args == step.args:
            continue

        normalized.append(step)

    return normalized


def preview_step(step: ProceduralStep) -> str:
    if step.action == "goto_url":
        return f'[record] goto {step.args.get("url", "")}'
    if step.action == "click":
        return f'[record] click "{step.args.get("target", "")}"'
    if step.action == "type_text":
        return f'[record] type into "{step.args.get("target", "")}"'
    if step.action == "press_key":
        return f'[record] press "{step.args.get("key", "")}"'
    if step.action == "scroll":
        return f'[record] scroll {step.args.get("direction", "")} {step.args.get("amount", "")}'
    return f"[record] {step.action}"


def preview_steps(steps: list[ProceduralStep], limit: int = 8) -> list[str]:
    previews = [preview_step(step) for step in steps[:limit]]
    remaining = len(steps) - len(previews)
    if remaining > 0:
        previews.append(f"... e mais {remaining} passo(s)")
    return previews


def live_event_preview(event: RecordingRawEvent) -> str | None:
    step = _event_to_step(event)
    if step is None:
        return None
    return preview_step(step)


def _event_to_step(event: RecordingRawEvent) -> ProceduralStep | None:
    data = event.data

    if event.event_type == "goto":
        url = str(data.get("url") or "").strip()
        if not url:
            return None
        return ProceduralStep(action="goto_url", args={"url": url})

    if event.event_type == "click":
        target = _clean_target(data.get("target"))
        if not target or is_generic_click_target(target):
            return None
        return ProceduralStep(action="click", args={"target": target})

    if event.event_type == "input":
        target = _clean_target(data.get("target"))
        if not target:
            return None
        text = str(data.get("value") or "")
        input_type = str(data.get("input_type") or "").lower()
        if input_type == "password":
            text = "{{PASSWORD}}"
        return ProceduralStep(action="type_text", args={"target": target, "text": text})

    if event.event_type == "press":
        key = str(data.get("key") or "").strip()
        if not key or key in {"Shift", "Control", "Meta", "Alt"}:
            return None
        return ProceduralStep(action="press_key", args={"key": key})

    if event.event_type == "scroll":
        direction = str(data.get("direction") or "").strip().lower()
        if direction not in {"up", "down"}:
            return None
        amount = int(data.get("amount") or 0)
        if amount <= 0:
            return None
        return ProceduralStep(action="scroll", args={"direction": direction, "amount": amount})

    return None


def _clean_target(value: Any) -> str:
    target = str(value or "").strip()
    target = re.sub(r"\s+", " ", target)
    return target[:120]


def is_generic_click_target(value: str | None) -> bool:
    target = _clean_target(value).lower()
    if not target:
        return True
    if target in GENERIC_CLICK_TARGETS:
        return True
    if re.fullmatch(r"[a-z]{1,12}", target) and target in GENERIC_CLICK_TARGETS:
        return True
    return False
