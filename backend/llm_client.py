"""Unified Groq client — one model for all layers."""
import os, time, re, json
from groq import Groq

GROQ_KEY = os.getenv("GROQ_API_KEY", "")
MODEL    = "openai/gpt-oss-120b"

_client = None

def _get() -> Groq:
    global _client
    if _client is None:
        if not GROQ_KEY:
            raise RuntimeError("GROQ_API_KEY not set in .env")
        _client = Groq(api_key=GROQ_KEY)
    return _client


def call(system: str, user: str, max_retries: int = 3, temperature: float = 0.1) -> str:
    for attempt in range(1, max_retries + 1):
        try:
            resp = _get().chat.completions.create(
                model=MODEL,
                messages=[{"role": "system", "content": system},
                           {"role": "user",   "content": user}],
                temperature=temperature,
                max_tokens=8192,
            )
            return resp.choices[0].message.content or ""
        except Exception as e:
            err = str(e)
            if "429" in err or "rate_limit" in err.lower():
                time.sleep(min(60 * attempt, 120))
            elif attempt < max_retries:
                time.sleep(2 ** attempt)
            else:
                raise
    return ""


def parse_json(text: str) -> dict | list | None:
    if not text:
        return None
    text = re.sub(r"^```(?:json)?\s*", "", text.strip())
    text = re.sub(r"\s*```$", "", text).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    for pat in [r"\{[\s\S]*\}", r"\[[\s\S]*\]"]:
        m = re.search(pat, text)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                pass
    return None
