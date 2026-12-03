"""LLM client: live Gemini (OpenAI-compatible endpoint) or mock mode.

``MODE`` is ``"live"`` when ``LLM_API_KEY`` is set, else ``"mock"``.
Agents call ``complete()`` only — they never touch the HTTP client or
the key directly. On any provider failure, raise ``LLMError`` with a
clear message that never includes the key.
"""

import json
import os
import ssl

import httpx
from openai import OpenAI

BASE_URL = os.environ.get(
    "LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/"
)
MODEL = os.environ.get("LLM_MODEL", "gemini-3-flash-preview")

MODE = "live" if os.environ.get("LLM_API_KEY") else "mock"


class LLMError(Exception):
    """Raised when the LLM provider fails. Message never contains the key."""


def _client() -> OpenAI:
    # Build the httpx client explicitly instead of letting the OpenAI
    # client read proxy env vars: some runtimes ship a NO_PROXY list
    # with bracketed IPv6 entries (e.g. [fd8b:...::1]) that httpx
    # cannot parse, which breaks client construction outright. The
    # LLM host is never in a no-proxy list, so passing the egress
    # proxy directly with trust_env=False is equivalent here.
    # TLS: use the system default context (not certifi) so egress
    # proxies that terminate TLS with their own CA verify cleanly.
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    http_client = httpx.Client(
        proxy=proxy or None,
        trust_env=False,
        timeout=60.0,
        verify=ssl.create_default_context(),
    )
    return OpenAI(
        api_key=os.environ.get("LLM_API_KEY", ""),
        base_url=BASE_URL,
        http_client=http_client,
    )


def _live_complete(system: str, user: str, json_mode: bool) -> str:
    client = _client()
    kwargs = {"model": MODEL, "messages": [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]}
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    try:
        resp = client.chat.completions.create(**kwargs)
    except Exception as exc:
        # Never leak the key: only the exception type / provider message.
        raise LLMError(f"LLM provider error ({type(exc).__name__}): {exc}") from exc
    content = resp.choices[0].message.content if resp.choices else None
    if not content:
        raise LLMError("LLM provider returned an empty response")
    return content


def _mock_complete(system: str, user: str, json_mode: bool) -> str:
    """Deterministic template output so the demo works without a key."""
    if json_mode:
        # Generic shape that satisfies agents expecting JSON; each agent
        # validates and falls back to its own rule-based parse anyway.
        return json.dumps({
            "skills": [],
            "experience": [],
            "education": [],
            "summary": "Mock-mode parse: no LLM key configured.",
        })
    return "Mock mode: no LLM key configured."


def complete(system: str, user: str, json_mode: bool = False) -> str:
    """Run one chat completion. Returns the reply text."""
    if MODE == "live":
        return _live_complete(system, user, json_mode)
    return _mock_complete(system, user, json_mode)
