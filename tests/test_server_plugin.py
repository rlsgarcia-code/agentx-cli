from __future__ import annotations

import subprocess
from pathlib import Path

from agentx_cli.engine.schemas import AgentState
from agentx_plugin_sdk.loader import PluginLoader
from agentx_plugin_sdk.models import PluginExecutionRequest


def _load_server_plugin():
    project_root = Path(__file__).resolve().parents[1]
    loader = PluginLoader(plugin_root=project_root / "plugins")
    registry = loader.load(enabled_plugin_ids=["server"])
    return next(plugin.instance for plugin in registry.active_plugins if plugin.manifest.id == "server")


def test_server_plugin_routes_streaming_alias_to_systemctl_script() -> None:
    plugin = _load_server_plugin()
    captured: dict[str, object] = {}

    def fake_run_script(script_name: str, args: list[str]):
        captured["script_name"] = script_name
        captured["args"] = args
        return subprocess.CompletedProcess(args=["bash"], returncode=0, stdout="ok", stderr="")

    setattr(plugin, "_run_script", fake_run_script)
    result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@streaming.logs --lines 20",
            command_name="@server",
            args=["logs", "--lines", "20"],
            namespace="streaming",
        ),
        runtime=None,
    )

    assert result.status == "ok"
    assert result.title == "Streaming Logs"
    assert captured["script_name"] == "server_systemctl.sh"
    assert captured["args"] == ["--lines", "20", "logs", "robflix"]


def test_server_plugin_handles_container_natural_language_when_focused() -> None:
    plugin = _load_server_plugin()
    captured: dict[str, object] = {}

    def fake_run_script(script_name: str, args: list[str]):
        captured["script_name"] = script_name
        captured["args"] = args
        return subprocess.CompletedProcess(args=["bash"], returncode=0, stdout="compose", stderr="")

    setattr(plugin, "_run_script", fake_run_script)
    runtime = type("Runtime", (), {"state": AgentState()})()
    runtime.state.focus.active_namespaces = ["server"]

    result = plugin.handle_natural_language("liste os containers atualmente rodando", runtime)

    assert result is not None
    assert result.status == "ok"
    assert result.title == "Streaming Compose"
    assert captured["script_name"] == "server_streaming_compose_ps.sh"
    assert captured["args"] == []


def test_server_plugin_routes_nested_streaming_command_to_diagnose_script() -> None:
    plugin = _load_server_plugin()
    captured: dict[str, object] = {}

    def fake_run_script(script_name: str, args: list[str]):
        captured["script_name"] = script_name
        captured["args"] = args
        return subprocess.CompletedProcess(args=["bash"], returncode=0, stdout="diagnose", stderr="")

    setattr(plugin, "_run_script", fake_run_script)
    result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@server.streaming.diagnose --host 10.10.10.2 --lines 50",
            command_name="@server",
            args=["streaming.diagnose", "--host", "10.10.10.2", "--lines", "50"],
            namespace="server",
        ),
        runtime=None,
    )

    assert result.status == "ok"
    assert result.title == "Streaming Diagnose"
    assert captured["script_name"] == "server_streaming_diag.sh"
    assert captured["args"] == ["--host", "10.10.10.2", "--lines", "50"]


def test_server_plugin_routes_host_summary_script() -> None:
    plugin = _load_server_plugin()
    captured: dict[str, object] = {}

    def fake_run_script(script_name: str, args: list[str]):
        captured["script_name"] = script_name
        captured["args"] = args
        return subprocess.CompletedProcess(args=["bash"], returncode=0, stdout="host", stderr="")

    setattr(plugin, "_run_script", fake_run_script)
    result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@server.host.summary --host 192.168.0.110",
            command_name="@server",
            args=["host.summary", "--host", "192.168.0.110"],
            namespace="server",
        ),
        runtime=None,
    )

    assert result.status == "ok"
    assert result.title == "Host Summary"
    assert captured["script_name"] == "server_host_summary.sh"
    assert captured["args"] == ["--host", "192.168.0.110"]


