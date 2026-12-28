"""Universal BYOK (Bring Your Own Key) AI Agent & Model Auto-Detector for LibreOffice AI Copilot.

Users can paste ANY API key (and optional custom endpoint URL) to connect:
- OpenAI, Anthropic Claude, Google Gemini, Groq, OpenRouter, xAI Grok
- Hugging Face Inference, Perplexity, DeepSeek, Mistral, Together AI, Fireworks
- Local Ollama, LM Studio, vLLM, or any OpenAI-compatible /v1 endpoint

Calls are sent directly from the user's computer over HTTPS/localhost; keys and
prompts never pass through the extension publisher's server.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

PROVIDER_SPECS: dict[str, dict[str, Any]] = {
    "openai": {
        "label": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "protocol": "openai",
        "default_models": ["gpt-4o-mini", "gpt-4o", "o3-mini"],
    },
    "anthropic": {
        "label": "Anthropic Claude",
        "base_url": "https://api.anthropic.com/v1",
        "protocol": "anthropic",
        "default_models": ["claude-3-5-haiku-latest", "claude-3-7-sonnet-latest"],
    },
    "gemini": {
        "label": "Google Gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "protocol": "gemini",
        "default_models": ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"],
    },
    "groq": {
        "label": "Groq",
        "base_url": "https://api.groq.com/openai/v1",
        "protocol": "openai",
        "default_models": ["llama-3.3-70b-versatile", "llama-3.1-8b-instant", "mixtral-8x7b-32768"],
    },
    "openrouter": {
        "label": "OpenRouter",
        "base_url": "https://openrouter.ai/api/v1",
        "protocol": "openai",
        "default_models": ["openai/gpt-4o-mini", "anthropic/claude-3.5-sonnet", "google/gemini-2.5-flash"],
    },
    "xai": {
        "label": "xAI Grok",
        "base_url": "https://api.x.ai/v1",
        "protocol": "openai",
        "default_models": ["grok-3-mini", "grok-3"],
    },
    "huggingface": {
        "label": "Hugging Face Inference",
        "base_url": "https://router.huggingface.co/v1",
        "protocol": "openai",
        "default_models": ["meta-llama/Llama-3.2-3B-Instruct", "Qwen/Qwen2.5-7B-Instruct"],
    },
    "perplexity": {
        "label": "Perplexity",
        "base_url": "https://api.perplexity.ai",
        "protocol": "openai",
        "default_models": ["sonar", "sonar-pro"],
    },
    "deepseek": {
        "label": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "protocol": "openai",
        "default_models": ["deepseek-chat", "deepseek-reasoner"],
    },
    "mistral": {
        "label": "Mistral AI",
        "base_url": "https://api.mistral.ai/v1",
        "protocol": "openai",
        "default_models": ["mistral-small-latest", "mistral-large-latest"],
    },
    "together": {
        "label": "Together AI",
        "base_url": "https://api.together.xyz/v1",
        "protocol": "openai",
        "default_models": ["meta-llama/Llama-3.3-70B-Instruct-Turbo", "Qwen/Qwen2.5-7B-Instruct-Turbo"],
    },
    "fireworks": {
        "label": "Fireworks AI",
        "base_url": "https://api.fireworks.ai/inference/v1",
        "protocol": "openai",
        "default_models": ["accounts/fireworks/models/llama-v3p3-70b-instruct"],
    },
    "ollama": {
        "label": "Local Ollama",
        "base_url": "http://localhost:11434",
        "protocol": "ollama",
        "default_models": ["llama3.2:1b", "llama3.2:3b", "qwen2.5:3b"],
    },
    "custom": {
        "label": "Custom OpenAI-Compatible",
        "base_url": "http://localhost:1234/v1",
        "protocol": "openai",
        "default_models": ["default"],
    },
}


def detect_provider(api_key: str = "", base_url: str = "") -> dict[str, Any]:
    """Recognize which AI provider/agent an API key or endpoint URL belongs to."""
    key = (api_key or "").strip()
    url = (base_url or "").strip()
    low_url = url.lower()

    provider_id = "custom"
    if url:
        for pid, spec in PROVIDER_SPECS.items():
            host = spec["base_url"].split("//", 1)[-1].split("/", 1)[0]
            if host in low_url:
                provider_id = pid
                break
        else:
            if ":11434" in low_url or "ollama" in low_url:
                provider_id = "ollama"
            elif "anthropic" in low_url:
                provider_id = "anthropic"
            elif "generativelanguage.googleapis" in low_url or "gemini" in low_url:
                provider_id = "gemini"
            elif "deepseek" in low_url:
                provider_id = "deepseek"
            elif "mistral" in low_url:
                provider_id = "mistral"
            elif "together" in low_url:
                provider_id = "together"
            elif "fireworks" in low_url:
                provider_id = "fireworks"

    if provider_id == "custom" and key:
        if key.startswith("sk-ant-"):
            provider_id = "anthropic"
        elif key.startswith("sk-or-v1-") or key.startswith("sk-or-"):
            provider_id = "openrouter"
        elif key.startswith("AIza"):
            provider_id = "gemini"
        elif key.startswith("gsk_"):
            provider_id = "groq"
        elif key.startswith("xai-"):
            provider_id = "xai"
        elif key.startswith("hf_"):
            provider_id = "huggingface"
        elif key.startswith("pplx-"):
            provider_id = "perplexity"
        elif key.startswith("fw_"):
            provider_id = "fireworks"
        elif key.startswith("sk-proj-") or key.startswith("sk-"):
            provider_id = "openai"

    spec = PROVIDER_SPECS[provider_id]
    return {
        "provider": provider_id,
        "label": spec["label"],
        "protocol": spec["protocol"],
        "base_url": url.rstrip("/") if url else spec["base_url"],
        "default_models": list(spec["default_models"]),
    }


def verify_and_discover_models(api_key: str = "", base_url: str = "") -> tuple[bool, dict[str, Any], list[str], str]:
    """Probe the detected provider to verify the key/endpoint and list available models."""
    info = detect_provider(api_key, base_url)
    proto = info["protocol"]
    base = info["base_url"].rstrip("/")
    key = (api_key or "").strip()

    try:
        if proto == "ollama":
            req = urllib.request.Request(f"{base}/api/tags", method="GET")
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            models = [m["name"] for m in data.get("models", []) if m.get("name")] or info["default_models"]
            return True, info, models, f"Connected to {info['label']} ({len(models)} models found)."

        if proto == "gemini":
            req = urllib.request.Request(f"{base}/models?key={key}", method="GET")
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            models = [
                m["name"].replace("models/", "")
                for m in data.get("models", [])
                if "generateContent" in (m.get("supportedGenerationMethods") or [])
            ]
            models = models[:20] or info["default_models"]
            return True, info, models, f"Verified {info['label']} key ({len(models)} models)."

        if proto == "anthropic":
            req = urllib.request.Request(
                f"{base}/models",
                headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            models = [m["id"] for m in data.get("data", []) if m.get("id")] or info["default_models"]
            return True, info, models[:20], f"Verified {info['label']} key ({len(models)} models)."

        # OpenAI & OpenAI-compatible (Groq, OpenRouter, xAI, DeepSeek, Mistral, HuggingFace, LM Studio, vLLM)
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        models_url = f"{base}/models" if base.endswith("/v1") or base.endswith("/api/v1") else f"{base}/v1/models"
        req = urllib.request.Request(models_url, headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        raw_list = data.get("data") if isinstance(data, dict) else data
        models = [m["id"] for m in (raw_list or []) if isinstance(m, dict) and m.get("id")]
        models = models[:25] or info["default_models"]
        return True, info, models, f"Verified {info['label']} ({len(models)} models)."
    except urllib.error.HTTPError as he:
        body = he.read().decode("utf-8", errors="ignore")[:120]
        return False, info, info["default_models"], f"{info['label']} HTTP {he.code}: {body}"
    except Exception as exc:
        return False, info, info["default_models"], f"{info['label']} check failed: {exc}"


def call_byok_chat(
    api_key: str,
    base_url: str,
    model: str,
    system_prompt: str,
    user_message: str,
    json_mode: bool = False,
) -> str:
    """Execute a direct client-side chat completion against any supported provider."""
    info = detect_provider(api_key, base_url)
    proto = info["protocol"]
    base = info["base_url"].rstrip("/")
    key = (api_key or "").strip()
    chosen_model = (model or info["default_models"][0]).strip()

    if proto == "ollama":
        payload: dict[str, Any] = {
            "model": chosen_model,
            "stream": False,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
        }
        if json_mode:
            payload["format"] = "json"
        req = urllib.request.Request(
            f"{base}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=150) as resp:
            return json.loads(resp.read().decode("utf-8"))["message"]["content"]

    if proto == "anthropic":
        payload = {
            "model": chosen_model,
            "max_tokens": 2048,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_message}],
        }
        req = urllib.request.Request(
            f"{base}/messages",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-api-key": key,
                "anthropic-version": "2023-06-01",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=150) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return "".join(blk.get("text", "") for blk in data.get("content", []) if blk.get("type") == "text")

    if proto == "gemini":
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_message}]}],
        }
        if json_mode:
            payload["generationConfig"] = {"responseMimeType": "application/json"}
        req = urllib.request.Request(
            f"{base}/models/{chosen_model}:generateContent?key={key}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=150) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["candidates"][0]["content"]["parts"][0]["text"]

    # OpenAI & OpenAI-compatible
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    chat_url = f"{base}/chat/completions" if (base.endswith("/v1") or base.endswith("/api/v1") or "perplexity.ai" in base) else f"{base}/v1/chat/completions"
    payload = {
        "model": chosen_model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
    }
    if json_mode and info["provider"] in ("openai", "groq", "openrouter", "deepseek", "mistral"):
        payload["response_format"] = {"type": "json_object"}
    req = urllib.request.Request(
        chat_url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=150) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"]
