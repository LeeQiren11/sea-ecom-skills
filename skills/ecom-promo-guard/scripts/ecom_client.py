#!/usr/bin/env python3
"""Shared HTTP client for the ecom-data-skill Skill family.

Pure standard library (urllib) - no third-party dependencies, no secrets, no backend imports.
Every Skill ships an identical copy of this file at ``scripts/ecom_client.py``.

Public API
----------
ApiError(status_code, message, payload)
    Raised for HTTP >= 400 (status_code = response status), transport failures (status_code = 0)
    and timeouts. ``payload`` holds the decoded JSON body (dict/list) when the server returned one.

post_json(url, api_key, payload, idempotency_key=None, timeout=30, extra_headers=None)
    POST a JSON body. Headers: ``X-API-Key``, ``Idempotency-Key`` (when given),
    ``Content-Type: application/json``. Returns the decoded JSON response (dict/list).

post_multipart(url, api_key, fields, file_field, filename, file_bytes,
               content_type="application/octet-stream", idempotency_key=None,
               timeout=30, extra_headers=None)
    POST ``multipart/form-data`` (used for CSV/XLSX statement upload). Same auth/idempotency
    headers, no Content-Type override by the caller.

build_headers(api_key, idempotency_key=None, json_content=True, extra_headers=None)
    Canonical header builder shared by both helpers.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from urllib.parse import urlsplit
import uuid

__all__ = [
    "ApiError",
    "DEFAULT_TIMEOUT",
    "build_headers",
    "post_json",
    "post_multipart",
]

DEFAULT_TIMEOUT = 30
USER_AGENT = "ecom-data-skill-client/1.0"


class ApiError(Exception):
    """Uniform error type for all Skill CLIs (maps to exit codes 3 / 4 / 1)."""

    def __init__(self, status_code: int, message: str, payload=None):
        self.status_code = int(status_code or 0)
        self.message = str(message or "")
        self.payload = payload
        prefix = f"HTTP {self.status_code}" if self.status_code else "request error"
        super().__init__(f"{prefix}: {self.message}" if self.message else prefix)

    def detail(self) -> dict:
        """Best-effort ``detail`` object from the server error body ({} when absent)."""
        if isinstance(self.payload, dict):
            d = self.payload.get("detail")
            if isinstance(d, dict):
                return d
        return {}


def build_headers(api_key: str, idempotency_key: str | None = None, json_content: bool = True, extra_headers: dict | None = None) -> dict:
    headers = {
        "X-API-Key": str(api_key or ""),
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
    }
    if json_content:
        headers["Content-Type"] = "application/json"
    if idempotency_key:
        headers["Idempotency-Key"] = str(idempotency_key)
    if extra_headers:
        for k, v in extra_headers.items():
            if v is not None and v != "":
                headers[str(k)] = str(v)
    return headers


def _message_from(data) -> str:
    if isinstance(data, dict):
        d = data.get("detail", data.get("error", data.get("message")))
        if isinstance(d, dict):
            return str(d.get("error") or d.get("message") or json.dumps(d, ensure_ascii=False))
        if d is not None:
            return str(d)
    if isinstance(data, str):
        return data[:300]
    try:
        return json.dumps(data, ensure_ascii=False)[:300]
    except (TypeError, ValueError):
        return str(data)[:300]


def _decode(raw: bytes):
    if not raw:
        return {}
    text = raw.decode("utf-8", "replace")
    try:
        return json.loads(text)
    except ValueError:
        return text


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # A service redirect must never forward the account key to another host.
        return None


def _send(req: urllib.request.Request, timeout: float):
    url = urlsplit(req.full_url)
    if url.username is not None or not url.hostname or (url.scheme != "https" and not (
            url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1", "::1"})):
        raise ApiError(0, "Use HTTPS for remote services or HTTP on loopback only; omit embedded credentials")
    try:
        with urllib.request.build_opener(_NoRedirect()).open(req, timeout=timeout) as resp:
            data = _decode(resp.read())
            if getattr(resp, "status", 200) >= 400:  # defensive; urllib raises HTTPError first
                raise ApiError(resp.status, _message_from(data), data)
            return data
    except urllib.error.HTTPError as e:
        try:
            raw = e.read()
        except Exception:  # noqa: BLE001 - body is optional
            raw = b""
        data = _decode(raw)
        raise ApiError(e.code, _message_from(data), data) from None
    except urllib.error.URLError as e:
        raise ApiError(0, f"transport error: {e.reason}", None) from None
    except TimeoutError:
        raise ApiError(0, "request timed out", None) from None


def post_json(url: str, api_key: str, payload, idempotency_key: str | None = None, timeout: float = DEFAULT_TIMEOUT, extra_headers: dict | None = None):
    """POST JSON with the unified headers; returns the decoded JSON response."""
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers=build_headers(api_key, idempotency_key=idempotency_key, json_content=True, extra_headers=extra_headers),
        method="POST",
    )
    return _send(req, timeout)


def post_multipart(
    url: str,
    api_key: str,
    fields: dict,
    file_field: str,
    filename: str,
    file_bytes: bytes,
    content_type: str = "application/octet-stream",
    idempotency_key: str | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    extra_headers: dict | None = None,
):
    """POST multipart/form-data (text fields + one file part); returns the decoded JSON response."""
    boundary = "----ecomskill" + uuid.uuid4().hex
    chunks: list[bytes] = []
    for k, v in (fields or {}).items():
        chunks.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{'' if v is None else v}\r\n".encode("utf-8"))
    chunks.append(
        (
            f"--{boundary}\r\n"
            f"Content-Disposition: form-data; name=\"{file_field}\"; filename=\"{filename}\"\r\n"
            f"Content-Type: {content_type}\r\n\r\n"
        ).encode("utf-8")
        + bytes(file_bytes)
        + b"\r\n"
    )
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(chunks)

    headers = build_headers(api_key, idempotency_key=idempotency_key, json_content=False, extra_headers=extra_headers)
    headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    return _send(req, timeout)