def test_server_plugin_routes_proc_top_script() -> None:
    plugin = _load_server_plugin()
    captured: dict[str, object] = {}

    def fake_run_script(script_name: str, args: list[str]):
        captured["script_name"] = script_name
        captured["args"] = args
        return subprocess.CompletedProcess(args=["bash"], returncode=0, stdout="proc", stderr="")

    setattr(plugin, "_run_script", fake_run_script)
    result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@server.proc.top --host 10.10.10.2 --limit 5",
            command_name="@server",
            args=["proc.top", "--host", "10.10.10.2", "--limit", "5"],
            namespace="server",
        ),
        runtime=None,
    )

    assert result.status == "ok"
    assert result.title == "Process Top"
    assert captured["script_name"] == "server_proc_top.sh"
    assert captured["args"] == ["--host", "10.10.10.2", "--limit", "5"]


def test_server_plugin_routes_ports_script_with_filters() -> None:
    plugin = _load_server_plugin()
    captured: dict[str, object] = {}

    def fake_run_script(script_name: str, args: list[str]):
        captured["script_name"] = script_name
        captured["args"] = args
        return subprocess.CompletedProcess(args=["bash"], returncode=0, stdout="ports", stderr="")

    setattr(plugin, "_run_script", fake_run_script)
    result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@server.ports --host 10.10.10.2 --port 443 --process caddy",
            command_name="@server",
            args=["ports", "--host", "10.10.10.2", "--port", "443", "--process", "caddy"],
            namespace="server",
        ),
        runtime=None,
    )

    assert result.status == "ok"
    assert result.title == "Open Ports"
    assert captured["script_name"] == "server_ports.sh"
    assert captured["args"] == ["--host", "10.10.10.2", "--port", "443", "--process", "caddy"]


def test_server_plugin_routes_streaming_health_and_compose_scripts() -> None:
    plugin = _load_server_plugin()
    captured: list[tuple[str, list[str]]] = []

    def fake_run_script(script_name: str, args: list[str]):
        captured.append((script_name, args))
        return subprocess.CompletedProcess(args=["bash"], returncode=0, stdout="ok", stderr="")

    setattr(plugin, "_run_script", fake_run_script)
    health_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@streaming.health",
            command_name="@server",
            args=["health"],
            namespace="streaming",
        ),
        runtime=None,
    )
    compose_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@server.streaming.compose.ps --host 169.254.54.16",
            command_name="@server",
            args=["streaming.compose.ps", "--host", "169.254.54.16"],
            namespace="server",
        ),
        runtime=None,
    )

    assert health_result.status == "ok"
    assert compose_result.status == "ok"
    assert captured == [
        ("server_streaming_health.sh", []),
        ("server_streaming_compose_ps.sh", ["--host", "169.254.54.16"]),
    ]


def test_server_plugin_routes_filesystem_scripts() -> None:
    plugin = _load_server_plugin()
    captured: list[tuple[str, list[str]]] = []

    def fake_run_script(script_name: str, args: list[str]):
        captured.append((script_name, args))
        return subprocess.CompletedProcess(args=["bash"], returncode=0, stdout="ok", stderr="")

    setattr(plugin, "_run_script", fake_run_script)
    read_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@server.fs.read --host 10.10.10.2 /etc/os-release",
            command_name="@server",
            args=["fs.read", "--host", "10.10.10.2", "/etc/os-release"],
            namespace="server",
        ),
        runtime=None,
    )
    tail_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@server.fs.tail /var/log/syslog --lines 30",
            command_name="@server",
            args=["fs.tail", "/var/log/syslog", "--lines", "30"],
            namespace="server",
        ),
        runtime=None,
    )
    df_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@server.fs.df",
            command_name="@server",
            args=["fs.df"],
            namespace="server",
        ),
        runtime=None,
    )

    assert read_result.status == "ok"
    assert tail_result.status == "ok"
    assert df_result.status == "ok"
    assert captured == [
        ("server_fs_read.sh", ["--host", "10.10.10.2", "/etc/os-release"]),
        ("server_fs_tail.sh", ["--lines", "30", "/var/log/syslog"]),
        ("server_fs_df.sh", []),
    ]


