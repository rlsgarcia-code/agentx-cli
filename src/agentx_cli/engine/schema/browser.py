from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class InteractiveElement(BaseModel):
    id: str
    role: str | None = None
    text: str | None = None
    aria_label: str | None = None
    type: str


class SearchResult(BaseModel):
    title: str
    url: str
    snippet: str | None = None


class ToolResult(BaseModel):
    success: bool
    message: str


class BrowserState(BaseModel):
    browser_open: bool = False
    current_url: str | None = None
    current_title: str | None = None
    last_page_text: str | None = None
    last_interactive_elements: list[InteractiveElement] = Field(default_factory=list)
    last_action: str | None = None
    last_observation: dict[str, Any] | None = None


class BrowserSearchResults(ToolResult):
    query: str
    results: list[SearchResult] = Field(default_factory=list)


class PageMetadata(ToolResult):
    url: str | None = None
    title: str | None = None
    status_code: int | None = None


class PageTextResult(ToolResult):
    url: str | None = None
    title: str | None = None
    text: str | None = None
    char_count: int = 0


class InteractiveElementsResult(ToolResult):
    url: str | None = None
    elements: list[InteractiveElement] = Field(default_factory=list)

