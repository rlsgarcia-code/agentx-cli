from __future__ import annotations

import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from threading import Lock
from typing import Any

from playwright.sync_api import Browser, Error, Page, Playwright, Response, TimeoutError, sync_playwright

from agentx_cli.engine.procedural_memory import live_event_preview, normalize_recording_events
from agentx_cli.engine.schemas import RecordingRawEvent


RECORDING_SCRIPT = """
() => {
  if (window.__webCliRecordingInstalled) {
    return;
  }
  window.__webCliRecordingInstalled = true;

  const clean = (value) => (value || "").replace(/\\s+/g, " ").trim().slice(0, 120);
  const describeUrl = (value) => clean(String(value || "").replace(/^https?:\\/\\//, ""));
  const describe = (node) => {
    if (!node) return "";
    const labelText = node.labels && node.labels.length ? clean(node.labels[0].innerText || node.labels[0].textContent) : "";
    return clean(
      node.getAttribute?.("aria-label") ||
      node.getAttribute?.("title") ||
      node.getAttribute?.("placeholder") ||
      node.getAttribute?.("alt") ||
      node.getAttribute?.("name") ||
      node.getAttribute?.("id") ||
      node.getAttribute?.("data-testid") ||
      node.getAttribute?.("data-test") ||
      labelText ||
      node.innerText ||
      node.textContent ||
      node.value ||
      describeUrl(node.getAttribute?.("href")) ||
      node.tagName?.toLowerCase()
    );
  };
  const closestInteractive = (node) => node?.closest?.(
    "a, button, input, textarea, select, summary, label, [role='button'], [role='link'], [role='menuitem'], [tabindex], [onclick], [data-testid], [data-test], [aria-label]"
  );
  let lastKnownUrl = window.location.href;
  let lastScrollY = window.scrollY;
  let lastScrollEventAt = 0;

  const emit = (payload) => {
    if (typeof window.__webCliRecordEvent === "function") {
      window.__webCliRecordEvent(payload).catch(() => {});
    }
  };
  const emitUrlChange = () => {
    const currentUrl = window.location.href;
    if (!currentUrl || currentUrl === "about:blank" || currentUrl === lastKnownUrl) return;
    lastKnownUrl = currentUrl;
    emit({ event_type: "goto", url: currentUrl });
  };

  const originalPushState = history.pushState.bind(history);
  history.pushState = (...args) => {
    const result = originalPushState(...args);
    emitUrlChange();
    return result;
  };

  const originalReplaceState = history.replaceState.bind(history);
  history.replaceState = (...args) => {
    const result = originalReplaceState(...args);
    emitUrlChange();
    return result;
  };

  document.addEventListener("click", (event) => {
    const target = closestInteractive(event.target) || event.target?.closest?.("*");
    const label = describe(target || event.target);
    if (!label) return;
    emit({ event_type: "click", target: label, url: window.location.href });
  }, true);

  document.addEventListener("input", (event) => {
    const target = event.target;
    if (!target || !["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return;
    const label = describe(target);
    if (!label) return;
    emit({
      event_type: "input",
      target: label,
      value: target.value || "",
      input_type: (target.getAttribute("type") || "").toLowerCase(),
      url: window.location.href
    });
  }, true);

  document.addEventListener("keydown", (event) => {
    if (event.repeat) return;
    if (!event.key || ["Shift", "Control", "Meta", "Alt"].includes(event.key)) return;
    emit({ event_type: "press", key: event.key, url: window.location.href });
  }, true);

  document.addEventListener("submit", (event) => {
    const label = describe(event.target);
    emit({ event_type: "submit", target: label || "form", url: window.location.href });
  }, true);

  window.addEventListener("popstate", emitUrlChange, true);
  window.addEventListener("hashchange", emitUrlChange, true);
  window.addEventListener("pageshow", emitUrlChange, true);
  window.addEventListener("scroll", () => {
    const now = Date.now();
    const delta = window.scrollY - lastScrollY;
    if (Math.abs(delta) < 80 || now - lastScrollEventAt < 250) {
      return;
    }
    lastScrollY = window.scrollY;
    lastScrollEventAt = now;
    emit({
      event_type: "scroll",
      direction: delta > 0 ? "down" : "up",
      amount: Math.abs(Math.round(delta)),
      url: window.location.href
    });
  }, true);
}
"""


