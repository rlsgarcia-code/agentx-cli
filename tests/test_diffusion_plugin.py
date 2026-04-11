from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from agentx_plugin_sdk.loader import PluginLoader


class _DiffusionHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/health":
            self._json(200, {"status": "ok"})
            return
        if self.path == "/models":
            self._json(200, {"models": ["sdxl.base", "flux.1-dev"]})
            return
        self._json(404, {"detail": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8")
        payload = json.loads(raw or "{}")
        if self.path == "/generate":
            self._json(
                200,
                {
                    "out": payload.get("output_path", "/tmp/out.png"),
                    "model": f"{payload.get('model', 'unknown')}@main",
                    "provider": "diffusers",
                    "cache_path": "/tmp/cache/model",
                },
            )
            return
        if self.path == "/verify-file":
            self._json(
                200,
                {
                    "path": payload.get("path", ""),
                    "file_name": Path(payload.get("path", "")).name,
                    "file_size_bytes": "123",
                    "sha256": payload.get("sha256", "abc"),
                    "sha256_verified": "true",
                },
            )
            return
        if self.path == "/register-local":
            self._json(
                200,
                {
                    "canonical_id": payload.get("canonical_id", "local.test"),
                    "provider": payload.get("provider", "diffusers"),
                    "pipeline_type": payload.get("pipeline_type", "stable-diffusion-xl"),
                    "moved_to": "/tmp/model.safetensors",
                    "registry_path": payload.get("registry_path", "/tmp/custom-models.json"),
                    "sample_command": "sample",
                    "sha256_verified": "true",
                    "sha256_actual": "abc",
                },
            )
            return
        self._json(404, {"detail": "not found"})

    def log_message(self, format: str, *args: object) -> None:  # noqa: A003
        return

    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _start_server() -> tuple[ThreadingHTTPServer, str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _DiffusionHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    return server, f"http://{host}:{port}"


def test_diffusion_plugin_health_and_models() -> None:
    server, base_url = _start_server()
    try:
        project_root = Path(__file__).resolve().parents[1]
        loader = PluginLoader(plugin_root=project_root / "plugins")
        registry = loader.load(
            enabled_plugin_ids=["diffusion"],
            plugin_configs={"diffusion": {"base_url": base_url, "output_dir": "/tmp/agentx-tests"}},
        )
        plugin = next(item.instance for item in registry.active_plugins if item.manifest.id == "diffusion")

        health = plugin.healthcheck()
        assert health.status == "ok"

        models_result = plugin.execute_command(
            type("Req", (), {"args": ["models"]})(),
            runtime=None,
        )
        assert models_result.status == "ok"
        assert "sdxl.base" in models_result.body
    finally:
        server.shutdown()


def test_diffusion_plugin_generate_uses_http_api() -> None:
    server, base_url = _start_server()
    try:
        project_root = Path(__file__).resolve().parents[1]
        loader = PluginLoader(plugin_root=project_root / "plugins")
        registry = loader.load(
            enabled_plugin_ids=["diffusion"],
            plugin_configs={"diffusion": {"base_url": base_url, "output_dir": "/tmp/agentx-tests"}},
        )
        plugin = next(item.instance for item in registry.active_plugins if item.manifest.id == "diffusion")

        result = plugin.execute_command(
            type(
                "Req",
                (),
                {
                    "args": [
                        "generate",
                        "--model",
                        "flux.1-dev",
                        "--prompt",
                        "cinematic robot",
                        "--output",
                        "/tmp/generated.png",
                    ]
                },
            )(),
            runtime=None,
        )
        assert result.status == "ok"
        assert "flux.1-dev@main" in result.body
        assert result.data["out"] == "/tmp/generated.png"
    finally:
        server.shutdown()
