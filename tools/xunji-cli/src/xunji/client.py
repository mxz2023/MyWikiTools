"""HTTP POST for the two read endpoints. Tests replace httpx with respx."""

from __future__ import annotations

import gzip
import json
from dataclasses import dataclass
from typing import Any

import httpx

from xunji.constants import EXIT_GENERAL, EXIT_HTTP_4XX, EXIT_HTTP_5XX
from xunji.errors import XunjiError

_SPECIAL = ("apikey missing", "apikey invalid", "仅VIP可用")
_DROP_HEADERS = {"authorization", "x-api-key", "cookie", "set-cookie"}


@dataclass
class HttpResult:
    status: int
    headers: dict[str, str]
    body: Any


def _scrub(value: Any, secret: str) -> Any:
    if not secret or len(secret) < 4:
        return value
    if isinstance(value, str):
        return value.replace(secret, "***")
    if isinstance(value, list):
        return [_scrub(item, secret) for item in value]
    if isinstance(value, dict):
        cleaned: dict[Any, Any] = {}
        for key, item in value.items():
            new_key = key.replace(secret, "***") if isinstance(key, str) else key
            cleaned[new_key] = _scrub(item, secret)
        return cleaned
    return value


def _phrase(body: Any) -> str | None:
    candidates: list[str] = []
    if isinstance(body, str):
        candidates.append(body)
    elif isinstance(body, dict):
        for key in ("error", "message", "msg", "text", "reason"):
            value = body.get(key)
            if isinstance(value, str):
                candidates.append(value)
        res = body.get("res")
        if isinstance(res, str):
            candidates.append(res)
    for text in candidates:
        if "too frequent" in text.lower():
            return "too frequent"
        for item in _SPECIAL:
            if item in text:
                return item
    return None


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def _retry_after(body: Any) -> int | None:
    if not isinstance(body, dict):
        return None
    sources: list[dict[str, Any]] = [body]
    res = body.get("res")
    if isinstance(res, dict):
        sources.append(res)
    for source in sources:
        if "retry_after_ms" in source:
            parsed = _as_int(source.get("retry_after_ms"))
            if parsed is not None:
                return parsed
    return None


def _remote_text(body: Any) -> str:
    if isinstance(body, str) and body.strip():
        return body.strip()
    if isinstance(body, dict):
        for key in ("error", "message", "msg", "text"):
            value = body.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return ""


def decode_json(content: bytes) -> Any:
    raw = content
    if raw[:2] == b"\x1f\x8b":
        try:
            raw = gzip.decompress(raw)
        except OSError as exc:
            raise XunjiError(EXIT_GENERAL, "bad_response", "gzip 解压失败") from exc
    if not raw:
        raise XunjiError(EXIT_GENERAL, "bad_response", "响应为空")
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise XunjiError(EXIT_GENERAL, "bad_response", "响应不是 JSON") from exc


def interpret(status: int, body: Any, *, kind: str, secret: str) -> None:
    phrase = _phrase(body)
    retry = _retry_after(body)
    if phrase == "too frequent":
        raise XunjiError(
            EXIT_HTTP_4XX,
            "too frequent",
            _scrub("对方限频", secret),
            retry_after_ms=retry,
        )
    if phrase in _SPECIAL:
        raise XunjiError(
            EXIT_HTTP_4XX,
            phrase,
            "请回训记 App 重新申请密钥，不要继续使用旧密钥。",
            retry_after_ms=retry,
        )
    if status >= 500:
        raise XunjiError(
            EXIT_HTTP_5XX,
            "http_5xx",
            f"对方服务器错误 HTTP {status}",
            retry_after_ms=retry,
        )
    if status >= 400:
        remote = _scrub(_remote_text(body), secret)
        raise XunjiError(
            EXIT_HTTP_4XX,
            remote or "http_4xx",
            remote or f"对方拒绝 HTTP {status}",
            retry_after_ms=retry,
        )
    if kind == "body":
        ok = isinstance(body, dict) and body.get("success") is True
        if not ok:
            remote = _scrub(_remote_text(body), secret)
            raise XunjiError(
                EXIT_HTTP_4XX,
                remote or "not_success",
                remote or "身体数据返回的 success 不是 true",
                retry_after_ms=retry,
            )


def _public_headers(headers: httpx.Headers, secret: str) -> dict[str, str]:
    published: dict[str, str] = {}
    for key, value in headers.items():
        if key.lower() in _DROP_HEADERS:
            continue
        published[str(key)] = _scrub(str(value), secret)
    return published


def open_client(timeout: float) -> httpx.Client:
    """Open a client that still honors HTTP(S)_PROXY / ALL_PROXY."""
    return httpx.Client(timeout=timeout)


def _socks_support_error(exc: ImportError) -> XunjiError | None:
    text = str(exc).lower()
    if "socks" not in text and "socksio" not in text:
        return None
    return XunjiError(
        EXIT_GENERAL,
        "network",
        "检测到 SOCKS 代理，但当前安装缺少 socks 支持。",
    )


def post_json(
    url: str,
    api_key: str,
    payload: dict[str, Any],
    timeout: float,
    *,
    kind: str,
) -> HttpResult:
    if api_key and api_key in url:
        raise XunjiError(EXIT_GENERAL, "bad_response", "请求地址不能包含密钥")
    encoded = json.dumps(payload, ensure_ascii=False)
    if api_key and api_key in encoded:
        raise XunjiError(EXIT_GENERAL, "bad_response", "请求体不能包含密钥")
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Accept-Encoding": "gzip",
    }
    try:
        with open_client(timeout) as client:
            response = client.post(url, headers=headers, json=payload)
    except ImportError as exc:
        mapped = _socks_support_error(exc)
        if mapped is None:
            raise
        raise mapped from exc
    except httpx.TimeoutException as exc:
        raise XunjiError(EXIT_GENERAL, "network", "请求超时") from exc
    except httpx.RequestError as exc:
        raise XunjiError(EXIT_GENERAL, "network", "连接失败") from exc
    body = _scrub(decode_json(response.content), api_key)
    interpret(response.status_code, body, kind=kind, secret=api_key)
    return HttpResult(
        status=response.status_code,
        headers=_public_headers(response.headers, api_key),
        body=body,
    )
