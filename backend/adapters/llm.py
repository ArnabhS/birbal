"""Optional LLM: Gemini first, then Groq, then OpenRouter; None when none is set.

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
# Gemini's OpenAI-compatible endpoint: same client as OpenRouter, no extra package.
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
DEFAULT_TIMEOUT_SECONDS = 4.0


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def gemini_configured() -> bool:
    return bool(_env("GEMINI_API_KEY") and _env("GEMINI_MODEL"))


def groq_configured() -> bool:
    return bool(_env("GROQ_API_KEY") and _env("GROQ_MODEL"))


def openrouter_configured() -> bool:
    return bool(_env("OPENROUTER_API_KEY") and _env("OPENROUTER_MODEL"))


def llm_available() -> bool:
    return gemini_configured() or groq_configured() or openrouter_configured()


# Fallback order (decided 29 Nov 2026): Gemini's free tier first, then Groq, then OpenRouter.
_ORDER = (("gemini", gemini_configured), ("groq", groq_configured), ("openrouter", openrouter_configured))


def provider_name() -> str | None:
    """The configured providers in order, joined: "gemini+groq+openrouter"."""
    names = [name for name, configured in _ORDER if configured()]
    return "+".join(names) or None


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


_gemini_class = None


def gemini_chat_class():
    """ChatOpenAI that keeps Gemini's thought signatures. Gemini 3 models attach one to
    each tool call (`extra_content.google.thought_signature`) and reject the follow-up
    request (400) if it isn't sent back; langchain-openai 0.3 keeps it on the message
    it received but drops it when building the next request. This puts it back."""
    global _gemini_class
    if _gemini_class is None:
        from langchain_core.messages import AIMessage
        from langchain_openai import ChatOpenAI

        class GeminiChat(ChatOpenAI):
            def _get_request_payload(self, input_, *, stop=None, **kwargs):
                payload = super()._get_request_payload(input_, stop=stop, **kwargs)
                extras = {}
                for message in self._convert_input(input_).to_messages():
                    if isinstance(message, AIMessage):
                        for raw in message.additional_kwargs.get("tool_calls") or []:
                            if raw.get("id") and raw.get("extra_content"):
                                extras[raw["id"]] = raw["extra_content"]
                for message in payload.get("messages", []):
                    for call in message.get("tool_calls") or []:
                        if call.get("id") in extras:
                            call["extra_content"] = extras[call["id"]]
                return payload

        _gemini_class = GeminiChat
    return _gemini_class


def _gemini():
    model = _env("GEMINI_MODEL")
    # Gemini 3 models think before answering by default, which took 4-7 s to the first
    # word in testing (8 Dec 2026); "low" is accepted by every Gemini 3 model. Older
    # models are left alone: 2.5 Flash-Lite doesn't think unless asked.
    effort = "low" if model.startswith("gemini-3") else None
    return gemini_chat_class()(model=model, api_key=_env("GEMINI_API_KEY"),
                               base_url=GEMINI_BASE_URL, temperature=0, max_retries=0,
                               timeout=timeout_seconds(), streaming=True, reasoning_effort=effort)


def _openrouter():
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(model=_env("OPENROUTER_MODEL"), api_key=_env("OPENROUTER_API_KEY"),
                      base_url=OPENROUTER_BASE_URL, temperature=0, max_retries=0,
                      timeout=timeout_seconds(), streaming=True)


def chat_models() -> list[tuple[str, object]]:
    """Configured providers in fallback order: Gemini, Groq, OpenRouter.

    The agent tries them in turn, streaming, and moves to the next on a timeout,
    rate limit or server error before any output (see agent.stream_answer)."""
    models: list[tuple[str, object]] = []
    builders = {"gemini": _gemini, "groq": _groq, "openrouter": _openrouter}
    for name, configured in _ORDER:
        build = builders[name]
        if not configured():
            continue
        try:
            models.append((name, build()))
        except Exception as err:  # package missing or bad settings: skip, don't crash
            log.warning("llm provider %s unavailable: %s", name, type(err).__name__)
    return models


def get_chat_model():
    """The first configured provider with the others as fallbacks, or None."""
    models = [m for _, m in chat_models()]
    if not models:
        return None
    return models[0].with_fallbacks(models[1:]) if len(models) > 1 else models[0]
