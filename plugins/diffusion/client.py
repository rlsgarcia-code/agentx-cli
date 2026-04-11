from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from urllib import error, request


class UnifiedDiffusionClientError(RuntimeError):
    """Raised when the unified_diffusion API cannot satisfy a request."""


@dataclass
class UnifiedDiffusionClient:
    base_url: str
    timeout_seconds: float = 120.0

    def health(self) -> dict[str, Any]:
        return self._get("/health")

    def list_models(self) -> dict[str, Any]:
        return self._get("/models")

    def generate(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._post("/generate", payload)

    def verify_file(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._post("/verify-file", payload)

    def register_local(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._post("/register-local", payload)

    def _get(self, path: str) -> dict[str, Any]:
        req = request.Request(self._url(path), method="GET")
        return self._send(req)

    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        req = request.Request(
            self._url(path),
            data=body,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        return self._send(req)

    def _send(self, req: request.Request) -> dict[str, Any]:
        try:
            with request.urlopen(req, timeout=self.timeout_seconds) as resp:
                raw = resp.read().decode("utf-8")
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise UnifiedDiffusionClientError(
                f"HTTP {exc.code} from unified_diffusion API: {detail}"
            ) from exc
        except error.URLError as exc:
            raise UnifiedDiffusionClientError(
                f"Could not reach unified_diffusion API at {req.full_url}: {exc.reason}"
            ) from exc

        if not raw.strip():
            return {}
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise UnifiedDiffusionClientError(
                f"Invalid JSON from unified_diffusion API at {req.full_url}"
            ) from exc
        if not isinstance(payload, dict):
            raise UnifiedDiffusionClientError(
                f"Expected JSON object from unified_diffusion API at {req.full_url}"
            )
        return payload

    def _url(self, path: str) -> str:
        base = self.base_url.rstrip("/")
        return f"{base}{path}"
