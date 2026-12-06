"""Which brain Silbankeji uses, and how to check that it works.

The choice can be changed from the app (Settings, Moteur de Silbankeji) and is saved next to the
database in engine.json, so it survives restarts. Environment variables stay the defaults.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

from app.llm_local import LocalLLM, LocalLLMError, normalize_base_url
from app.settings import DEFAULT_DB, REPO_ROOT, Settings

PROVIDERS = ("auto", "rules", "anthropic", "lmstudio")
MODES = ("llm", "hybrid")
TOOL_MODES = ("auto", "native", "prompt")
EDITABLE = (
    "llm_provider",
    "agent_mode",
    "lmstudio_base_url",
    "lmstudio_model",
    "lmstudio_timeout",
    "lmstudio_temperature",
    "lmstudio_tool_mode",
)


def _path(settings: Settings) -> Path:
    url = settings.database_url
    if url.startswith("sqlite:///") and url != "sqlite:///:memory:":
        return Path(url.removeprefix("sqlite:///")).parent / "engine.json"
    return DEFAULT_DB.parent / "engine.json"


def load_overrides(settings: Settings) -> None:
    path = _path(settings)
    if not path.exists():
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    _apply(settings, data)


def _apply(settings: Settings, patch: dict[str, Any]) -> None:
    for key in EDITABLE:
        if key not in patch:
            continue
        value = patch[key]
        if key == "llm_provider" and value in PROVIDERS:
            settings.llm_provider = value
        elif key == "agent_mode" and value in MODES:
            settings.agent_mode = value
        elif key == "lmstudio_base_url" and isinstance(value, str):
            settings.lmstudio_base_url = normalize_base_url(value)
        elif key == "lmstudio_model" and isinstance(value, str):
            settings.lmstudio_model = value.strip()[:200]
        elif key == "lmstudio_timeout":
            settings.lmstudio_timeout = max(5, min(600, int(value)))
        elif key == "lmstudio_temperature":
            settings.lmstudio_temperature = max(0.0, min(1.5, float(value)))
        elif key == "lmstudio_tool_mode" and value in TOOL_MODES:
            settings.lmstudio_tool_mode = value


def update(settings: Settings, patch: dict[str, Any]) -> None:
    _apply(settings, patch)
    path = _path(settings)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({key: getattr(settings, key) for key in EDITABLE}, indent=2), encoding="utf-8")
    except OSError:
        pass  # the choice still applies until the server restarts


def effective_provider(settings: Settings) -> str:
    provider = settings.llm_provider
    if provider == "auto":
        return "anthropic" if settings.anthropic_api_key else "rules"
    if provider == "anthropic" and not settings.anthropic_api_key:
        return "rules"
    return provider


def public_view(settings: Settings) -> dict[str, Any]:
    return {
        "provider": settings.llm_provider,
        "effective": effective_provider(settings),
        "mode": settings.agent_mode,
        "lmstudio": {
            "baseUrl": settings.lmstudio_base_url,
            "model": settings.lmstudio_model,
            "timeout": settings.lmstudio_timeout,
            "temperature": settings.lmstudio_temperature,
            "toolMode": settings.lmstudio_tool_mode,
        },
        "anthropic": {"keySet": bool(settings.anthropic_api_key), "model": settings.anthropic_model},
    }


def make_local(settings: Settings, opener: Any | None = None) -> LocalLLM:
    return LocalLLM(
        base_url=settings.lmstudio_base_url,
        model=settings.lmstudio_model,
        api_key=settings.lmstudio_api_key,
        timeout=settings.lmstudio_timeout,
        temperature=settings.lmstudio_temperature,
        max_tokens=settings.lmstudio_max_tokens,
        tool_mode=settings.lmstudio_tool_mode,
        opener=opener,
    )


_PROBE_TOOL = [
    {
        "type": "function",
        "function": {
            "name": "ping",
            "description": "Call this tool to say hello.",
            "parameters": {"type": "object", "properties": {"word": {"type": "string"}}, "required": ["word"]},
        },
    }
]


def probe(settings: Settings, base_url: str | None = None, model: str | None = None, opener: Any | None = None) -> dict[str, Any]:
    """Checks the server, lists models, and sees whether the model can call tools."""
    result: dict[str, Any] = {"ok": False, "models": [], "model": "", "toolCalling": "unknown", "latencyMs": None, "error": "", "hint": ""}
    try:
        client = LocalLLM(
            base_url=base_url or settings.lmstudio_base_url,
            model=model if model is not None else settings.lmstudio_model,
            api_key=settings.lmstudio_api_key,
            timeout=min(settings.lmstudio_timeout, 90),
            temperature=0.0,
            max_tokens=60,
            tool_mode=settings.lmstudio_tool_mode,
            opener=opener,
        )
        result["models"] = client.models()
        result["model"] = client.resolve_model()
        started = time.monotonic()
        reply = client.chat(
            [
                {"role": "system", "content": "You are a test. When asked to greet, you must call the ping tool."},
                {"role": "user", "content": "Please greet using the ping tool with word hello."},
            ],
            tools=_PROBE_TOOL,
            known_tools={"ping"},
        )
        result["latencyMs"] = int((time.monotonic() - started) * 1000)
        result["ok"] = True
        if reply.tool_calls:
            result["toolCalling"] = "native" if reply.native_tools else "text"
        else:
            result["toolCalling"] = "none"
            result["hint"] = "This model did not call the test tool. Use a tool-capable model (Qwen2.5 Instruct, Qwen3, Llama 3.1 Instruct) or set tool mode to prompt."
        if re.search(r"embed", result["model"], re.IGNORECASE):
            result["hint"] = "That looks like an embedding model. Load a chat model."
    except LocalLLMError as error:
        result["error"] = str(error)[:400]
        result["hint"] = "In LM Studio: Developer tab, load a model, then start the server (default port 1234)."
    return result


__all__ = ["effective_provider", "load_overrides", "make_local", "probe", "public_view", "update", "REPO_ROOT"]
