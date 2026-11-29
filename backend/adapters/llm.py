"""Optional LLM: OpenRouter primary, Groq fallback, None when neither is set.

A provider counts as configured only when both its key and its model name are
set (model names stay in env vars; nothing is hard-coded). SDKs are imported
here, inside functions, so a missing key or package never breaks startup.

The LLM only extracts terms or chooses tools. It never computes or states a
number: see backend/agent.py.
"""

from __future__ import annotations

import logging
import os

log = logging.getLogger("birbal.llm")

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_TIMEOUT_SECONDS = 4.0


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def groq_configured() -> bool:
    return bool(_env("GROQ_API_KEY") and _env("GROQ_MODEL"))


def openrouter_configured() -> bool:
    return bool(_env("OPENROUTER_API_KEY") and _env("OPENROUTER_MODEL"))


def llm_available() -> bool:
    return groq_configured() or openrouter_configured()


def provider_name() -> str | None:
    groq, openrouter = groq_configured(), openrouter_configured()
    if groq and openrouter:
        return "openrouter+groq"
    return "openrouter" if openrouter else "groq" if groq else None


def timeout_seconds() -> float:
    try:
        value = float(_env("LLM_TIMEOUT_SECONDS") or DEFAULT_TIMEOUT_SECONDS)
    except ValueError:
        return DEFAULT_TIMEOUT_SECONDS
    return value if value > 0 else DEFAULT_TIMEOUT_SECONDS


def _groq():
    from langchain_groq import ChatGroq

    model = _env("GROQ_MODEL")
    # gpt-oss models reason before answering; "low" keeps the first token fast
    # (measured ~0.3-0.5 s on Groq vs ~0.4-0.6 s at the default).
    extra = {"reasoning_effort": "low"} if model.startswith("openai/gpt-oss") else {}
    return ChatGroq(model=model, api_key=_env("GROQ_API_KEY"), temperature=0,
                    max_retries=0, timeout=timeout_seconds(), streaming=True, model_kwargs=extra)


def _openrouter():
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(model=_env("OPENROUTER_MODEL"), api_key=_env("OPENROUTER_API_KEY"),
                      base_url=OPENROUTER_BASE_URL, temperature=0, max_retries=0,
                      timeout=timeout_seconds(), streaming=True)


def chat_models() -> list[tuple[str, object]]:
    """Configured providers in fallback order: [("openrouter", model), ("groq", model)].
    OpenRouter first (decided 29 Nov 2026: Groq's answers were weaker), Groq as backup.

    The agent tries them in turn, streaming, and moves to the next on a timeout,
    rate limit or server error before any output (see agent.stream_answer)."""
    models: list[tuple[str, object]] = []
    for name, configured, build in (("openrouter", openrouter_configured, _openrouter),
                                    ("groq", groq_configured, _groq)):
        if not configured():
            continue
        try:
            models.append((name, build()))
        except Exception as err:  # package missing or bad settings: skip, don't crash
            log.warning("llm provider %s unavailable: %s", name, type(err).__name__)
    return models


def get_chat_model():
    """OpenRouter with Groq as fallback, whichever one is set, or None."""
    models = [m for _, m in chat_models()]
    if not models:
        return None
    return models[0].with_fallbacks(models[1:]) if len(models) > 1 else models[0]
