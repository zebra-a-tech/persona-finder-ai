from __future__ import annotations

from typing import Protocol


class SearchProvider(Protocol):
    name: str

    async def search(self, query: str) -> list[dict[str, str]]: ...
