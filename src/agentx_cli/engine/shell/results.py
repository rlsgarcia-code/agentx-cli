from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


@dataclass(frozen=True)
class StatusResult:
    level: Literal["info", "success", "warning", "error"]
    message: str


@dataclass(frozen=True)
class PageSummaryResult:
    prefix: str
    title: str
    url: str


@dataclass(frozen=True)
class TextBlockResult:
    text: str


@dataclass(frozen=True)
class SectionedListResult:
    heading: str
    items: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class MultiBlockResult:
    blocks: list["RenderResult"] = field(default_factory=list)


RenderResult = str | StatusResult | PageSummaryResult | TextBlockResult | SectionedListResult | MultiBlockResult
