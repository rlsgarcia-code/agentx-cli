from __future__ import annotations

from pathlib import Path

from agentx_cli.engine.terminal import _slash_completion_context


def test_slash_completion_lists_current_directory_entries(tmp_path: Path) -> None:
    (tmp_path / "alpha.txt").write_text("alpha")
    (tmp_path / "beta").mkdir()

    result = _slash_completion_context("/", tmp_path, tmp_path)

    assert result is not None
    start_position, suggestions = result
    assert start_position == -1
    assert ("/beta/", "dir") in suggestions
    assert ("/alpha.txt", "file") in suggestions


def test_slash_completion_filters_nested_directory_entries(tmp_path: Path) -> None:
    nested = tmp_path / "docs"
    nested.mkdir()
    (nested / "guide.md").write_text("guide")
    (nested / "notes.txt").write_text("notes")

    result = _slash_completion_context("/docs/g", tmp_path, tmp_path)

    assert result is not None
    _start_position, suggestions = result
    assert suggestions == [("/docs/guide.md", "file")]


def test_slash_completion_works_inside_text_message(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("hello")

    result = _slash_completion_context("resuma /REA", tmp_path, tmp_path)

    assert result is not None
    start_position, suggestions = result
    assert start_position == -4
    assert suggestions == [("/README.md", "file")]


def test_slash_completion_uses_sandbox_root_for_leading_slash(tmp_path: Path) -> None:
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()
    (sandbox / "inside.txt").write_text("inside")
    outside = tmp_path / "outside.txt"
    outside.write_text("outside")

    result = _slash_completion_context("/", tmp_path, sandbox)

    assert result is not None
    _start_position, suggestions = result
    assert ("/inside.txt", "file") in suggestions
    assert ("/outside.txt", "file") not in suggestions
