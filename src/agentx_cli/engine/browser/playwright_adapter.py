from __future__ import annotations

from collections.abc import Callable
from typing import Any

from agentx_cli.engine.browser.adapter import BrowserAdapter
from agentx_cli.engine.browser_controller import BrowserController


class PlaywrightBrowserAdapter(BrowserAdapter):
    def __init__(self, controller: BrowserController | None = None) -> None:
        self.controller = controller or BrowserController()

    def open_browser(self) -> dict[str, Any]:
        return self.controller.open_browser()

    def goto_url(self, url: str) -> dict[str, Any]:
        return self.controller.goto_url(url)

    def click(self, target: str) -> dict[str, Any]:
        return self.controller.click(target)

    def type_text(self, target: str, text: str) -> dict[str, Any]:
        return self.controller.type_text(target, text)

    def press_key(self, key: str) -> dict[str, Any]:
        return self.controller.press_key(key)

    def scroll(self, direction: str, amount: int | None = None) -> dict[str, Any]:
        if amount is None:
            return self.controller.scroll(direction)
        return self.controller.scroll(direction, amount)

    def extract_page_text(self) -> dict[str, Any]:
        return self.controller.extract_page_text()

    def list_interactive_elements(self) -> dict[str, Any]:
        return self.controller.list_interactive_elements()

    def get_page_metadata(self) -> dict[str, Any]:
        return self.controller.get_page_metadata()

    def go_back(self) -> dict[str, Any]:
        return self.controller.go_back()

    def start_recording(self, on_event: Callable[[str], None] | None = None) -> dict[str, Any]:
        return self.controller.start_recording(on_event)

    def stop_recording(self) -> dict[str, Any]:
        return self.controller.stop_recording()

    def set_recording_event_callback(self, callback: Callable[[str], None] | None) -> None:
        self.controller.set_recording_event_callback(callback)

    def close(self, raise_on_error: bool = True) -> None:
        self.controller.close(raise_on_error=raise_on_error)