def test_server_plugin_routes_systemd_shortcuts() -> None:
    plugin = _load_server_plugin()
    captured: list[tuple[str, list[str]]] = []

    def fake_run_script(script_name: str, args: list[str]):
        captured.append((script_name, args))
        return subprocess.CompletedProcess(args=["bash"], returncode=0, stdout="ok", stderr="")

    setattr(plugin, "_run_script", fake_run_script)
    failed_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@server.systemd.failed --host 10.10.10.2",
            command_name="@server",
            args=["systemd.failed", "--host", "10.10.10.2"],
            namespace="server",
        ),
        runtime=None,
    )
    errors_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@server.systemd.logs-errors --lines 40",
            command_name="@server",
            args=["systemd.logs-errors", "--lines", "40"],
            namespace="server",
        ),
        runtime=None,
    )

    assert failed_result.status == "ok"
    assert errors_result.status == "ok"
    assert captured == [
        ("server_systemd_failed.sh", ["--host", "10.10.10.2"]),
        ("server_systemd_logs_errors.sh", ["--lines", "40"]),
    ]


def test_server_plugin_routes_streaming_compose_logs_script() -> None:
    plugin = _load_server_plugin()
    captured: dict[str, object] = {}

    def fake_run_script(script_name: str, args: list[str]):
        captured["script_name"] = script_name
        captured["args"] = args
        return subprocess.CompletedProcess(args=["bash"], returncode=0, stdout="ok", stderr="")

    setattr(plugin, "_run_script", fake_run_script)
    result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@streaming.compose.logs --lines 60 web",
            command_name="@server",
            args=["compose.logs", "--lines", "60", "web"],
            namespace="streaming",
        ),
        runtime=None,
    )

    assert result.status == "ok"
    assert result.title == "Streaming Compose Logs"
    assert captured["script_name"] == "server_streaming_compose_logs.sh"
    assert captured["args"] == ["--lines", "60", "web"]


def test_server_plugin_routes_high_level_host_commands() -> None:
    plugin = _load_server_plugin()
    captured: list[tuple[str, list[str]]] = []

    def fake_run_script(script_name: str, args: list[str]):
        captured.append((script_name, args))
        return subprocess.CompletedProcess(args=["bash"], returncode=0, stdout=script_name, stderr="")

    setattr(plugin, "_run_script", fake_run_script)
    result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@server.overview --host 10.10.10.2",
            command_name="@server",
            args=["overview", "--host", "10.10.10.2"],
            namespace="server",
        ),
        runtime=None,
    )

    assert result.status == "ok"
    assert result.title == "Server Overview"
    assert len(result.data["sections"]) == 3
    assert captured == [
        ("server_host_summary.sh", ["--host", "10.10.10.2"]),
        ("server_net_summary.sh", ["--host", "10.10.10.2"]),
        ("server_systemctl.sh", ["--host", "10.10.10.2", "--lines", "40", "status", "robflix"]),
    ]


def test_server_plugin_routes_server_inspect_and_check_commands() -> None:
    plugin = _load_server_plugin()
    captured: list[tuple[str, list[str]]] = []

    def fake_run_script(script_name: str, args: list[str]):
        captured.append((script_name, args))
        return subprocess.CompletedProcess(args=["bash"], returncode=0, stdout=script_name, stderr="")

    setattr(plugin, "_run_script", fake_run_script)
    inspect_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@server.inspect /etc/os-release",
            command_name="@server",
            args=["inspect", "/etc/os-release"],
            namespace="server",
        ),
        runtime=None,
    )
    check_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@server.check url https://example.com",
            command_name="@server",
            args=["check", "url", "https://example.com"],
            namespace="server",
        ),
        runtime=None,
    )

    assert inspect_result.status == "ok"
    assert inspect_result.title == "Server Inspect"
    assert len(inspect_result.data["sections"]) == 2
    assert check_result.status == "ok"
    assert check_result.title == "Server Check URL"
    assert captured == [
        ("server_fs_stat.sh", ["/etc/os-release"]),
        ("server_fs_read.sh", ["/etc/os-release"]),
        ("server_net_curl.sh", ["https://example.com"]),
    ]


