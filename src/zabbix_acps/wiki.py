"""Bundled, searchable user and technical wiki for the connector."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .errors import ConnectorInputError

_SPACES = ("tech", "user")
_WIKI_ROOT = Path(__file__).resolve().parent / "wiki"
_SNIPPET_RADIUS = 80


@dataclass(frozen=True)
class WikiPage:
    path: str
    space: str
    title: str
    content: str
    headings: tuple[str, ...]

    @property
    def body(self) -> str:
        return self.content

    def to_read_result(self, max_chars: int) -> dict[str, Any]:
        return {
            "path": self.path,
            "space": self.space,
            "title": self.title,
            "content": self.content[:max_chars],
            "truncated": len(self.content) > max_chars,
        }


def _title_of(text: str, fallback: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
    return fallback


class Wiki:
    """Read-only index over the markdown files bundled under wiki/{user,tech}."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = Path(root) if root is not None else _WIKI_ROOT
        self.pages: dict[str, WikiPage] = {}
        for space in _SPACES:
            folder = self.root / space
            if not folder.is_dir():
                continue
            for file in sorted(folder.glob("*.md")):
                content = file.read_text(encoding="utf-8")
                relative = f"{space}/{file.name}"
                headings = tuple(
                    line.lstrip("#").strip()
                    for line in content.splitlines()
                    if line.lstrip().startswith("#")
                )
                self.pages[relative] = WikiPage(
                    path=relative,
                    space=space,
                    title=_title_of(content, file.stem.replace("-", " ").title()),
                    content=content,
                    headings=headings,
                )

    def list_pages(self) -> list[dict[str, str]]:
        return [
            {"path": page.path, "space": page.space, "title": page.title}
            for page in self.pages.values()
        ]

    def search(self, query: str, space: str = "all", limit: int = 5) -> list[dict[str, Any]]:
        if space not in {"all", "tech", "user"}:
            raise ConnectorInputError("space must be all, tech or user")
        normalized = query.casefold()
        tokens = [token for token in re.split(r"\s+", normalized) if token]
        if not tokens:
            raise ConnectorInputError("query must not be empty")
        scored: list[tuple[int, int, WikiPage]] = []
        for order, page in enumerate(self.pages.values()):
            if space != "all" and page.space != space:
                continue
            title = page.title.casefold()
            headings = " ".join(page.headings).casefold()
            body = page.content.casefold()
            if not all(token in page.content.casefold() for token in tokens):
                continue
            score = 0
            for token in tokens:
                if token in title:
                    score += 20
                score += 4 * headings.count(token)
                score += min(body.count(token), 20)
                if token in page.path.casefold():
                    score += 2
            if score > 0:
                scored.append((-score, order, page))
        scored.sort()
        results: list[dict[str, Any]] = []
        for neg_score, _order, page in scored[:limit]:
            results.append(
                {
                    "path": page.path,
                    "space": page.space,
                    "title": page.title,
                    "snippet": self._snippet(page.content, tokens[0]),
                    "score": -neg_score,
                }
            )
        return results

    @staticmethod
    def _snippet(content: str, token: str) -> str:
        flattened = re.sub(r"\s+", " ", content).strip()
        position = flattened.casefold().find(token)
        if position < 0:
            return flattened[: _SNIPPET_RADIUS * 2]
        start = max(0, position - _SNIPPET_RADIUS)
        end = min(len(flattened), position + _SNIPPET_RADIUS * 2)
        prefix = "…" if start > 0 else ""
        suffix = "…" if end < len(flattened) else ""
        return prefix + flattened[start:end] + suffix

    def read(self, path: str, max_chars: int = 8000) -> dict[str, Any]:
        if not isinstance(path, str) or not path or ".." in path or path.startswith("/"):
            raise ConnectorInputError("wiki path must be a bundled relative .md path")
        if not path.endswith(".md") or "\\" in path:
            raise ConnectorInputError("wiki path must be a bundled relative .md path")
        page = self.pages.get(path)
        if page is None:
            raise ConnectorInputError(f"wiki page not found: {path!r}")
        return page.to_read_result(max_chars)
