from __future__ import annotations

import os
import subprocess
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


@dataclass
class CoreShellPlugin:
    id: str = "core_shell"
    name: str = "Core Shell Plugin"
    version: str = "0.1.0"
    max_output_chars: int = 4000

    def namespace(self) -> str:
        return "shell"

    def focus_commands(self) -> list[str]:
        return ["pwd", "cd", "ls", "cat", "view", "ps", "docker-ps"]

    def configure(self, config: PluginConfig) -> None:
        self.max_output_chars = int(config.values.get("max_output_chars", self.max_output_chars))

    def strategy_targets(self) -> list[str]:
        return ["agentx"]

    def prompt_suggestions(self) -> list[str]:
        return [
            "liste arquivos do diretório atual",
            "mostre os processos ativos",
            "mostre containers docker em execução",
        ]

    def prompt_tips(self) -> dict[str, str]:
        return {
            "@shell.ls": "Lista arquivos do diretório atual ou de um caminho específico.",
            "@shell.view": "Visualiza conteúdo em modo somente leitura; usa nano -v quando solicitado.",
        }

    def help_sections(self) -> list[str]:
        return [
            "@shell.pwd: mostra o diretório atual.",
            "@shell.ls [path]: lista arquivos e pastas.",
            "@shell.cd <path>: navega entre diretórios sem escrever.",
            "@shell.cat <file>: mostra conteúdo de arquivo.",
            "@shell.view <file>: abre visualização read-only com nano -v.",
            "@shell.ps: lista processos.",
            "@shell.docker-ps: lista containers Docker.",
        ]

    def context_blocks(self) -> list[str]:
        return [
            "O plugin core_shell oferece inspeção local somente leitura para arquivos, processos e Docker.",
        ]

    def tool_specs(self) -> list[PluginToolSpec]:
        return [
            PluginToolSpec(name="core_shell.ls", description="Lista arquivos locais.", input_schema={}),
            PluginToolSpec(name="core_shell.cat", description="Lê conteúdo de arquivo local.", input_schema={}),
            PluginToolSpec(name="core_shell.ps", description="Lista processos ativos.", input_schema={}),
            PluginToolSpec(name="core_shell.docker_ps", description="Lista containers Docker.", input_schema={}),
        ]

    def command_specs(self) -> list[PluginCommandSpec]:
        return [
            PluginCommandSpec(name="@shell.pwd", description="Mostra diretório atual."),
            PluginCommandSpec(name="@shell.ls", description="Lista arquivos."),
            PluginCommandSpec(name="@shell.cd", description="Muda diretório de trabalho."),
            PluginCommandSpec(name="@shell.cat", description="Lê arquivo local."),
            PluginCommandSpec(name="@shell.view", description="Abre nano em modo readonly."),
            PluginCommandSpec(name="@shell.ps", description="Lista processos."),
            PluginCommandSpec(name="@shell.docker-ps", description="Lista containers Docker."),
        ]

    def healthcheck(self) -> PluginHealthStatus:
        return PluginHealthStatus(status="ok", summary="core_shell ready")

    def execute_command(self, request: PluginExecutionRequest, runtime: object) -> PluginRenderResult:
        args = request.args
        if not args:
            return PluginRenderResult(status="error", title="Missing Command", body="Expected a core_shell subcommand.")
        subcommand = args[0]
        command_args = args[1:]
        cwd = Path(getattr(runtime, "working_directory"))

        if subcommand == "pwd":
            return PluginRenderResult(status="ok", title="Working Directory", body=str(cwd))
        if subcommand == "cd":
            return self._cd(command_args, runtime)
        if subcommand == "ls":
            return self._ls(command_args, cwd)
        if subcommand == "cat":
            return self._cat(command_args, cwd)
        if subcommand == "view":
            return self._view(command_args, cwd)
        if subcommand == "ps":
            return self._run(["ps", "aux"], cwd, "Process List")
        if subcommand == "docker-ps":
            return self._run(["docker", "ps"], cwd, "Docker Containers")

        return PluginRenderResult(
            status="error",
            title="Unknown core_shell Command",
            body=f"Unsupported subcommand: {subcommand}",
        )

    def _cd(self, command_args: list[str], runtime: object) -> PluginRenderResult:
        if not command_args:
            return PluginRenderResult(status="error", title="Missing Path", body="Usage: @core_shell cd <path>")
        current = Path(getattr(runtime, "working_directory"))
        target = self._resolve_path(command_args[0], current)
        if not target.exists():
            return PluginRenderResult(status="error", title="Path Not Found", body=str(target))
        if not target.is_dir():
            return PluginRenderResult(status="error", title="Not a Directory", body=str(target))
        setattr(runtime, "working_directory", target)
        return PluginRenderResult(status="ok", title="Directory Changed", body=str(target))

    def _ls(self, command_args: list[str], cwd: Path) -> PluginRenderResult:
        target = self._resolve_path(command_args[0], cwd) if command_args else cwd
        if not target.exists():
            return PluginRenderResult(status="error", title="Path Not Found", body=str(target))
        if not target.is_dir():
            return PluginRenderResult(status="error", title="Not a Directory", body=str(target))
        entries = sorted(child.name + ("/" if child.is_dir() else "") for child in target.iterdir())
        return PluginRenderResult(
            status="ok",
            title="Directory Listing",
            body="\n".join(entries[:200]) or "(empty)",
            data={"path": str(target), "entries": len(entries)},
        )

    def _cat(self, command_args: list[str], cwd: Path) -> PluginRenderResult:
        if not command_args:
            return PluginRenderResult(status="error", title="Missing File", body="Usage: @core_shell cat <file>")
        target = self._resolve_path(command_args[0], cwd)
        if not target.exists():
            return PluginRenderResult(status="error", title="Path Not Found", body=str(target))
        if target.is_dir():
            return PluginRenderResult(status="error", title="Expected File", body=str(target))
        content = target.read_text(errors="replace")
        return PluginRenderResult(
            status="ok",
            title="File Content",
            body=content[: self.max_output_chars],
            data={"path": str(target)},
        )

    def _view(self, command_args: list[str], cwd: Path) -> PluginRenderResult:
        if not command_args:
            return PluginRenderResult(status="error", title="Missing File", body="Usage: @core_shell view <file>")
        target = self._resolve_path(command_args[0], cwd)
        if not target.exists() or target.is_dir():
            return PluginRenderResult(status="error", title="Invalid File", body=str(target))
        result = subprocess.run(["nano", "-v", str(target)], cwd=str(cwd))
        if result.returncode != 0:
            return PluginRenderResult(
                status="error",
                title="Viewer Failed",
                body=f"nano -v exited with code {result.returncode}",
            )
        return PluginRenderResult(status="ok", title="Viewer Closed", body=str(target))

    def _run(self, argv: list[str], cwd: Path, title: str) -> PluginRenderResult:
        try:
            result = subprocess.run(argv, cwd=str(cwd), capture_output=True, text=True, check=False)
        except FileNotFoundError:
            return PluginRenderResult(status="error", title=f"{title} Unavailable", body=f"Command not found: {argv[0]}")
        output = (result.stdout or result.stderr or "").strip()
        if not output:
            output = "(no output)"
        status = "ok" if result.returncode == 0 else "error"
        return PluginRenderResult(
            status=status,
            title=title,
            body=output[: self.max_output_chars],
            data={"exit_code": result.returncode, "command": argv},
        )

    def _resolve_path(self, raw_path: str, cwd: Path) -> Path:
        expanded = Path(os.path.expanduser(raw_path))
        if expanded.is_absolute():
            return expanded.resolve()
        return (cwd / expanded).resolve()


def build_plugin() -> CoreShellPlugin:
    return CoreShellPlugin()
