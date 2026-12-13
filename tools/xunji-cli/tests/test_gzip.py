"""Gzip responses are decoded before JSON parsing."""

from __future__ import annotations

import gzip
import json

import httpx

from keys import BODY_KEY, TRAIN_KEY

from xunji.constants import BODY_URL, TRAIN_URL, result_path


def test_gzip_body_and_train(invoke, http_mock):
    assert invoke(["config", "set", "body", "--api-key", BODY_KEY]).exit_code == 0
    assert invoke(["config", "set", "train", "--api-key", TRAIN_KEY]).exit_code == 0
    body = {
        "success": True,
        "res": {"records": [{"datestr": "2026-01-02", "type": "bodyfat", "value": 18, "unit": "%"}]},
    }
    train = {"res": {"trains": [{"datestr": "2026-04-02", "movements": [{"name": "深蹲"}]}]}}
    http_mock.post(BODY_URL).mock(
        return_value=httpx.Response(200, content=gzip.compress(json.dumps(body).encode()))
    )
    http_mock.post(TRAIN_URL).mock(
        return_value=httpx.Response(200, content=gzip.compress(json.dumps(train).encode()))
    )
    queried = invoke(["body", "query", "--start", "2026-01-01", "--end", "2026-01-03", "--json-output"])
    assert queried.exit_code == 0, queried.stderr
    assert json.loads(queried.stdout)["body"] == body
    assert json.loads(result_path("body").read_text(encoding="utf-8"))["body"] == body
    read = invoke(["train", "read", "--date", "2026-04-02", "--json-output"])
    assert read.exit_code == 0, read.stderr
    assert json.loads(read.stdout)["body"] == train
    assert "success" not in train
