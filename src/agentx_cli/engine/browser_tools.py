from __future__ import annotations

from collections.abc import Callable
from typing import Any

from agentx_cli.engine.browser.adapter import BrowserAdapter


class BrowserTools:
    def __init__(self, adapter: BrowserAdapter) -> None:
        self.adapter = adapter
        self._tools: dict[str, Callable[..., dict[str, Any]]] = {
            "open_browser": self.adapter.open_browser,
            "goto_url": self.adapter.goto_url,
            "click": self.adapter.click,
            "type_text": self.adapter.type_text,
            "press_key": self.adapter.press_key,
            "scroll": self.adapter.scroll,
            "extract_page_text": self.adapter.extract_page_text,
            "list_interactive_elements": self.adapter.list_interactive_elements,
            "get_page_metadata": self.adapter.get_page_metadata,
            "go_back": self.adapter.go_back,
        }

    def execute(self, tool_name: str, **kwargs: Any) -> dict[str, Any]:
        tool = self._tools.get(tool_name)
        if not tool:
            return {
                "success": False,
                "message": f"Unknown tool: {tool_name}",
            }

        try:
            result = tool(**kwargs)
        except Exception as exc:  # noqa: BLE001
            return {
                "success": False,
                "message": str(exc),
            }

        if "success" not in result:
            result["success"] = True
        if "message" not in result:
            result["message"] = f"{tool_name} executed"
        return result