class BrowserController:
    def __init__(self, headless: bool = False, navigation_timeout_ms: int = 15000) -> None:
        self.headless = headless
        self.navigation_timeout_ms = navigation_timeout_ms
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self._context = None
        self._page: Page | None = None
        self._runtime_home = Path(tempfile.mkdtemp(prefix="agentx-cli-browser-home-"))
        self._recording_active = False
        self._recording_started_at: float | None = None
        self._recording_raw_events: list[RecordingRawEvent] = []
        self._recording_event_callback: Callable[[str], None] | None = None
        self._recording_lock = Lock()
        self._recording_binding_registered = False
        self._context_page_listener_registered = False
        self._observed_pages: set[int] = set()
        self._last_recording_preview: str | None = None

    @property
    def page(self) -> Page | None:
        return self._page

    def set_recording_event_callback(self, callback: Callable[[str], None] | None) -> None:
        with self._recording_lock:
            self._recording_event_callback = callback

    def open_browser(self) -> dict[str, Any]:
        if self._session_is_usable():
            return {
                "success": True,
                "browser_open": True,
                "url": self._page.url if self._page else "about:blank",
                "title": self._safe_page_title(),
                "message": "Browser already open",
            }

        self.close(raise_on_error=False)

        try:
            self._playwright = sync_playwright().start()
            (self._runtime_home / "Library" / "Application Support").mkdir(parents=True, exist_ok=True)
            self._browser = self._playwright.chromium.launch(
                headless=self.headless,
                args=["--disable-crash-reporter", "--disable-crashpad"],
                env={
                    "HOME": str(self._runtime_home),
                    "TMPDIR": str(self._runtime_home),
                },
            )
            self._context = self._browser.new_context()
            self._page = self._context.new_page()
            self._register_recording_bridge()
            self._attach_context_page_listener()
            self._observe_page(self._page)
            self._page.set_default_navigation_timeout(self.navigation_timeout_ms)
            self._page.set_default_timeout(self.navigation_timeout_ms)
            self._page.goto("about:blank", wait_until="load", timeout=self.navigation_timeout_ms)
        except Exception as exc:  # noqa: BLE001
            self.close(raise_on_error=False)
            raise RuntimeError(self._format_launch_error(exc)) from exc

        return {
            "success": True,
            "browser_open": True,
            "url": self._page.url,
            "title": self._safe_page_title(),
            "message": "Browser opened",
        }

    def start_recording(self, on_event: Callable[[str], None] | None = None) -> dict[str, Any]:
        page = self._require_page()
        if self._recording_active:
            raise RuntimeError("Recording já está ativo. Use `@record stop` para encerrar.")

        self._register_recording_bridge()
        self._attach_context_page_listener()
        self._observe_page(page)
        self._install_recording_script(page)

        with self._recording_lock:
            self._recording_active = True
            self._recording_started_at = time.time()
            self._recording_raw_events = []
            self._last_recording_preview = None
            if on_event is not None:
                self._recording_event_callback = on_event

        return {
            "success": True,
            "message": "Recording iniciado",
            "recording_active": True,
            "started_at": self._recording_started_at,
        }

    def stop_recording(self) -> dict[str, Any]:
        if not self._recording_active:
            raise RuntimeError("Nenhum recording ativo. Use `@record start` antes.")

        self._flush_pending_recording_events()

        with self._recording_lock:
            self._recording_active = False
            raw_events = list(self._recording_raw_events)
            started_at = self._recording_started_at
            self._recording_started_at = None
            self._recording_raw_events = []
            self._last_recording_preview = None

        normalized_steps = normalize_recording_events(raw_events)
        duration_seconds = max(0.0, time.time() - started_at) if started_at else 0.0

        return {
            "success": True,
            "message": "Recording finalizado",
            "started_at": started_at,
            "duration_seconds": duration_seconds,
            "raw_events": [event.model_dump(mode="python") for event in raw_events],
            "normalized_steps": [step.model_dump(mode="python") for step in normalized_steps],
            "step_count": len(normalized_steps),
        }

    def goto_url(self, url: str) -> dict[str, Any]:
        page = self._require_page()
        normalized_url = self._normalize_url(url)
        response = self._navigate(page, normalized_url)
        return {
            "success": True,
            "url": page.url,
            "title": self._safe_page_title(),
            "status_code": response.status if response else None,
            "message": "Navigation successful",
        }

    def click(self, target: str) -> dict[str, Any]:
        page = self._require_page()
        locator = self._find_interactive_target(target)
        try:
            locator.click(timeout=5000)
            self._settle_page(page)
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"Click failed for {target}: {exc}") from exc
        return {
            "success": True,
            "target": target,
            "url": page.url,
            "title": self._safe_page_title(),
            "message": "Click successful",
        }

    def type_text(self, target: str, text: str) -> dict[str, Any]:
        page = self._require_page()
        locator = self._find_interactive_target(target, allow_inputs_only=True)
        try:
            locator.fill(text, timeout=5000)
            self._settle_page(page, wait_for_navigation=False)
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"Typing failed for {target}: {exc}") from exc
        return {
            "success": True,
            "target": target,
            "typed_text": text,
            "url": page.url,
            "title": self._safe_page_title(),
            "message": "Text entered",
        }

    def press_key(self, key: str) -> dict[str, Any]:
        page = self._require_page()
        try:
            page.keyboard.press(key)
            self._settle_page(page)
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"Key press failed for {key}: {exc}") from exc
        return {
            "success": True,
            "key": key,
            "url": page.url,
            "title": self._safe_page_title(),
            "message": "Key pressed",
        }

    def scroll(self, direction: str, amount: int | None = None) -> dict[str, Any]:
        page = self._require_page()
        scroll_amount = amount or 800
        normalized_direction = direction.lower()
        if normalized_direction not in {"up", "down"}:
            raise RuntimeError("Scroll direction must be `up` or `down`.")

        delta = scroll_amount if normalized_direction == "down" else -scroll_amount
        try:
            page.mouse.wheel(0, delta)
            page.wait_for_timeout(300)
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"Scroll failed: {exc}") from exc
        return {
            "success": True,
            "direction": normalized_direction,
            "amount": scroll_amount,
            "url": page.url,
            "title": self._safe_page_title(),
            "message": "Scroll executed",
        }

    def extract_page_text(self) -> dict[str, Any]:
        page = self._require_page()
        try:
            text = page.evaluate(
                """
                () => {
                  const root = document.querySelector("main") || document.body;
                  return (root?.innerText || "").replace(/\\n{3,}/g, "\\n\\n").trim();
                }
                """
            )
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"Could not extract page text: {exc}") from exc

        return {
            "success": True,
            "url": page.url,
            "title": self._safe_page_title(),
            "text": text,
            "char_count": len(text),
            "message": "Page text extracted",
        }

    def list_interactive_elements(self) -> dict[str, Any]:
        page = self._require_page()
        try:
            elements = page.evaluate(
                """
                () => {
                  const nodes = Array.from(document.querySelectorAll(
                    "a, button, input, textarea, select, [role='button'], [role='link']"
                  ));
                  return nodes
                    .filter((node) => {
                      const style = window.getComputedStyle(node);
                      const rect = node.getBoundingClientRect();
                      return style.visibility !== "hidden" && style.display !== "none" && rect.width > 0 && rect.height > 0;
                    })
                    .slice(0, 25)
                    .map((node, index) => ({
                      id: `el_${index + 1}`,
                      role: node.getAttribute("role") || node.tagName.toLowerCase(),
                      text: (node.innerText || node.textContent || "").trim().slice(0, 120),
                      aria_label: node.getAttribute("aria-label"),
                      type: ["input", "textarea", "select"].includes(node.tagName.toLowerCase()) ? "input" : "clickable",
                    }));
                }
                """
            )
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"Could not list interactive elements: {exc}") from exc

        return {
            "success": True,
            "url": page.url,
            "title": self._safe_page_title(),
            "elements": elements,
            "message": "Interactive elements listed",
        }

    def get_page_metadata(self) -> dict[str, Any]:
        page = self._require_page()
        return {
            "success": True,
            "url": page.url,
            "title": self._safe_page_title(),
            "message": "Metadata retrieved",
        }

    def go_back(self) -> dict[str, Any]:
        page = self._require_page()
        try:
            response = page.go_back(wait_until="domcontentloaded", timeout=self.navigation_timeout_ms)
            self._settle_page(page)
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"Back navigation failed: {exc}") from exc

        return {
            "success": True,
            "url": page.url,
            "title": self._safe_page_title(),
            "status_code": response.status if response else None,
            "message": "Went back",
        }

    def close(self, raise_on_error: bool = True) -> None:
        close_errors: list[str] = []

        for resource_name, resource in (
            ("page", self._page),
            ("context", self._context),
            ("browser", self._browser),
        ):
            if resource is None:
                continue
            try:
                resource.close()
            except Exception as exc:  # noqa: BLE001
                if not self._is_ignorable_close_error(exc):
                    close_errors.append(f"{resource_name}: {exc}")

        if self._playwright is not None:
            try:
                self._playwright.stop()
            except Exception as exc:  # noqa: BLE001
                if not self._is_ignorable_close_error(exc):
                    close_errors.append(f"playwright: {exc}")

        self._cleanup_handles()

        if close_errors and raise_on_error:
            raise RuntimeError(f"Browser close failed: {'; '.join(close_errors)}")

    def _require_page(self) -> Page:
        if not self._session_is_usable():
            raise RuntimeError("Browser is not open. Run `@open browser` first.")
        return self._page  # type: ignore[return-value]

    def _navigate(self, page: Page, url: str) -> Response | None:
        try:
            response = page.goto(url, wait_until="domcontentloaded", timeout=self.navigation_timeout_ms)
            self._settle_page(page)
            return response
        except TimeoutError:
            try:
                response = page.goto(url, wait_until="commit", timeout=self.navigation_timeout_ms)
                page.wait_for_timeout(1200)
                return response
            except Exception as exc:  # noqa: BLE001
                current_url = page.url
                if current_url and current_url != "about:blank":
                    page.wait_for_timeout(1200)
                    return None
                raise RuntimeError(f"Navigation timed out for {url}: {exc}") from exc
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"Navigation failed for {url}: {exc}") from exc

    def _find_interactive_target(self, target: str, allow_inputs_only: bool = False):
        page = self._require_page()
        normalized = target.strip()
        selectors = [
            page.get_by_role("link", name=normalized),
            page.get_by_role("button", name=normalized),
            page.get_by_label(normalized),
            page.get_by_placeholder(normalized),
            page.get_by_text(normalized, exact=True),
        ]
        if allow_inputs_only:
            selectors = [page.get_by_label(normalized), page.get_by_placeholder(normalized)]

        for locator in selectors:
            try:
                if locator.count() > 0 and locator.first.is_visible():
                    return locator.first
            except Error:
                continue

        css_selector = "input, textarea, select" if allow_inputs_only else "a, button, input, textarea, select, [role='button'], [role='link']"
        fallback = page.locator(css_selector).filter(has_text=normalized)
        try:
            if fallback.count() > 0 and fallback.first.is_visible():
                return fallback.first
        except Error:
            pass
        raise RuntimeError(f"Could not find interactive target: {target}")

    @staticmethod
    def _normalize_url(url: str) -> str:
        cleaned = url.strip()
        if cleaned.startswith(("http://", "https://")):
            return cleaned
        return f"https://{cleaned}"

    def _safe_page_title(self) -> str | None:
        if not self._page:
            return None
        try:
            return self._page.title()
        except Exception:  # noqa: BLE001
            return None

    def _settle_page(self, page: Page, wait_for_navigation: bool = True) -> None:
        if wait_for_navigation:
            for state in ("domcontentloaded", "load"):
                try:
                    page.wait_for_load_state(state, timeout=3000)
                except TimeoutError:
                    continue
                except Exception:  # noqa: BLE001
                    break
        page.wait_for_timeout(300)

    def _session_is_usable(self) -> bool:
        if not self._browser or not self._page or not self._playwright:
            return False
        try:
            if not self._browser.is_connected() or self._page.is_closed():
                return False
        except Exception:  # noqa: BLE001
            return False
        return True

    @staticmethod
    def _is_ignorable_close_error(exc: Exception) -> bool:
        message = str(exc).lower()
        return "connection closed" in message or "target page, context or browser has been closed" in message

    @staticmethod
    def _format_launch_error(exc: Exception) -> str:
        message = str(exc)
        lowered = message.lower()
        if "crashpad" in lowered or "operation not permitted" in lowered or "permission denied" in lowered:
            return (
                "Could not open browser: Chromium failed to launch in the current environment. "
                "Verify that Playwright Chromium is installed and run the CLI in a local session with desktop access."
            )
        return f"Could not open browser: {message}"

    def _cleanup_handles(self) -> None:
        self._browser = None
        self._context = None
        self._page = None
        self._playwright = None
        self._recording_active = False
        self._recording_started_at = None
        self._recording_raw_events = []
        self._recording_event_callback = None
        self._recording_binding_registered = False
        self._context_page_listener_registered = False
        self._observed_pages = set()
        self._last_recording_preview = None

    def _register_recording_bridge(self) -> None:
        if not self._context or self._recording_binding_registered:
            return

        def _handle_browser_event(_: Any, payload: dict[str, Any]) -> None:
            self._append_recording_event(
                RecordingRawEvent(
                    timestamp=time.time(),
                    source="manual",
                    event_type=str(payload.get("event_type") or "click"),
                    data=payload,
                )
            )

        self._context.expose_binding("__webCliRecordEvent", _handle_browser_event)
        self._recording_binding_registered = True

    def _attach_context_page_listener(self) -> None:
        if not self._context or self._context_page_listener_registered:
            return

        def _on_page(page: Page) -> None:
            self._observe_page(page)
            self._page = page
            if self._recording_active:
                self._install_recording_script(page)
                if page.url and page.url != "about:blank":
                    self._append_recording_event(
                        RecordingRawEvent(
                            timestamp=time.time(),
                            source="system",
                            event_type="goto",
                            data={"url": page.url},
                        )
                    )

        self._context.on("page", _on_page)
        self._context_page_listener_registered = True

    def _observe_page(self, page: Page) -> None:
        page_id = id(page)
        if page_id in self._observed_pages:
            return
        self._observed_pages.add(page_id)
        page.set_default_navigation_timeout(self.navigation_timeout_ms)
        page.set_default_timeout(self.navigation_timeout_ms)

        def _record_page_url(source: str) -> None:
            if not self._recording_active:
                return
            self._page = page
            url = page.url
            if not url or url == "about:blank":
                return
            self._append_recording_event(
                RecordingRawEvent(
                    timestamp=time.time(),
                    source=source,
                    event_type="goto",
                    data={"url": url},
                )
            )

        def _on_frame_navigated(frame: Any) -> None:
            if not self._recording_active:
                return
            if getattr(frame, "parent_frame", None) is not None:
                return
            _record_page_url("manual")

        def _on_domcontentloaded() -> None:
            _record_page_url("system")

        def _on_load() -> None:
            _record_page_url("system")

        def _on_close() -> None:
            self._observed_pages.discard(page_id)
            if self._page == page:
                replacement = None
                if self._context is not None:
                    for candidate in self._context.pages:
                        if not candidate.is_closed():
                            replacement = candidate
                            break
                self._page = replacement

        page.on("framenavigated", _on_frame_navigated)
        page.on("domcontentloaded", _on_domcontentloaded)
        page.on("load", _on_load)
        page.on("close", _on_close)

    def _install_recording_script(self, page: Page) -> None:
        if not self._context:
            return
        self._context.add_init_script(RECORDING_SCRIPT)
        try:
            page.evaluate(RECORDING_SCRIPT)
        except Exception:  # noqa: BLE001
            return

    def _flush_pending_recording_events(self) -> None:
        if not self._context or not self._recording_active:
            return
        for _ in range(2):
            for page in list(self._context.pages):
                try:
                    if not page.is_closed():
                        page.wait_for_timeout(150)
                except Exception:  # noqa: BLE001
                    continue

    def _append_recording_event(self, event: RecordingRawEvent) -> None:
        callback: Callable[[str], None] | None = None
        with self._recording_lock:
            if not self._recording_active:
                return
            self._recording_raw_events.append(event)
            callback = self._recording_event_callback

        preview = live_event_preview(event)
        if callback and preview and preview != self._last_recording_preview:
            self._last_recording_preview = preview
            callback(preview)
