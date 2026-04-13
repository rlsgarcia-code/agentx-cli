from __future__ import annotations

import importlib.util
import re
import shlex
import sys
from dataclasses import dataclass
from pathlib import Path

from agentx_plugin_sdk.models import (
    PluginCommandSpec,
    PluginConfig,
    PluginExecutionRequest,
    PluginHealthStatus,
    PluginRenderResult,
    PluginToolSpec,
)

_CLIENT_SPEC = importlib.util.spec_from_file_location(
    "agentx_cli_diffusion_client",
    Path(__file__).with_name("client.py"),
)
if _CLIENT_SPEC is None or _CLIENT_SPEC.loader is None:
    raise RuntimeError("Could not load diffusion client module.")
_CLIENT_MODULE = importlib.util.module_from_spec(_CLIENT_SPEC)
sys.modules["agentx_cli_diffusion_client"] = _CLIENT_MODULE
_CLIENT_SPEC.loader.exec_module(_CLIENT_MODULE)
UnifiedDiffusionClient = _CLIENT_MODULE.UnifiedDiffusionClient
UnifiedDiffusionClientError = _CLIENT_MODULE.UnifiedDiffusionClientError


@dataclass
class DiffusionPlugin:
    id: str = "diffusion"
    name: str = "Diffusion Plugin"
    version: str = "0.1.0"
    base_url: str = "http://127.0.0.1:8000"
    timeout_seconds: float = 120.0
    output_dir: str = "./outputs/diffusion"

    def namespace(self) -> str:
        return "diffusion"

    def focus_commands(self) -> list[str]:
        return ["help", "health", "models", "generate"]

    def configure(self, config: PluginConfig) -> None:
        self.base_url = str(config.values.get("base_url", self.base_url))
        self.timeout_seconds = float(config.values.get("timeout_seconds", self.timeout_seconds))
        self.output_dir = str(config.values.get("output_dir", self.output_dir))

    def strategy_targets(self) -> list[str]:
        return ["agentx"]

    def prompt_suggestions(self) -> list[str]:
        return [
            "@diffusion.health",
            "@diffusion.models",
            '@diffusion.generate --model flux.1-dev --prompt "cinematic panda"',
            "liste os modelos de difusão disponíveis",
            "gere imagem de um panda",
        ]

    def prompt_tips(self) -> dict[str, str]:
        return {
            "@diffusion.health": "Checa a API local do unified_diffusion.",
            "@diffusion.models": "Lista modelos disponíveis na API.",
            "@diffusion.generate": "Gera uma imagem pela API HTTP.",
        }

    def help_sections(self) -> list[str]:
        return [
            "@diffusion.health: checa a disponibilidade da API.",
            "@diffusion.models: lista ids de modelo disponíveis.",
            '@diffusion.generate --model <id> --prompt "..." [--output <path>]: gera uma imagem.',
            '@diffusion.verify-file --path <file> [--sha256 <hash>]: verifica um .safetensors local.',
            "@diffusion.register-local ...: registra um modelo local via API.",
        ]

    def context_blocks(self) -> list[str]:
        return [
            "O plugin diffusion conecta o agentx-cli a uma API HTTP local do unified_diffusion.",
        ]

    def tool_specs(self) -> list[PluginToolSpec]:
        return [
            PluginToolSpec(name="diffusion.health", description="Checa a API unified_diffusion.", input_schema={}),
            PluginToolSpec(name="diffusion.models", description="Lista modelos disponíveis.", input_schema={}),
            PluginToolSpec(name="diffusion.generate", description="Gera imagem via API.", input_schema={}),
        ]

    def command_specs(self) -> list[PluginCommandSpec]:
        return [
            PluginCommandSpec(name="@diffusion.health", description="Checa a API unified_diffusion."),
            PluginCommandSpec(name="@diffusion.models", description="Lista modelos disponíveis."),
            PluginCommandSpec(name="@diffusion.generate", description="Gera imagem via API."),
            PluginCommandSpec(name="@diffusion.verify-file", description="Verifica um modelo local."),
            PluginCommandSpec(name="@diffusion.register-local", description="Registra um modelo local."),
        ]

    def healthcheck(self) -> PluginHealthStatus:
        try:
            payload = self._client().health()
        except UnifiedDiffusionClientError as exc:
            return PluginHealthStatus(
                status="degraded",
                summary=str(exc),
                data={"base_url": self.base_url},
            )
        return PluginHealthStatus(
            status=str(payload.get("status", "ok")),
            summary=f"unified_diffusion API reachable at {self.base_url}",
            data=payload,
        )

    def execute_command(self, request: PluginExecutionRequest, runtime: object) -> PluginRenderResult:
        if not request.args:
            return PluginRenderResult(status="error", title="Missing Command", body="Expected a diffusion subcommand.")

        subcommand = request.args[0]
        command_args = request.args[1:]
        try:
            if subcommand == "health":
                health = self.healthcheck()
                return PluginRenderResult(
                    status=health.status,
                    title="Diffusion Health",
                    body=health.summary,
                    data=health.data,
                )
            if subcommand == "models":
                payload = self._client().list_models()
                models = payload.get("models", [])
                body = "\n".join(models) if models else "(no models)"
                return PluginRenderResult(
                    status="ok",
                    title="Diffusion Models",
                    body=body,
                    data={"count": len(models)},
                )
            if subcommand == "generate":
                payload = self._parse_generate_args(command_args)
                response = self._client().generate(payload)
                return PluginRenderResult(
                    status="ok",
                    title="Image Generated",
                    body=f"Generated {response.get('model', '(unknown model)')} -> {response.get('out', '(no output)')}",
                    data=response,
                )
            if subcommand == "verify-file":
                payload = self._parse_key_value_args(command_args)
                response = self._client().verify_file(payload)
                return PluginRenderResult(
                    status="ok",
                    title="File Verified",
                    body=f"{response.get('file_name', '(unknown file)')} sha256={response.get('sha256', '')}",
                    data=response,
                )
            if subcommand == "register-local":
                payload = self._parse_key_value_args(command_args)
                response = self._client().register_local(payload)
                return PluginRenderResult(
                    status="ok",
                    title="Local Model Registered",
                    body=f"{response.get('canonical_id', '(unknown model)')} -> {response.get('moved_to', '(unknown path)')}",
                    data=response,
                )
        except UnifiedDiffusionClientError as exc:
            return PluginRenderResult(status="error", title="Diffusion API Error", body=str(exc))
        except ValueError as exc:
            return PluginRenderResult(status="error", title="Invalid Diffusion Command", body=str(exc))

        return PluginRenderResult(
            status="error",
            title="Unknown diffusion Command",
            body=subcommand,
        )

    def handle_natural_language(self, text: str, runtime: object) -> PluginRenderResult | None:
        lowered = text.lower().strip()

        if self._is_model_listing_request(lowered):
            try:
                payload = self._client().list_models()
            except UnifiedDiffusionClientError as exc:
                return PluginRenderResult(status="error", title="Diffusion API Error", body=str(exc))
            models = payload.get("models", [])
            body = "\n".join(models) if models else "(no models)"
            return PluginRenderResult(
                status="ok",
                title="Diffusion Models",
                body=body,
                data={"count": len(models)},
            )

        prompt = self._extract_generation_prompt(text)
        if prompt is None:
            return None

        model = self._infer_model(lowered)
        payload = {
            "model": model,
            "prompt": prompt,
            "output_path": str(Path(self.output_dir).expanduser() / "out.png"),
        }
        try:
            response = self._client().generate(payload)
        except UnifiedDiffusionClientError as exc:
            return PluginRenderResult(status="error", title="Diffusion API Error", body=str(exc))
        return PluginRenderResult(
            status="ok",
            title="Image Generated",
            body=f"Generated {response.get('model', '(unknown model)')} -> {response.get('out', '(no output)')}",
            data=response,
        )

    def _client(self) -> UnifiedDiffusionClient:
        return UnifiedDiffusionClient(
            base_url=self.base_url,
            timeout_seconds=self.timeout_seconds,
        )

    def _parse_generate_args(self, args: list[str]) -> dict[str, object]:
        parsed = self._parse_key_value_args(args)
        if "model" not in parsed:
            raise ValueError("Use `@diffusion generate --model <id> --prompt \"...\"`.")
        if "prompt" not in parsed:
            raise ValueError("`--prompt` is required for `@diffusion generate`.")

        output_path = parsed.get("output")
        if output_path is not None:
            parsed["output_path"] = str(Path(str(output_path)).expanduser())
            del parsed["output"]
        elif "output_path" not in parsed:
            parsed["output_path"] = str(Path(self.output_dir).expanduser() / "out.png")

        for int_key in ("width", "height", "steps", "seed"):
            if int_key in parsed and parsed[int_key] is not None:
                parsed[int_key] = int(str(parsed[int_key]))
        if "guidance_scale" in parsed and parsed["guidance_scale"] is not None:
            parsed["guidance_scale"] = float(str(parsed["guidance_scale"]))
        return parsed

    def _parse_key_value_args(self, args: list[str]) -> dict[str, object]:
        parsed: dict[str, object] = {}
        index = 0
        while index < len(args):
            token = args[index]
            if not token.startswith("--"):
                raise ValueError(f"Unexpected token: {token}")
            key = token[2:].replace("-", "_")
            if index + 1 >= len(args):
                raise ValueError(f"Missing value for {token}")
            parsed[key] = args[index + 1]
            index += 2
        return parsed

    def _is_model_listing_request(self, lowered: str) -> bool:
        triggers = (
            "liste os modelos",
            "listar modelos",
            "quais modelos",
            "available diffusion models",
            "list diffusion models",
        )
        return any(trigger in lowered for trigger in triggers)

    def _extract_generation_prompt(self, text: str) -> str | None:
        patterns = [
            r"gere(?:\s+uma)?\s+imagem(?: de| com)?\s+(.+)$",
            r"crie(?:\s+uma)?\s+imagem(?: de| com)?\s+(.+)$",
            r"generate(?:\s+an)?\s+image(?: of| with)?\s+(.+)$",
        ]
        for pattern in patterns:
            match = re.search(pattern, text, flags=re.IGNORECASE)
            if match:
                prompt = match.group(1).strip().strip(".")
                if prompt:
                    return prompt
        return None

    def _infer_model(self, lowered: str) -> str:
        for model in ("flux.1-dev", "sdxl.base", "sd3.medium"):
            if model in lowered:
                return model
        return "sdxl.base"


def build_plugin() -> DiffusionPlugin:
    return DiffusionPlugin()