def test_server_plugin_routes_streaming_high_level_commands() -> None:
    plugin = _load_server_plugin()
    plugin.streaming_deploy_command = "cd /opt/apps/robflix && ./deploy.sh"
    plugin.streaming_rollback_command = "cd /opt/apps/robflix && ./rollback.sh"
    captured: list[tuple[str, list[str]]] = []

    def fake_run_script(script_name: str, args: list[str]):
        captured.append((script_name, args))
        return subprocess.CompletedProcess(args=["bash"], returncode=0, stdout=script_name, stderr="")

    setattr(plugin, "_run_script", fake_run_script)
    overview_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@streaming.overview",
            command_name="@server",
            args=["overview"],
            namespace="streaming",
        ),
        runtime=None,
    )
    publish_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@streaming.publish --confirm",
            command_name="@server",
            args=["publish", "--confirm"],
            namespace="streaming",
        ),
        runtime=None,
    )
    recover_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@streaming.recover --confirm",
            command_name="@server",
            args=["recover", "--confirm"],
            namespace="streaming",
        ),
        runtime=None,
    )

    assert overview_result.status == "ok"
    assert overview_result.title == "Streaming Overview"
    assert publish_result.status == "ok"
    assert publish_result.title == "Streaming Publish"
    assert recover_result.status == "ok"
    assert recover_result.title == "Streaming Recover"
    assert captured == [
        ("server_streaming_health.sh", []),
        ("server_streaming_compose_ps.sh", []),
        ("server_systemctl.sh", ["--lines", "40", "status", "robflix"]),
        ("server_streaming_deploy.sh", ["--confirm"]),
        ("server_streaming_rollback.sh", ["--confirm"]),
    ]


def test_server_plugin_routes_linux_namespace_and_help() -> None:
    plugin = _load_server_plugin()
    captured: list[tuple[str, list[str]]] = []

    def fake_run_script(script_name: str, args: list[str]):
        captured.append((script_name, args))
        return subprocess.CompletedProcess(args=["bash"], returncode=0, stdout=script_name, stderr="")

    setattr(plugin, "_run_script", fake_run_script)
    summary_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@linux.net.summary --host 10.10.10.2",
            command_name="@linux",
            args=["net.summary", "--host", "10.10.10.2"],
            namespace="linux",
        ),
        runtime=None,
    )
    help_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@linux.help",
            command_name="@linux",
            args=["help"],
            namespace="linux",
        ),
        runtime=None,
    )

    assert summary_result.status == "ok"
    assert summary_result.title == "Network Summary"
    assert help_result.status == "ok"
    assert help_result.title == "Linux Help"
    assert help_result.data["readme"].endswith("plugins/server/README.md")
    assert captured == [("server_net_summary.sh", ["--host", "10.10.10.2"])]


def test_server_plugin_help_returns_readme_path() -> None:
    plugin = _load_server_plugin()

    result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@server.help",
            command_name="@server",
            args=["help"],
            namespace="server",
        ),
        runtime=None,
    )

    assert result.status == "ok"
    assert result.title == "Server Help"
    assert "README:" in result.body
    assert result.data["readme"].endswith("plugins/server/README.md")


