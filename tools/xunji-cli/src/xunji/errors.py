"""CLI errors. Messages must not include API keys."""

from __future__ import annotations


class XunjiError(Exception):
    def __init__(
        self,
        code: int,
        error: str,
        text: str,
        retry_after_ms: int | None = None,
    ) -> None:
        super().__init__(text)
        self.code = code
        self.error = error
        self.text = text
        self.retry_after_ms = retry_after_ms
