"""Failures the CLI prints without a traceback."""

from __future__ import annotations


class ToolError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
