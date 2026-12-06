"""Client for a local OpenAI-compatible server (LM Studio, Ollama, llama.cpp server, vLLM).

Built on the standard library only, so nothing extra to install. It handles what local models
get wrong in practice:

* native `tool_calls` (Qwen 2.5/3, Llama 3.1+, Mistral and others when the chat template supports them)
* tool calls written as text: `<tool_call>{...}</tool_call>`, `<function=name>{...}</function>`, a fenced
  JSON block, or a bare JSON object (what Llama and smaller Qwen builds often do)
* reasoning blocks (`<think>...</think>`) that must never reach the person
* templates that reject the `system` or `tool` role, or the `tools` field: it retries in a plainer shape
* arguments that are almost-JSON (single quotes, trailing commas)
"""
from __future__ import annotations

import ast
import json
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse, urlunparse


class LocalLLMError(Exception):
    """The local server is down, slow, or answered something we cannot use."""


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]
    bad_arguments: bool = False


@dataclass
class LLMResponse:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    finish_reason: str = ""
    native_tools: bool = False
    latency_ms: int = 0
    model: str = ""


def normalize_base_url(raw: str) -> str:
    """Accepts 'localhost:1234', 'http://127.0.0.1:1234' or the full '/v1' URL."""
    value = (raw or "").strip().rstrip("/")
    if not value:
        raise LocalLLMError("No server address. LM Studio is usually http://127.0.0.1:1234/v1")
    if "://" not in value:
        value = "http://" + value
    parts = urlparse(value)
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise LocalLLMError("The server address must start with http:// or https://")
    host = parts.hostname
    if host == "localhost":  # on Windows 'localhost' can resolve to ::1 while LM Studio listens on IPv4
        host = "127.0.0.1"
    netloc = host + (f":{parts.port}" if parts.port else "")
    path = parts.path.rstrip("/")
    if path in {"", "/"}:
        path = "/v1"
    return urlunparse((parts.scheme, netloc, path, "", "", ""))


_THINK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_THINK_OPEN = re.compile(r"<think>.*$", re.DOTALL | re.IGNORECASE)
_THINK_CLOSE_ONLY = re.compile(r"^.*?</think>", re.DOTALL | re.IGNORECASE)
_SPECIAL = re.compile(r"<\|[^|>]{1,40}\|>")


def clean_text(text: str) -> str:
    value = text or ""
    value = _THINK.sub("", value)
    if "</think>" in value.lower():  # the opening tag was eaten by the chat template
        value = _THINK_CLOSE_ONLY.sub("", value)
    value = _THINK_OPEN.sub("", value)
    value = _SPECIAL.sub("", value)
    return value.strip()


def _loads_lenient(raw: Any) -> tuple[dict[str, Any], bool]:
    """Returns (arguments, ok). Small models emit single quotes and trailing commas."""
    if isinstance(raw, dict):
        return raw, True
    if raw is None or raw == "":
        return {}, True
    if not isinstance(raw, str):
        return {}, False
    text = raw.strip()
    for attempt in (text, re.sub(r",\s*([}\]])", r"\1", text)):
        try:
            value = json.loads(attempt)
            if isinstance(value, dict):
                return value, True
        except json.JSONDecodeError:
            pass
    try:
        value = ast.literal_eval(text)
        if isinstance(value, dict):
            return value, True
    except (ValueError, SyntaxError):
        pass
    return {}, False


