from __future__ import annotations

ACCENT = "\033[38;5;221m"
HIGHLIGHT = "\033[38;5;81m"
MUTED = "\033[38;5;151m"
SUCCESS = "\033[38;5;114m"
ERROR = "\033[38;5;203m"
WARNING = "\033[38;5;179m"
HEADING = "\033[1;38;5;110m"
CODE = "\033[38;5;186m"
RESET = "\033[0m"


def prompt_toolkit_style() -> dict[str, str]:
    return {
        "prompt": "bold #f4d35e",
        "prompt.chevron": "bold #ee964b",
        "completion-menu.completion": "bg:#132a13 #e8f1f2",
        "completion-menu.completion.current": "bg:#f95738 #fff8e8",
        "completion-menu.meta.completion": "bg:#1b4332 #b7e4c7",
        "completion-menu.meta.completion.current": "bg:#bc4749 #fff8e8",
        "bottom-toolbar": "bg:#0b132b #d9ed92",
        "command": "bold #0ead69",
        "url": "#4cc9f0",
        "quoted": "#ffd166",
        "option": "#c77dff",
        "plain": "#f8f9fa",
    }

