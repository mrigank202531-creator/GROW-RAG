from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import requests

from src.config import load_config


class LLMNotConfiguredError(RuntimeError):
    pass


def _get_provider_settings(config: dict[str, Any]) -> dict[str, Any]:
    llm = config.get("llm", {})
    return {
        "provider": (llm.get("provider") or "groq").lower(),
        "model_env": llm.get("model_env", "GROQ_MODEL"),
        "api_key_env": llm.get("api_key_env", "GROQ_API_KEY"),
        "temperature": float(llm.get("temperature", 0.1)),
        "max_tokens": int(llm.get("max_tokens", 300)),
    }


def _generate_gemini(prompt: str, *, model: str, api_key: str, temperature: float, max_tokens: int) -> str:
    # Use Gemini API (Google AI Studio) REST endpoint. Model/key are provided via env config.
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    headers = {"Content-Type": "application/json"}
    params = {"key": api_key}
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": max_tokens,
        },
    }
    resp = requests.post(url, headers=headers, params=params, json=payload, timeout=30)
    if resp.status_code != 200:
        raise RuntimeError(f"Gemini API error {resp.status_code}: {resp.text[:300]}")
    data = resp.json()
    candidates = data.get("candidates") or []
    if not candidates:
        raise RuntimeError(f"Gemini API returned no candidates: {str(data)[:300]}")
    parts = (((candidates[0] or {}).get("content") or {}).get("parts") or [])
    text = "".join(part.get("text", "") for part in parts if isinstance(part, dict)).strip()
    if not text:
        raise RuntimeError(f"Gemini API returned empty text: {str(data)[:300]}")
    return text


def generate_answer(prompt: str, config_path: str | Path = "config/app.json") -> str:
    config = load_config(config_path)
    settings = _get_provider_settings(config)
    provider = settings["provider"]
    model = os.getenv(settings["model_env"], "").strip()
    api_key = os.getenv(settings["api_key_env"], "").strip()

    if not model or not api_key:
        raise LLMNotConfiguredError(
            f"LLM not configured. Set {settings['api_key_env']} and {settings['model_env']} in environment/.env."
        )

    if provider == "groq":
        try:
            from groq import Groq  # type: ignore
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError("groq SDK is required for Groq provider. Install dependencies from requirements.txt.") from exc

        client = Groq(api_key=api_key)
        resp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": "You answer only with factual, grounded responses."},
                {"role": "user", "content": prompt},
            ],
            temperature=settings["temperature"],
            max_tokens=settings["max_tokens"],
        )
        content = resp.choices[0].message.content if resp.choices else ""
        return (content or "").strip()

    if provider == "gemini":
        return _generate_gemini(
            prompt,
            model=model,
            api_key=api_key,
            temperature=settings["temperature"],
            max_tokens=settings["max_tokens"],
        )

    raise RuntimeError(f"Unsupported LLM provider configured: {provider}")
