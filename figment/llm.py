"""A minimal, abortable client for OpenAI-style chat completion endpoints.

Works with OpenAI and local servers (Ollama, LM Studio, llama.cpp, vLLM...).
Requests are plain, non-streaming POSTs to {base_url}/chat/completions.
"""

from __future__ import annotations

import http.client
import json
import socket
import threading
from dataclasses import dataclass
from urllib.parse import urlsplit


class LLMError(Exception):
    pass


class Aborted(LLMError):
    pass


@dataclass
class EndpointConfig:
    base_url: str = "http://localhost:11434/v1"
    api_key: str = ""
    model: str = ""
    temperature: float = 0.9
    max_tokens: int = 4096
    timeout: int = 300


class ChatClient:
    """Use one client per request; abort() from another thread cancels it."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._conn: http.client.HTTPConnection | None = None
        self._aborted = False

    def abort(self) -> None:
        with self._lock:
            self._aborted = True
            conn = self._conn
        if conn is not None and conn.sock is not None:
            try:  # wakes the blocked recv() and tells the server we've gone
                conn.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def _request(self, cfg: EndpointConfig, method: str, path: str, body: dict | None, timeout: float) -> dict:
        parts = urlsplit(cfg.base_url.strip().rstrip("/"))
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise LLMError(f"Endpoint URL must look like http://host:port/v1, not {cfg.base_url!r}")
        conn_cls = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
        conn = conn_cls(parts.hostname, parts.port, timeout=timeout)
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if cfg.api_key:
            headers["Authorization"] = f"Bearer {cfg.api_key}"
        with self._lock:
            if self._aborted:
                raise Aborted("Stopped")
            self._conn = conn
        try:
            conn.request(method, parts.path + path, body=json.dumps(body) if body is not None else None, headers=headers)
            response = conn.getresponse()
            raw = response.read()
        except (OSError, http.client.HTTPException) as exc:
            if self._aborted:
                raise Aborted("Stopped") from exc
            if isinstance(exc, ConnectionRefusedError):
                raise LLMError(f"Couldn't connect to {parts.netloc}. Is the LLM server running?") from exc
            if isinstance(exc, TimeoutError):
                raise LLMError(f"The LLM server didn't answer within {timeout:.0f} seconds.") from exc
            raise LLMError(f"Connection problem: {exc}") from exc
        finally:
            with self._lock:
                self._conn = None
            conn.close()
        if self._aborted:
            raise Aborted("Stopped")

        text = raw.decode("utf-8", errors="replace")
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            data = None
        if response.status != 200:
            message = data.get("error") if isinstance(data, dict) else None
            if isinstance(message, dict):
                message = message.get("message")
            raise LLMError(f"HTTP {response.status} from the LLM server: {message or text[:300]}")
        if not isinstance(data, dict):
            raise LLMError(f"The LLM server sent something that isn't JSON: {text[:300]}")
        return data

    def complete(self, cfg: EndpointConfig, messages: list[dict]) -> str:
        body = {
            "messages": messages,
            "temperature": cfg.temperature,
            "max_tokens": cfg.max_tokens,
            "stream": False,
        }
        if cfg.model:
            body["model"] = cfg.model
        data = self._request(cfg, "POST", "/chat/completions", body, cfg.timeout)
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"Unexpected response shape: {json.dumps(data)[:300]}") from exc
        if isinstance(content, list):  # some servers return content parts
            content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
        return content or ""

    def list_models(self, cfg: EndpointConfig) -> list[str]:
        data = self._request(cfg, "GET", "/models", None, timeout=10)
        return sorted(str(m.get("id")) for m in data.get("data", []) if isinstance(m, dict) and m.get("id"))
