from __future__ import annotations

import re
from urllib.parse import quote_plus

SEARCH_ENGINE_ALIASES = {
    "google": "www.google.com",
    "www.google.com": "www.google.com",
    "duckduckgo": "duckduckgo",
    "brave": "brave",
    "bing": "bing",
    "yahoo": "yahoo",
}
SUPPORTED_SEARCH_ENGINES = tuple(SEARCH_ENGINE_ALIASES.keys())


_SEARCH_ENGINE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"^https?://([a-z0-9-]+\.)?google\.[a-z.]+/", re.IGNORECASE), "google"),
    (re.compile(r"^https?://([a-z0-9-]+\.)?bing\.com/", re.IGNORECASE), "bing"),
    (re.compile(r"^https?://([a-z0-9-]+\.)?duckduckgo\.com/", re.IGNORECASE), "duckduckgo"),
    (re.compile(r"^https?://([a-z0-9-]+\.)?search\.brave\.com/", re.IGNORECASE), "brave"),
    (re.compile(r"^https?://([a-z0-9-]+\.)?search\.yahoo\.com/", re.IGNORECASE), "yahoo"),
)


def normalize_search_engine(engine: str | None) -> str:
    candidate = (engine or "").strip().lower()
    return SEARCH_ENGINE_ALIASES.get(candidate, "www.google.com")


def infer_search_url(query: str, current_url: str | None = None, default_engine: str | None = None) -> str:
    engine = detect_search_engine(current_url) or normalize_search_engine(default_engine)
    encoded = quote_plus(query)
    if engine == "bing":
        return f"https://www.bing.com/search?q={encoded}"
    if engine == "duckduckgo":
        return f"https://duckduckgo.com/?q={encoded}"
    if engine == "brave":
        return f"https://search.brave.com/search?q={encoded}"
    if engine == "yahoo":
        return f"https://search.yahoo.com/search?p={encoded}"
    return f"https://www.google.com/search?q={encoded}"


def detect_search_engine(url: str | None) -> str | None:
    if not url:
        return None
    for pattern, name in _SEARCH_ENGINE_PATTERNS:
        if pattern.search(url):
            return name
    return None