def test_server_plugin_routes_network_routes_and_dns_scripts() -> None:
    plugin = _load_server_plugin()
    captured: list[tuple[str, list[str]]] = []

    def fake_run_script(script_name: str, args: list[str]):
        captured.append((script_name, args))
        return subprocess.CompletedProcess(args=["bash"], returncode=0, stdout="ok", stderr="")

    setattr(plugin, "_run_script", fake_run_script)
    routes_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@server.net.routes",
            command_name="@server",
            args=["net.routes"],
            namespace="server",
        ),
        runtime=None,
    )
    dns_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@server.net.dns --host 10.10.10.2",
            command_name="@server",
            args=["net.dns", "--host", "10.10.10.2"],
            namespace="server",
        ),
        runtime=None,
    )

    assert routes_result.status == "ok"
    assert dns_result.status == "ok"
    assert captured == [
        ("server_net_routes.sh", []),
        ("server_net_dns.sh", ["--host", "10.10.10.2"]),
    ]


def test_server_plugin_routes_network_ping_and_curl_scripts() -> None:
    plugin = _load_server_plugin()
    captured: list[tuple[str, list[str]]] = []

    def fake_run_script(script_name: str, args: list[str]):
        captured.append((script_name, args))
        return subprocess.CompletedProcess(args=["bash"], returncode=0, stdout="ok", stderr="")

    setattr(plugin, "_run_script", fake_run_script)
    ping_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@server.net.ping 1.1.1.1 --count 3",
            command_name="@server",
            args=["net.ping", "1.1.1.1", "--count", "3"],
            namespace="server",
        ),
        runtime=None,
    )
    curl_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@server.net.curl --host 10.10.10.2 https://example.com",
            command_name="@server",
            args=["net.curl", "--host", "10.10.10.2", "https://example.com"],
            namespace="server",
        ),
        runtime=None,
    )

    assert ping_result.status == "ok"
    assert curl_result.status == "ok"
    assert captured == [
        ("server_net_ping.sh", ["--count", "3", "1.1.1.1"]),
        ("server_net_curl.sh", ["--host", "10.10.10.2", "https://example.com"]),
    ]


def test_server_plugin_routes_fs_ls_and_stat_scripts() -> None:
    plugin = _load_server_plugin()
    captured: list[tuple[str, list[str]]] = []

    def fake_run_script(script_name: str, args: list[str]):
        captured.append((script_name, args))
        return subprocess.CompletedProcess(args=["bash"], returncode=0, stdout="ok", stderr="")

    setattr(plugin, "_run_script", fake_run_script)
    ls_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@server.fs.ls /etc",
            command_name="@server",
            args=["fs.ls", "/etc"],
            namespace="server",
        ),
        runtime=None,
    )
    stat_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@server.fs.stat --host 10.10.10.2 /etc/os-release",
            command_name="@server",
            args=["fs.stat", "--host", "10.10.10.2", "/etc/os-release"],
            namespace="server",
        ),
        runtime=None,
    )

    assert ls_result.status == "ok"
    assert stat_result.status == "ok"
    assert captured == [
        ("server_fs_ls.sh", ["/etc"]),
        ("server_fs_stat.sh", ["--host", "10.10.10.2", "/etc/os-release"]),
    ]


def test_server_plugin_routes_fs_find_and_backup_scripts() -> None:
    plugin = _load_server_plugin()
    captured: list[tuple[str, list[str]]] = []

    def fake_run_script(script_name: str, args: list[str]):
        captured.append((script_name, args))
        return subprocess.CompletedProcess(args=["bash"], returncode=0, stdout="ok", stderr="")

    setattr(plugin, "_run_script", fake_run_script)
    find_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@server.fs.find /etc '*.service'",
            command_name="@server",
            args=["fs.find", "/etc", "*.service"],
            namespace="server",
        ),
        runtime=None,
    )
    backup_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@server.fs.backup /opt/apps/robflix/docker-compose.yml --confirm",
            command_name="@server",
            args=["fs.backup", "/opt/apps/robflix/docker-compose.yml", "--confirm"],
            namespace="server",
        ),
        runtime=None,
    )

    assert find_result.status == "ok"
    assert backup_result.status == "ok"
    assert captured == [
        ("server_fs_find.sh", ["/etc", "*.service"]),
        ("server_fs_backup.sh", ["/opt/apps/robflix/docker-compose.yml", "--confirm"]),
    ]


