"""Isolated home directory and blocked network for every test."""

from __future__ import annotations

from collections.abc import Callable

import pytest
import respx
from typer.testing import CliRunner

from xunji.cli import app


@pytest.fixture(autouse=True)
def isolated_home(monkeypatch, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("XUNJI_TRAIN_API_KEY", raising=False)
    monkeypatch.delenv("XUNJI_BODY_API_KEY", raising=False)
    return home


@pytest.fixture(autouse=True)
def http_mock():
    with respx.mock(assert_all_mocked=True, assert_all_called=False) as mock:
        yield mock


@pytest.fixture
def invoke() -> Callable[[list[str]], object]:
    runner = CliRunner()

    def _invoke(args: list[str]):
        return runner.invoke(app, args, catch_exceptions=False)

    return _invoke