_TOOL_TAG = re.compile(r"<tool_call>\s*(.*?)\s*(?:</tool_call>|$)", re.DOTALL | re.IGNORECASE)
_FUNC_TAG = re.compile(r"<function=([\w.-]+)>\s*(.*?)\s*</function>", re.DOTALL | re.IGNORECASE)
_PYTHON_TAG = re.compile(r"<\|python_tag\|>\s*(.*)$", re.DOTALL)
_FENCE = re.compile(r"```(?:json|tool_call|tool)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)


def _first_json_object(text: str) -> str | None:
    start = text.find("{")
    while start != -1:
        depth = 0
        in_string = False
        escape = False
        for index in range(start, len(text)):
            char = text[index]
            if in_string:
                if escape:
                    escape = False
                elif char == "\\":
                    escape = True
                elif char == '"':
                    in_string = False
                continue
            if char == '"':
                in_string = True
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    return text[start : index + 1]
        start = text.find("{", start + 1)
    return None


def _call_from_object(obj: Any, known: set[str]) -> ToolCall | None:
    if not isinstance(obj, dict):
        return None
    name = obj.get("name") or obj.get("tool") or obj.get("function") or obj.get("tool_name")
    if isinstance(name, dict):  # {"function": {"name": ..., "arguments": ...}}
        obj, name = name, name.get("name")
    if not isinstance(name, str) or name not in known:
        return None
    raw_args = next((obj[key] for key in ("arguments", "parameters", "args", "input") if key in obj), {})
    args, ok = _loads_lenient(raw_args)
    return ToolCall(id=f"call_{abs(hash((name, json.dumps(args, sort_keys=True, default=str)))) % 10**8:08d}", name=name, arguments=args, bad_arguments=not ok)


def extract_text_tool_calls(content: str, known: set[str]) -> tuple[list[ToolCall], str]:
    """Finds tool calls a model wrote as text. Returns (calls, the text without them)."""
    text = content or ""
    calls: list[ToolCall] = []
    remaining = text
    for match in _TOOL_TAG.finditer(text):
        body = match.group(1)
        blob = _first_json_object(body) or body
        obj, ok = _loads_lenient(blob)
        call = _call_from_object(obj, known) if ok else None
        if call:
            calls.append(call)
    if calls:
        remaining = _TOOL_TAG.sub("", text)
    if not calls:
        for match in _FUNC_TAG.finditer(text):
            if match.group(1) in known:
                args, ok = _loads_lenient(_first_json_object(match.group(2)) or match.group(2))
                calls.append(ToolCall(id=f"call_{len(calls) + 1}", name=match.group(1), arguments=args, bad_arguments=not ok))
        if calls:
            remaining = _FUNC_TAG.sub("", text)
    if not calls:
        tagged = _PYTHON_TAG.search(text)
        body = tagged.group(1) if tagged else text
        for pattern in (_FENCE,):
            for match in pattern.finditer(body):
                obj, ok = _loads_lenient(match.group(1))
                call = _call_from_object(obj, known) if ok else None
                if call:
                    calls.append(call)
            if calls:
                remaining = pattern.sub("", body)
        if not calls:
            stripped = body.strip()
            if stripped.startswith("{") and stripped.endswith("}"):
                obj, ok = _loads_lenient(stripped)
                call = _call_from_object(obj, known) if ok else None
                if call:
                    calls.append(call)
                    remaining = ""
    return calls, remaining.strip()


class LocalLLM:
    def __init__(
        self,
        base_url: str,
        model: str = "",
        api_key: str = "lm-studio",
        timeout: float = 120.0,
        temperature: float = 0.2,
        max_tokens: int = 500,
        tool_mode: str = "auto",
        opener: Any | None = None,
    ) -> None:
        self.base_url = normalize_base_url(base_url)
        self.model = model.strip()
        self.api_key = api_key or "lm-studio"
        self.timeout = timeout
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.tool_mode = tool_mode if tool_mode in {"auto", "native", "prompt"} else "auto"
        self._opener = opener or urllib.request.build_opener()
        self._prompt_only = self.tool_mode == "prompt"
        self._plain_roles = False

    # ---- http ----
    def _request(self, method: str, path: str, body: dict | None = None, timeout: float | None = None) -> Any:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(
            self.base_url + path,
            data=data,
            method=method,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"},
        )
        try:
            with self._opener.open(request, timeout=timeout or self.timeout) as response:
                return json.loads(response.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as error:
            detail = ""
            try:
                detail = error.read().decode("utf-8", "replace")[:600]
            except Exception:  # noqa: BLE001
                pass
            raise LocalLLMError(f"HTTP {error.code}: {detail}") from error
        except urllib.error.URLError as error:
            raise LocalLLMError(f"Cannot reach {self.base_url}. Is the LM Studio server started? ({error.reason})") from error
        except (TimeoutError, OSError) as error:
            raise LocalLLMError(f"The local model did not answer in {int(timeout or self.timeout)} s ({error}).") from error
        except json.JSONDecodeError as error:
            raise LocalLLMError("The server did not answer with JSON.") from error

    def models(self) -> list[str]:
        payload = self._request("GET", "/models", timeout=8)
        ids = [str(item.get("id")) for item in payload.get("data", []) if item.get("id")]
        return [i for i in ids if not re.search(r"embed|rerank|whisper|clip", i, re.IGNORECASE)] or ids

    def resolve_model(self) -> str:
        if self.model:
            return self.model
        listed = self.models()
        if not listed:
            raise LocalLLMError("No model is loaded. Load one in LM Studio (for example Qwen2.5 7B Instruct).")
        self.model = listed[0]
        return self.model

    # ---- chat ----
    def chat(self, messages: list[dict], tools: list[dict] | None = None, known_tools: set[str] | None = None, max_tokens: int | None = None) -> LLMResponse:
        model = self.resolve_model()
        known = known_tools or {t["function"]["name"] for t in (tools or [])}
        started = time.monotonic()
        use_native = bool(tools) and not self._prompt_only
        attempt_messages = self._prepare(messages, tools, use_native)
        body: dict[str, Any] = {
            "model": model,
            "messages": attempt_messages,
            "temperature": self.temperature,
            "max_tokens": max_tokens or self.max_tokens,
            "stream": False,
        }
        if use_native:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        try:
            payload = self._request("POST", "/chat/completions", body)
        except LocalLLMError as error:
            text = str(error).lower()
            if text.startswith("http 400") or text.startswith("http 422") or text.startswith("http 500"):
                # Some chat templates refuse tools, the system role or the tool role. Retry plainer.
                self._plain_roles = True
                if use_native:
                    self._prompt_only = True
                body.pop("tools", None)
                body.pop("tool_choice", None)
                body["messages"] = self._prepare(messages, tools, False)
                payload = self._request("POST", "/chat/completions", body)
                use_native = False
            else:
                raise
        return self._parse(payload, known, use_native, int((time.monotonic() - started) * 1000), model)

    def _prepare(self, messages: list[dict], tools: list[dict] | None, native: bool) -> list[dict]:
        out = [dict(m) for m in messages]
        if not native and tools:
            instruction = prompt_tool_instructions(tools)
            if out and out[0]["role"] == "system":
                out[0]["content"] = out[0]["content"] + "\n\n" + instruction
            else:
                out.insert(0, {"role": "system", "content": instruction})
        if not native or self._plain_roles:
            out = _to_plain_roles(out)
        if self._plain_roles:  # fold the system prompt into the first user message
            if out and out[0]["role"] == "system":
                system = out.pop(0)["content"]
                if out and out[0]["role"] == "user":
                    out[0]["content"] = system + "\n\n" + out[0]["content"]
                else:
                    out.insert(0, {"role": "user", "content": system})
            out = _alternate(out)
        return out

    def _parse(self, payload: dict, known: set[str], native: bool, latency_ms: int, model: str) -> LLMResponse:
        choices = payload.get("choices") or []
        if not choices:
            raise LocalLLMError("The server answered without a choice.")
        message = choices[0].get("message") or {}
        content = message.get("content") or ""
        if isinstance(content, list):  # some servers return content parts
            content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
        calls: list[ToolCall] = []
        for raw in message.get("tool_calls") or []:
            function = raw.get("function") or {}
            name = function.get("name")
            if name not in known:
                continue
            args, ok = _loads_lenient(function.get("arguments"))
            calls.append(ToolCall(id=raw.get("id") or f"call_{len(calls) + 1}", name=name, arguments=args, bad_arguments=not ok))
        native_used = bool(calls)
        text = clean_text(content)
        if not calls and known:
            calls, text_without = extract_text_tool_calls(clean_text(content), known)
            if calls:
                text = clean_text(text_without)
        return LLMResponse(text=text, tool_calls=calls, finish_reason=str(choices[0].get("finish_reason") or ""), native_tools=native_used, latency_ms=latency_ms, model=payload.get("model") or model)


def _to_plain_roles(messages: list[dict]) -> list[dict]:
    """Rewrite tool-role and tool_calls messages as ordinary user/assistant text."""
    out: list[dict] = []
    for message in messages:
        role = message.get("role")
        if role == "tool":
            out.append({"role": "user", "content": f"Tool result ({message.get('name', 'tool')}): {message.get('content', '')}"})
        elif role == "assistant" and message.get("tool_calls"):
            calls = []
            for call in message["tool_calls"]:
                function = call.get("function", {})
                args = function.get("arguments", "{}")
                if isinstance(args, str):
                    args = _loads_lenient(args)[0]
                calls.append(f"<tool_call>{json.dumps({'name': function.get('name'), 'arguments': args}, ensure_ascii=False)}</tool_call>")
            out.append({"role": "assistant", "content": (message.get("content") or "") + "".join(calls)})
        else:
            out.append({"role": role, "content": message.get("content") or ""})
    return out


def _alternate(messages: list[dict]) -> list[dict]:
    merged: list[dict] = []
    for message in messages:
        if merged and merged[-1]["role"] == message["role"]:
            merged[-1]["content"] += "\n" + message["content"]
        else:
            merged.append(dict(message))
    return merged


def prompt_tool_instructions(tools: list[dict]) -> str:
    """For models without native tool calling: describe the tools and the exact reply shape."""
    lines = [
        "You can call tools. To call one, reply with ONLY this, no other text:",
        '<tool_call>{"name": "TOOL_NAME", "arguments": {"ARG": "VALUE"}}</tool_call>',
        "After the tool result you answer the person in plain text. Tools:",
    ]
    for tool in tools:
        function = tool["function"]
        props = function.get("parameters", {}).get("properties", {})
        required = set(function.get("parameters", {}).get("required", []))
        args = ", ".join(f"{name}{'' if name in required else '?'}: {spec.get('type', 'string')}" for name, spec in props.items())
        lines.append(f"- {function['name']}({args}): {function.get('description', '')}")
    return "\n".join(lines)
