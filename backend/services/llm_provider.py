"""Multi-processor LLM provider abstraction and runtime capability detection.

Supports:
- Qualcomm Snapdragon NPU via Genie (QAIRT SDK)
- Ollama (NVIDIA CUDA, AMD ROCm/Vulkan, Apple Metal, Intel GPU, CPU)
- Microsoft Foundry Local (Qualcomm QNN NPU, Intel OpenVINO NPU, AMD XDNA NPU, DirectML, CUDA, CPU)
- Lemonade Server (AMD Ryzen AI NPU + iGPU hybrid, Vulkan GPU, CPU)
- LM Studio / llama.cpp / any OpenAI-compatible HTTP server
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import requests

from models.onnx_providers import describe_onnx_runtime
from services import genie_qwen

_GENIE_LOCK = threading.Lock()
_OVERRIDE_LOCK = threading.Lock()
_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)

VALID_PROVIDERS: frozenset[str] = frozenset({
    "auto",
    "genie",
    "ollama",
    "foundry_local",
    "lemonade",
    "openvino",
    "lmstudio",
    "llamacpp",
    "openai_compat",
    "huggingface",
})

_RUNTIME_OVERRIDE: dict[str, Any] = {}


def set_runtime_override(
    *,
    provider: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
    non_thinking: bool | None = None,
) -> dict[str, Any]:
    """Set in-process runtime overrides (used by PUT /api/runtime-config)."""
    with _OVERRIDE_LOCK:
        if provider is not None:
            normalized = provider.strip().lower()
            if normalized not in VALID_PROVIDERS:
                raise ValueError(f"Unsupported provider: {provider}")
            _RUNTIME_OVERRIDE["provider"] = normalized
        if model is not None:
            _RUNTIME_OVERRIDE["model"] = model.strip()
        if base_url is not None:
            _RUNTIME_OVERRIDE["base_url"] = base_url.strip()
        if non_thinking is not None:
            _RUNTIME_OVERRIDE["non_thinking"] = bool(non_thinking)
        return dict(_RUNTIME_OVERRIDE)


def get_runtime_override() -> dict[str, Any]:
    with _OVERRIDE_LOCK:
        return dict(_RUNTIME_OVERRIDE)


def clear_runtime_override() -> None:
    with _OVERRIDE_LOCK:
        _RUNTIME_OVERRIDE.clear()


def save_runtime_override_to_db() -> bool:
    """Persist current in-memory runtime override into SQLite RuntimeConfig (id=1)."""
    override = get_runtime_override()
    try:
        from models.db import db
        from models.tables import RuntimeConfig

        row = db.session.get(RuntimeConfig, 1)
        if row is None:
            row = RuntimeConfig(id=1)
            db.session.add(row)
        if "provider" in override:
            row.provider = override["provider"]
        if "model" in override:
            row.model = override["model"]
        if "base_url" in override:
            row.base_url = override["base_url"]
        if "non_thinking" in override:
            row.non_thinking = bool(override["non_thinking"])
        db.session.commit()
        return True
    except Exception:
        return False


def load_runtime_override_from_db() -> dict[str, Any] | None:
    """Load persisted RuntimeConfig (id=1) into memory when DB and table exist."""
    try:
        from models.db import db
        from models.tables import RuntimeConfig

        row = db.session.get(RuntimeConfig, 1)
        if row is None:
            return None
        return set_runtime_override(
            provider=row.provider,
            model=row.model,
            base_url=row.base_url,
            non_thinking=bool(row.non_thinking),
        )
    except Exception:
        return None

RUNTIME_PRESETS: dict[str, dict[str, str]] = {
    "ollama": {
        "base_url": "http://127.0.0.1:11434/v1",
        "default_model": "qwen3:4b",
        "processor_hint": "GPU/CPU via Ollama (CUDA, ROCm, Metal, Vulkan, CPU)",
    },
    "foundry_local": {
        "base_url": "http://127.0.0.1:5272/v1",
        "default_model": "qwen2.5-7b-instruct",
        "processor_hint": "Multi-vendor NPU/GPU/CPU via Microsoft Foundry Local (QNN, OpenVINO, XDNA, DirectML)",
    },
    "lemonade": {
        "base_url": "http://127.0.0.1:8000/v1",
        "default_model": "Qwen2.5-7B-Instruct-Hybrid",
        "processor_hint": "AMD Ryzen AI NPU + iGPU hybrid / CPU via Lemonade Server",
    },
    "openvino": {
        "base_url": "http://127.0.0.1:8001/v3",
        "default_model": "Qwen/Qwen2.5-7B-Instruct",
        "processor_hint": "Intel Core Ultra NPU / Arc iGPU / CPU via OpenVINO Model Server",
    },
    "lmstudio": {
        "base_url": "http://127.0.0.1:1234/v1",
        "default_model": "local-model",
        "processor_hint": "GPU/CPU via LM Studio",
    },
    "llamacpp": {
        "base_url": "http://127.0.0.1:8080/v1",
        "default_model": "local-model",
        "processor_hint": "GPU/CPU via llama.cpp server (Vulkan, CUDA, Metal, ROCm, CPU)",
    },
    "openai_compat": {
        "base_url": "http://127.0.0.1:8080/v1",
        "default_model": "local-model",
        "processor_hint": "Custom OpenAI-compatible local/remote endpoint",
    },
}

_AUTO_LOCAL_ORDER: tuple[str, ...] = (
    "foundry_local",
    "lemonade",
    "openvino",
    "ollama",
    "lmstudio",
    "llamacpp",
)


class LLMUnavailableError(RuntimeError):
    """Raised when no configured LLM backend is available or succeeds."""


@dataclass
class LLMResponse:
    """Normalized completion payload across all processor backends."""

    text: str
    provider: str
    model: str
    latency_ms: float
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    cached: bool = False
    processor_hint: str = ""


def strip_thinking_blocks(text: str) -> str:
    """Remove <think>...</think> reasoning blocks emitted by thinking-capable models."""
    if not text:
        return ""
    cleaned = _THINK_BLOCK_RE.sub("", text)
    return cleaned.strip()


def _is_loopback_url(url: str) -> bool:
    try:
        host = (urlparse(url).hostname or "").lower()
    except Exception:
        return False
    return host in ("127.0.0.1", "localhost", "::1")


def _format_chatml_prompt(messages: list[dict[str, str]]) -> str:
    """Format OpenAI-style messages into Qwen ChatML prompt text for Genie."""
    parts: list[str] = []
    for msg in messages:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        parts.append(f"<|im_start|>{role}\n{content}<|im_end|>")
    parts.append("<|im_start|>assistant\n")
    return "\n".join(parts)


class OpenAICompatibleProvider:
    """Client for OpenAI-compatible local runtimes (Ollama, Foundry Local, Lemonade, LM Studio)."""

    def __init__(
        self,
        name: str,
        base_url: str,
        model: str,
        *,
        api_key: str = "local",
        timeout_sec: float = 45.0,
        cache_size: int = 64,
        non_thinking: bool = True,
        keep_alive: str | None = None,
        processor_hint: str = "",
    ):
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout_sec = timeout_sec
        self.cache_size = max(0, int(cache_size))
        self.non_thinking = non_thinking
        self.keep_alive = keep_alive
        self.processor_hint = processor_hint or RUNTIME_PRESETS.get(name, {}).get("processor_hint", "")
        self._cache: OrderedDict[str, LLMResponse] = OrderedDict()
        self._cache_lock = threading.Lock()
        self._session = requests.Session()
        if _is_loopback_url(self.base_url):
            # Never route loopback inference traffic through corporate HTTP proxies.
            self._session.trust_env = False

    def _cache_key(
        self,
        messages: list[dict[str, str]],
        model: str,
        temperature: float,
        max_tokens: int,
        json_schema: dict[str, Any] | None,
    ) -> str:
        payload = {
            "provider": self.name,
            "base_url": self.base_url,
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "json_schema": json_schema,
            "non_thinking": self.non_thinking,
        }
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def clear_cache(self) -> None:
        with self._cache_lock:
            self._cache.clear()

    def list_models(self, timeout: float = 0.4) -> list[str]:
        """Discover loaded/installed models from /v1/models or Ollama /api/tags."""
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        try:
            resp = self._session.get(f"{self.base_url}/models", headers=headers, timeout=timeout)
            if resp.status_code == 200:
                data = resp.json()
                items = data.get("data") or []
                names = [item.get("id") for item in items if isinstance(item, dict) and item.get("id")]
                if names:
                    return names
        except Exception:
            pass

        if self.name == "ollama" or self.base_url.endswith(":11434/v1"):
            root = self.base_url[:-3] if self.base_url.endswith("/v1") else self.base_url
            try:
                resp = self._session.get(f"{root}/api/tags", timeout=timeout)
                if resp.status_code == 200:
                    models = resp.json().get("models") or []
                    return [m.get("name") for m in models if isinstance(m, dict) and m.get("name")]
            except Exception:
                pass
        return []

    def is_available(self, timeout: float = 0.35) -> bool:
        try:
            resp = self._session.get(f"{self.base_url}/models", timeout=timeout)
            if resp.status_code < 500:
                return True
        except Exception:
            pass
        if self.name == "ollama":
            root = self.base_url[:-3] if self.base_url.endswith("/v1") else self.base_url
            try:
                resp = self._session.get(f"{root}/api/tags", timeout=timeout)
                return resp.status_code == 200
            except Exception:
                pass
        return False

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 256,
        json_schema: dict[str, Any] | None = None,
        schema_name: str = "em_agent_output",
        timeout_sec: float | None = None,
    ) -> LLMResponse:
        target_model = model or self.model
        cache_key = self._cache_key(messages, target_model, temperature, max_tokens, json_schema)
        if self.cache_size > 0:
            with self._cache_lock:
                cached = self._cache.get(cache_key)
                if cached is not None:
                    self._cache.move_to_end(cache_key)
                    return LLMResponse(
                        text=cached.text,
                        provider=cached.provider,
                        model=cached.model,
                        latency_ms=0.0,
                        prompt_tokens=cached.prompt_tokens,
                        completion_tokens=cached.completion_tokens,
                        cached=True,
                        processor_hint=cached.processor_hint,
                    )

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        is_ollama = self.name == "ollama" or self.base_url.endswith(":11434/v1")
        start = time.perf_counter()

        if is_ollama:
            root = self.base_url[:-3] if self.base_url.endswith("/v1") else self.base_url
            ollama_url = f"{root}/api/chat"
            payload: dict[str, Any] = {
                "model": target_model,
                "messages": messages,
                "stream": False,
                "options": {
                    "temperature": temperature,
                    "num_predict": max_tokens,
                },
            }
            if json_schema is not None:
                payload["format"] = json_schema
            if self.non_thinking:
                payload["think"] = False
            if self.keep_alive is not None:
                payload["keep_alive"] = self.keep_alive

            resp = self._session.post(
                ollama_url,
                json=payload,
                headers=headers,
                timeout=timeout_sec or self.timeout_sec,
            )
            if resp.status_code == 400 and ("think" in payload or "keep_alive" in payload):
                retry_payload = {k: v for k, v in payload.items() if k not in ("think", "keep_alive")}
                resp = self._session.post(
                    ollama_url,
                    json=retry_payload,
                    headers=headers,
                    timeout=timeout_sec or self.timeout_sec,
                )
        else:
            payload = {
                "model": target_model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            if json_schema is not None:
                payload["response_format"] = {
                    "type": "json_schema",
                    "json_schema": {"name": schema_name, "strict": True, "schema": json_schema},
                }
            if self.non_thinking:
                payload["reasoning_effort"] = "none"
            if self.keep_alive is not None:
                payload["keep_alive"] = self.keep_alive

            resp = self._session.post(
                f"{self.base_url}/chat/completions",
                json=payload,
                headers=headers,
                timeout=timeout_sec or self.timeout_sec,
            )
            # Some OpenAI-compatible servers reject non-standard fields like reasoning_effort/keep_alive with 400.
            if resp.status_code == 400 and ("reasoning_effort" in payload or "keep_alive" in payload):
                retry_payload = {k: v for k, v in payload.items() if k not in ("reasoning_effort", "keep_alive")}
                resp = self._session.post(
                    f"{self.base_url}/chat/completions",
                    json=retry_payload,
                    headers=headers,
                    timeout=timeout_sec or self.timeout_sec,
                )

        resp.raise_for_status()
        data = resp.json()
        elapsed_ms = (time.perf_counter() - start) * 1000.0

        choices = data.get("choices") or []
        if choices and isinstance(choices[0], dict):
            message = choices[0].get("message") or {}
            content = message.get("content") or ""
        elif isinstance(data.get("message"), dict):
            content = data["message"].get("content") or ""
        else:
            raise ValueError(f"Invalid chat completion response from {self.name}")

        if self.non_thinking:
            content = strip_thinking_blocks(content)
        else:
            content = content.strip()

        usage = data.get("usage") or {}
        prompt_tokens = usage.get("prompt_tokens", data.get("prompt_eval_count"))
        completion_tokens = usage.get("completion_tokens", data.get("eval_count"))
        result = LLMResponse(
            text=content,
            provider=self.name,
            model=data.get("model") or target_model,
            latency_ms=round(elapsed_ms, 2),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cached=False,
            processor_hint=self.processor_hint,
        )

        if self.cache_size > 0 and result.text:
            with self._cache_lock:
                self._cache[cache_key] = result
                self._cache.move_to_end(cache_key)
                while len(self._cache) > self.cache_size:
                    self._cache.popitem(last=False)

        return result


class GenieNPUProvider:
    """Thread-safe wrapper around Qualcomm Genie (QAIRT SDK) on Snapdragon X NPU."""

    name = "genie"
    processor_hint = "Qualcomm Snapdragon NPU (Genie / QAIRT)"

    def __init__(
        self,
        bundle_dir: str | None = None,
        config_name: str | None = None,
        exe_name: str | None = None,
        timeout_sec: int | None = None,
    ):
        self.bundle_dir = bundle_dir or os.getenv("GENIE_BUNDLE_DIR", genie_qwen.GENIE_BUNDLE_DIR)
        self.config_name = config_name or os.getenv("GENIE_CONFIG_NAME", genie_qwen.GENIE_CONFIG_NAME)
        self.exe_name = exe_name or os.getenv("GENIE_EXE_NAME", genie_qwen.GENIE_EXE_NAME)
        self.timeout_sec = timeout_sec or int(os.getenv("GENIE_TIMEOUT_SEC", str(genie_qwen.GENIE_TIMEOUT_SEC)))

    def is_available(self) -> bool:
        exe_path = os.path.join(self.bundle_dir, self.exe_name)
        cfg_path = os.path.join(self.bundle_dir, self.config_name)
        return os.path.exists(exe_path) and os.path.exists(cfg_path)

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 256,
        json_schema: dict[str, Any] | None = None,
        schema_name: str = "em_agent_output",
        timeout_sec: float | None = None,
    ) -> LLMResponse:
        if not self.is_available():
            raise LLMUnavailableError(f"Genie bundle not found at {self.bundle_dir}")
        prompt = genie_qwen._ensure_utf8(_format_chatml_prompt(messages))
        start = time.perf_counter()
        with _GENIE_LOCK:
            out = genie_qwen.run_qwen_with_genie(
                prompt,
                bundle_dir=self.bundle_dir,
                config_name=self.config_name,
                exe_name=self.exe_name,
                timeout_sec=int(timeout_sec or self.timeout_sec),
            )
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        return LLMResponse(
            text=strip_thinking_blocks(out),
            provider=self.name,
            model=model or "qwen2.5-7b-genie",
            latency_ms=round(elapsed_ms, 2),
            cached=False,
            processor_hint=self.processor_hint,
        )


def _env_flag(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


class LLMRouter:
    """Routes chat completions across Genie NPU and OpenAI-compatible local runtimes."""

    def __init__(
        self,
        *,
        provider: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        timeout_sec: float | None = None,
        cache_size: int | None = None,
        non_thinking: bool | None = None,
        keep_alive: str | None = None,
    ):
        override = get_runtime_override()
        self.provider_mode = (
            provider or override.get("provider") or os.getenv("LLM_PROVIDER", "auto")
        ).strip().lower()
        raw_model = model if model is not None else override.get("model", os.getenv("LLM_MODEL", ""))
        self.model = str(raw_model).strip()
        raw_url = base_url if base_url is not None else override.get("base_url", os.getenv("LLM_BASE_URL", ""))
        self.base_url = str(raw_url).strip()
        self.timeout_sec = float(timeout_sec or os.getenv("LLM_TIMEOUT_SEC", "45"))
        self.cache_size = int(cache_size if cache_size is not None else os.getenv("LLM_CACHE_SIZE", "64"))
        if non_thinking is not None:
            self.non_thinking = non_thinking
        elif "non_thinking" in override:
            self.non_thinking = bool(override["non_thinking"])
        else:
            self.non_thinking = _env_flag("LLM_NON_THINKING", True)
        self.keep_alive = keep_alive if keep_alive is not None else os.getenv("LLM_KEEP_ALIVE")
        self._genie = GenieNPUProvider()
        self._clients: dict[str, OpenAICompatibleProvider] = {}

    def _get_client(self, preset_name: str, *, base_url: str | None = None, model: str | None = None) -> OpenAICompatibleProvider:
        preset = RUNTIME_PRESETS.get(preset_name, RUNTIME_PRESETS["openai_compat"])
        resolved_url = (base_url or self.base_url or preset["base_url"]).rstrip("/")
        resolved_model = model or self.model or preset["default_model"]
        cache_key = f"{preset_name}|{resolved_url}|{resolved_model}"
        if cache_key not in self._clients:
            self._clients[cache_key] = OpenAICompatibleProvider(
                name=preset_name,
                base_url=resolved_url,
                model=resolved_model,
                api_key=os.getenv("LLM_API_KEY", "local"),
                timeout_sec=self.timeout_sec,
                cache_size=self.cache_size,
                non_thinking=self.non_thinking,
                keep_alive=self.keep_alive,
                processor_hint=preset["processor_hint"],
            )
        return self._clients[cache_key]

    def _resolve_model_for_client(self, client: OpenAICompatibleProvider) -> str:
        if self.model:
            return self.model
        discovered = client.list_models(timeout=0.35)
        if discovered:
            if client.model in discovered:
                return client.model
            return discovered[0]
        return client.model

    def _candidates(self) -> list[Any]:
        mode = self.provider_mode
        if mode == "huggingface":
            return []
        if mode == "genie":
            return [self._genie]
        if mode in RUNTIME_PRESETS:
            return [self._get_client(mode)]

        # Auto mode: Genie NPU -> explicit LLM_BASE_URL -> reachable local servers.
        if _env_flag("LLM_DISABLE_AUTO_PROBE", False):
            return [self._genie] if self._genie.is_available() else []

        candidates: list[Any] = []
        if self._genie.is_available():
            candidates.append(self._genie)
        if self.base_url:
            candidates.append(self._get_client("openai_compat", base_url=self.base_url))
        for preset_name in _AUTO_LOCAL_ORDER:
            client = self._get_client(preset_name, base_url=RUNTIME_PRESETS[preset_name]["base_url"])
            if client.is_available(timeout=0.25):
                candidates.append(client)
        return candidates

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 256,
        json_schema: dict[str, Any] | None = None,
        schema_name: str = "em_agent_output",
        timeout_sec: float | None = None,
    ) -> LLMResponse:
        candidates = self._candidates()
        if not candidates:
            raise LLMUnavailableError(f"No LLM backend available for mode={self.provider_mode!r}")

        errors: list[str] = []
        for backend in candidates:
            try:
                chosen_model = model
                if chosen_model is None and isinstance(backend, OpenAICompatibleProvider):
                    chosen_model = self._resolve_model_for_client(backend)
                return backend.chat(
                    messages,
                    model=chosen_model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    json_schema=json_schema,
                    schema_name=schema_name,
                    timeout_sec=timeout_sec,
                )
            except Exception as exc:
                errors.append(f"{backend.name}: {exc}")
                continue

        raise LLMUnavailableError("All LLM backends failed: " + "; ".join(errors))


def get_llm_router() -> LLMRouter:
    """Create an LLMRouter reflecting current environment configuration."""
    return LLMRouter()


def _detect_torch_accelerators() -> dict[str, bool]:
    """Check CUDA/MPS safely even when torch is mocked in lightweight test environments."""
    info = {"cuda": False, "mps": False}
    try:
        import torch

        cuda = getattr(torch, "cuda", None)
        is_avail = getattr(cuda, "is_available", None)
        if callable(is_avail):
            res = is_avail()
            if isinstance(res, bool):
                info["cuda"] = res
        mps_backend = getattr(getattr(torch, "backends", None), "mps", None)
        mps_avail = getattr(mps_backend, "is_available", None)
        if callable(mps_avail):
            res = mps_avail()
            if isinstance(res, bool):
                info["mps"] = res
    except Exception:
        pass
    return info


def detect_runtime_capabilities(probe_local_servers: bool = True) -> dict[str, Any]:
    """Report available LLM servers, Genie NPU, ONNX Execution Providers, and Torch accelerators."""
    genie = GenieNPUProvider()
    local_servers: dict[str, dict[str, Any]] = {}

    for name in _AUTO_LOCAL_ORDER:
        preset = RUNTIME_PRESETS[name]
        entry: dict[str, Any] = {
            "base_url": preset["base_url"],
            "processor_hint": preset["processor_hint"],
            "available": False,
            "models": [],
        }
        if probe_local_servers and not _env_flag("LLM_DISABLE_AUTO_PROBE", False):
            client = OpenAICompatibleProvider(name, preset["base_url"], preset["default_model"])
            if client.is_available(timeout=0.25):
                entry["available"] = True
                entry["models"] = client.list_models(timeout=0.35)
        local_servers[name] = entry

    override = get_runtime_override()
    active_provider = override.get("provider") or os.getenv("LLM_PROVIDER", "auto")
    active_model = override.get("model") if "model" in override else os.getenv("LLM_MODEL", "")
    active_base_url = override.get("base_url") if "base_url" in override else os.getenv("LLM_BASE_URL", "")
    active_non_thinking = (
        bool(override["non_thinking"])
        if "non_thinking" in override
        else _env_flag("LLM_NON_THINKING", True)
    )

    return {
        "llm_config": {
            "provider": active_provider,
            "model": active_model,
            "base_url": active_base_url,
            "non_thinking": active_non_thinking,
        },
        "genie_npu": {
            "available": genie.is_available(),
            "bundle_dir": genie.bundle_dir,
        },
        "local_servers": local_servers,
        "onnx_runtime": describe_onnx_runtime(),
        "torch_accelerators": _detect_torch_accelerators(),
    }


def discover_provider_models(
    provider: str = "auto",
    base_url: str = "",
    *,
    timeout: float = 0.6,
) -> dict[str, Any]:
    """Probe a specific runtime provider (or all local servers in auto mode) for installed models."""
    normalized = (provider or "auto").strip().lower()
    if normalized not in VALID_PROVIDERS:
        raise ValueError(f"Unsupported provider: {provider}")

    override_url = (base_url or "").strip()

    if normalized == "genie":
        genie = GenieNPUProvider()
        avail = genie.is_available()
        return {
            "provider": "genie",
            "base_url": genie.bundle_dir,
            "available": avail,
            "models": ["qwen2.5-7b-genie"] if avail else [],
            "processor_hint": genie.processor_hint,
        }

    if normalized == "huggingface":
        return {
            "provider": "huggingface",
            "base_url": "",
            "available": True,
            "models": ["Qwen/Qwen2.5-1.5B-Instruct"],
            "processor_hint": "Local PyTorch / Transformers fallback",
        }

    if normalized == "auto":
        models: list[str] = []
        any_avail = False
        if not _env_flag("LLM_DISABLE_AUTO_PROBE", False):
            for preset_name in _AUTO_LOCAL_ORDER:
                preset = RUNTIME_PRESETS[preset_name]
                client = OpenAICompatibleProvider(preset_name, preset["base_url"], preset["default_model"])
                if client.is_available(timeout=min(timeout, 0.35)):
                    any_avail = True
                    for m in client.list_models(timeout=timeout):
                        if m not in models:
                            models.append(m)
        genie = GenieNPUProvider()
        if genie.is_available():
            any_avail = True
            if "qwen2.5-7b-genie" not in models:
                models.insert(0, "qwen2.5-7b-genie")
        return {
            "provider": "auto",
            "base_url": override_url,
            "available": any_avail,
            "models": models,
            "processor_hint": "Auto (Genie NPU -> Foundry Local / Lemonade / OpenVINO / Ollama / LM Studio / llama.cpp)",
        }

    preset = RUNTIME_PRESETS[normalized]
    target_url = (override_url or preset["base_url"]).rstrip("/")
    client = OpenAICompatibleProvider(
        normalized,
        target_url,
        preset["default_model"],
        api_key=os.getenv("LLM_API_KEY", "local"),
        processor_hint=preset["processor_hint"],
    )
    available = client.is_available(timeout=timeout)
    models = client.list_models(timeout=timeout) if available else []
    return {
        "provider": normalized,
        "base_url": target_url,
        "available": available,
        "models": models,
        "processor_hint": preset["processor_hint"],
    }


def test_runtime_connection(
    *,
    provider: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
    non_thinking: bool | None = None,
    timeout_sec: float = 15.0,
) -> dict[str, Any]:
    """Run a lightweight 1-line completion test against the requested runtime configuration."""
    if provider is not None:
        normalized = str(provider).strip().lower()
        if normalized not in VALID_PROVIDERS:
            raise ValueError(f"Unsupported provider: {provider}")
        provider = normalized

    router = LLMRouter(
        provider=provider,
        model=model,
        base_url=base_url,
        non_thinking=non_thinking,
        cache_size=0,
        timeout_sec=timeout_sec,
    )
    try:
        resp = router.chat(
            [
                {"role": "system", "content": "Reply with exactly: OK"},
                {"role": "user", "content": "Health check ping."},
            ],
            temperature=0.0,
            max_tokens=16,
            timeout_sec=timeout_sec,
        )
        return {
            "success": True,
            "provider": resp.provider,
            "model": resp.model,
            "latency_ms": resp.latency_ms,
            "processor_hint": resp.processor_hint,
            "reply": (resp.text or "").strip()[:120],
        }
    except Exception as exc:
        return {
            "success": False,
            "provider": router.provider_mode,
            "model": router.model,
            "error": str(exc),
        }
