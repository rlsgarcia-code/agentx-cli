from __future__ import annotations

import os


def main() -> None:
    mode = os.getenv("AGENTX_CLI_MODE", "engine").strip().lower()
    if mode != "engine":
        raise RuntimeError("Unsupported AGENTX_CLI_MODE. The only supported mode is 'engine'.")

    try:
        from agentx_cli.engine.bootstrap import run_agentx_cli
    except ModuleNotFoundError as exc:
        missing = exc.name or "unknown"
        raise RuntimeError(
            "The AgentX engine is present but its Python dependencies are not installed. "
            f"Missing module: {missing}. Install the project dependencies and retry."
        ) from exc

    strategy_name = os.getenv("AGENTX_CLI_STRATEGY")
    run_agentx_cli(strategy_name=strategy_name)


if __name__ == "__main__":
    main()