def test_server_plugin_requires_confirm_for_backup() -> None:
    plugin = _load_server_plugin()

    result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@server.fs.backup /etc/hosts",
            command_name="@server",
            args=["fs.backup", "/etc/hosts"],
            namespace="server",
        ),
        runtime=None,
    )

    assert result.status == "error"
    assert "Use `--confirm`" in result.body


def test_server_plugin_routes_streaming_config_diff_and_deploy_scripts() -> None:
    plugin = _load_server_plugin()
    plugin.streaming_deploy_command = "cd /opt/apps/robflix && ./deploy.sh"
    plugin.streaming_rollback_command = "cd /opt/apps/robflix && ./rollback.sh"
    captured: list[tuple[str, list[str]]] = []

    def fake_run_script(script_name: str, args: list[str]):
        captured.append((script_name, args))
        return subprocess.CompletedProcess(args=["bash"], returncode=0, stdout="ok", stderr="")

    setattr(plugin, "_run_script", fake_run_script)
    diff_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@streaming.config.diff",
            command_name="@server",
            args=["config.diff"],
            namespace="streaming",
        ),
        runtime=None,
    )
    deploy_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@server.streaming.deploy --host 10.10.10.2 --confirm",
            command_name="@server",
            args=["streaming.deploy", "--host", "10.10.10.2", "--confirm"],
            namespace="server",
        ),
        runtime=None,
    )
    rollback_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@streaming.rollback --confirm",
            command_name="@server",
            args=["rollback", "--confirm"],
            namespace="streaming",
        ),
        runtime=None,
    )

    assert diff_result.status == "ok"
    assert deploy_result.status == "ok"
    assert rollback_result.status == "ok"
    assert captured == [
        ("server_streaming_config_diff.sh", []),
        ("server_streaming_deploy.sh", ["--host", "10.10.10.2", "--confirm"]),
        ("server_streaming_rollback.sh", ["--confirm"]),
    ]


def test_server_plugin_requires_confirm_for_deploy() -> None:
    plugin = _load_server_plugin()

    result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@streaming.deploy",
            command_name="@server",
            args=["deploy"],
            namespace="streaming",
        ),
        runtime=None,
    )

    assert result.status == "error"
    assert "Use `--confirm`" in result.body


def test_server_plugin_routes_streaming_compose_pull_and_up_scripts() -> None:
    plugin = _load_server_plugin()
    captured: list[tuple[str, list[str]]] = []

    def fake_run_script(script_name: str, args: list[str]):
        captured.append((script_name, args))
        return subprocess.CompletedProcess(args=["bash"], returncode=0, stdout="ok", stderr="")

    setattr(plugin, "_run_script", fake_run_script)
    pull_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@streaming.compose.pull web --confirm",
            command_name="@server",
            args=["compose.pull", "web", "--confirm"],
            namespace="streaming",
        ),
        runtime=None,
    )
    up_result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@server.streaming.compose.up --host 10.10.10.2 --confirm",
            command_name="@server",
            args=["streaming.compose.up", "--host", "10.10.10.2", "--confirm"],
            namespace="server",
        ),
        runtime=None,
    )

    assert pull_result.status == "ok"
    assert up_result.status == "ok"
    assert captured == [
        ("server_streaming_compose_pull.sh", ["web", "--confirm"]),
        ("server_streaming_compose_up.sh", ["--host", "10.10.10.2", "--confirm"]),
    ]


def test_server_plugin_requires_confirm_for_compose_up() -> None:
    plugin = _load_server_plugin()

    result = plugin.execute_command(
        PluginExecutionRequest(
            raw_input="@streaming.compose.up",
            command_name="@server",
            args=["compose.up"],
            namespace="streaming",
        ),
        runtime=None,
    )

    assert result.status == "error"
    assert "Use `--confirm`" in result.body
