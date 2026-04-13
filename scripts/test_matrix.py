from __future__ import annotations

import argparse
import sys

import pytest


TEST_GROUPS: dict[str, list[str]] = {
    "core": [
        "tests/test_plugin_loader.py",
        "tests/test_engine_plugin_integration.py",
        "tests/test_planning_engine.py",
        "tests/test_terminal_slash_completion.py",
        "tests/test_rl_ops.py",
    ],
    "plugins": [
        "tests/test_server_plugin.py",
        "tests/test_diffusion_plugin.py",
    ],
    "server-plugin": [
        "tests/test_server_plugin.py",
    ],
    "diffusion-plugin": [
        "tests/test_diffusion_plugin.py",
    ],
    "planning": [
        "tests/test_planning_engine.py",
        "tests/test_engine_plugin_integration.py",
    ],
    "journeys": [
        "tests/test_cli_journeys.py",
    ],
    "rl-ops": [
        "tests/test_rl_ops.py",
    ],
    "all": [],
}


def main() -> int:
    parser = argparse.ArgumentParser(description="Run AgentX CLI test groups.")
    parser.add_argument("--group", default="all", choices=sorted(TEST_GROUPS.keys()))
    parser.add_argument("--keyword", default="", help="Optional pytest -k expression")
    parser.add_argument("--junitxml", default="", help="Optional JUnit XML output path")
    parser.add_argument("--maxfail", type=int, default=1)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    pytest_args: list[str] = []
    if args.quiet:
        pytest_args.append("-q")
    if args.maxfail > 0:
        pytest_args.extend(["--maxfail", str(args.maxfail)])
    if args.keyword.strip():
        pytest_args.extend(["-k", args.keyword.strip()])
    if args.junitxml.strip():
        pytest_args.append(f"--junitxml={args.junitxml.strip()}")
    pytest_args.extend(TEST_GROUPS[args.group])
    return int(pytest.main(pytest_args))


if __name__ == "__main__":
    raise SystemExit(main())
