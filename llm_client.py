"""
phys.csv — LLM Client
Single Groq client used by all pipeline stages.
Groq is OpenAI-compatible — same SDK, different base_url.
"""

import os
import re as _re
from openai import OpenAI

# --- Model aliases ---
MODEL_HEAVY = "openai/gpt-oss-120b"   # physics knowledge, math reasoning, science
MODEL_AGENT = "qwen/qwen3.8-27b"      # agentic chain planning, structured JSON
MODEL_LIGHT = "openai/gpt-oss-20b"    # kept for reference

# Thinking models use max_completion_tokens instead of max_tokens
# and may emit <think>...</think> blocks in their response
_THINKING_MODELS = {MODEL_AGENT}

_client: OpenAI | None = None


def get_client() -> OpenAI:
    """Lazy-init singleton Groq client."""
    global _client
    if _client is None:
        api_key = os.environ.get("GROQ_API_KEY")
        if not api_key:
            raise EnvironmentError("GROQ_API_KEY not set. Add it to your .env file.")
        _client = OpenAI(
            api_key=api_key,
            base_url="https://api.groq.com/openai/v1",
        )
    return _client


def chat(
    system: str,
    user: str,
    model: str = MODEL_HEAVY,
    max_tokens: int = 4096,
    temperature: float = 0.0,
    max_retries: int = 5,
) -> str:
    """
    Single-turn chat call. Returns the assistant's reply as a plain string.
    Low temperature default — we want deterministic physics outputs.
    Retries up to max_retries times on 429 rate-limit errors with
    exponential backoff (5s → 10s → 20s → 40s, capped at 60s).

    Transparently handles thinking models (Qwen3.8) — uses
    max_completion_tokens instead of max_tokens and strips <think> blocks.
    """
    import time
    client = get_client()
    is_thinking = model in _THINKING_MODELS

    for attempt in range(1, max_retries + 1):
        try:
            create_kwargs = {
                "model": model,
                "temperature": temperature,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user",   "content": user},
                ],
            }
            if is_thinking:
                create_kwargs["max_completion_tokens"] = max_tokens
            else:
                create_kwargs["max_tokens"] = max_tokens

            response = client.chat.completions.create(**create_kwargs)
            content = (response.choices[0].message.content or "").strip()

            # Strip thinking blocks from reasoning models
            if is_thinking and "<think>" in content:
                content = _re.sub(r'<think>[\s\S]*?</think>', '', content).strip()

            if not content:
                if attempt < max_retries:
                    time.sleep(1)
                    continue
                raise ValueError("Empty LLM response.")
            return content
        except Exception as e:
            err = str(e).lower()
            if "429" in err or "rate_limit" in err:
                if attempt == max_retries:
                    raise
                wait = min(5 * (2 ** (attempt - 1)), 60)
                print(f"  [LLM] Rate limit hit — backing off {wait}s "
                      f"(attempt {attempt}/{max_retries})...")
                time.sleep(wait)
            elif attempt < max_retries:
                print(f"  [LLM] Transient error (attempt {attempt}): {e}")
                time.sleep(2)
            else:
                raise
    raise RuntimeError(f"Chat call failed after {max_retries} attempts.")
