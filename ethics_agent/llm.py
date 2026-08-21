"""
Optional LLM layer on top of the rule engine.

The rule engine is the source of truth for risk levels and flags. The LLM is
used to (1) catch categories the keyword engine misses in messy free text and
(2) write a policy-aware justification in the requested language.

Providers form a chain built from the configured keys (ETHICS_LLM_PROVIDER can
force which one comes first):

    gemini     GEMINI_API_KEY      default model: gemini-3.5-flash
    groq       GROQ_API_KEY        default model: openai/gpt-oss-120b
    none       —                   rule engine only

If the primary provider hits its quota (429 / RESOURCE_EXHAUSTED) the call
falls through to the next one for the rest of the process. Override the
primary model with ETHICS_LLM_MODEL. If no provider works `enrich()` returns
None and the app falls back to the engine output alone.
"""
from __future__ import annotations

import json
import os
import time

from dotenv import load_dotenv

from .engine import Analysis

load_dotenv()  # reads .env from the project root if present

SYSTEM = """You are a senior ethics & compliance auditor for SOCAR Türkiye.
You receive an employee's free-text declaration plus a deterministic rule-engine
analysis based on the company's A–H risk criteria (gift value, source, timing,
frequency, intent, relationship type, business link, financial link), and the
most relevant clauses retrieved from the company's ethics policies.

Your job:
1. Check whether the engine's category is right. Only override it if the text
   clearly describes a Gift or a Conflict of Interest that the engine missed,
   or clearly is Neutral (unrelated to ethics). Never invent facts.
2. Do not change risk_level or flags — they come from policy thresholds.
3. Write a short justification (2–4 bullet sentences) in the requested language
   that cites the exact phrases from the declaration AND the policy clause ids
   (e.g. "GP-2", "CP-4") that support the decision. Only cite clauses that were
   provided; if none fit, say the decision rests on the A–H criteria.

4. "summary" is ONE sentence for the compliance officer that restates the
   situation and its risk in plain words (who, what, from whom, why it matters).
   It MUST be consistent with the given risk_level and flags — never describe a
   Medium/High/Red Flag case as harmless, and a declined or not-yet-accepted
   offer is still assessed at the risk of the offer itself. Do not mention the
   engine, the classification process, or whether a category is "correct".

Respond with JSON only, exactly this shape:
{"category": "Gift" | "Conflict" | "Neutral", "category_changed": true | false,
 "justification": ["...", "..."], "summary": "one sentence"}"""

SCHEMA = {
    "type": "object",
    "properties": {
        "category": {"type": "string", "enum": ["Gift", "Conflict", "Neutral"]},
        "category_changed": {"type": "boolean"},
        "justification": {"type": "array", "items": {"type": "string"}},
        "summary": {"type": "string"},
    },
    "required": ["category", "category_changed", "justification", "summary"],
}

DEFAULT_MODELS = {
    "groq": "openai/gpt-oss-120b",
    "gemini": "gemini-3.5-flash",
}


def _provider_chain() -> list[str]:
    """Ordered providers to try: explicit override first, then every configured key."""
    chain = []
    forced = os.getenv("ETHICS_LLM_PROVIDER", "").lower()
    if forced == "none":
        return []
    if forced in DEFAULT_MODELS:
        chain.append(forced)
    if os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"):
        chain.append("gemini")
    if os.getenv("GROQ_API_KEY"):
        chain.append("groq")
    return list(dict.fromkeys(chain))  # dedupe, keep order


CHAIN = _provider_chain()
PROVIDER = CHAIN[0] if CHAIN else "none"   # primary
MODEL = os.getenv("ETHICS_LLM_MODEL", DEFAULT_MODELS.get(PROVIDER, ""))

_clients: dict[str, object] = {}
_errors: dict[str, str] = {}
_exhausted: set[str] = set()        # providers that hit a quota this process
last_failure: str | None = None     # reason the most recent enrich() returned None
last_provider: str | None = None    # provider that produced the most recent answer


def _model_for(provider: str) -> str:
    return MODEL if provider == PROVIDER else DEFAULT_MODELS[provider]


def _get_client(provider: str = None):
    provider = provider or PROVIDER
    if provider in _clients or provider in _errors:
        return _clients.get(provider)
    try:
        if provider == "groq":
            from groq import Groq
            _clients[provider] = Groq()
        elif provider == "gemini":
            from google import genai
            _clients[provider] = genai.Client()
        else:
            _errors[provider] = "no provider configured"
    except Exception as e:
        _errors[provider] = str(e)
    return _clients.get(provider)


def available() -> bool:
    return any(_get_client(p) is not None for p in CHAIN)


def status() -> str:
    active = [p for p in CHAIN if _get_client(p) is not None]
    if not active:
        return "off (" + (_errors.get(PROVIDER) or "no provider configured") + ")"
    s = f"{active[0]} / {_model_for(active[0])}"
    if len(active) > 1:
        s += f" (fallback: {', '.join(active[1:])})"
    if _exhausted:
        s += f" — quota hit: {', '.join(sorted(_exhausted))}"
    return s


def _is_quota_error(e: Exception) -> bool:
    msg = str(e)
    return "429" in msg or "RESOURCE_EXHAUSTED" in msg or "503" in msg or "rate_limit" in msg.lower()


def _call(payload: str, provider: str) -> str:
    client = _get_client(provider)
    model = _model_for(provider)
    if provider == "groq":
        r = client.chat.completions.create(
            model=model,
            temperature=0.2,
            response_format={"type": "json_object"},
            messages=[{"role": "system", "content": SYSTEM},
                      {"role": "user", "content": payload}],
        )
        return r.choices[0].message.content
    if provider == "gemini":
        from google.genai import types
        r = client.models.generate_content(
            model=model,
            contents=payload,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM,
                temperature=0.2,
                response_mime_type="application/json",
                response_json_schema=SCHEMA,
            ),
        )
        return r.text
    raise RuntimeError("no provider")


def enrich(text: str, analysis: Analysis, lang: str = "tr",
           policies: list[dict] | None = None) -> dict | None:
    """Return {"category","category_changed","justification","summary"} or None."""
    if not available():
        return None
    lang_name = {"tr": "Turkish", "en": "English", "az": "Azerbaijani"}.get(lang, "Turkish")
    payload = json.dumps({
        "declaration": text,
        "engine_analysis": analysis.to_dict(),
        "relevant_policy_clauses": [
            {"id": p["id"], "title": p["title"], "doc": p["doc"], "text": p["text"]}
            for p in (policies or [])
        ],
        "output_language": lang_name,
    }, ensure_ascii=False)
    global last_failure, last_provider
    last_error = None
    for provider in CHAIN:
        if provider in _exhausted or _get_client(provider) is None:
            continue
        for delay in (0, 3):  # one quick retry for transient errors
            if delay:
                time.sleep(delay)
            try:
                raw = _call(payload, provider)
                start, end = raw.find("{"), raw.rfind("}") + 1
                out = json.loads(raw[start:end])
                if not isinstance(out, dict):
                    raise ValueError("LLM returned non-object JSON")
                # Groq's json_object mode doesn't enforce the schema — fill gaps from the engine
                if not out.get("summary"):
                    out["summary"] = analysis.summary
                just = out.get("justification")
                out["justification"] = [just] if isinstance(just, str) else list(just or [])
                if out.get("category") not in ("Gift", "Conflict", "Neutral"):
                    out["category"] = analysis.category
                # The LLM may escalate (Neutral → Gift/Conflict) or relabel Gift ↔ Conflict,
                # but never downgrade a rule-engine finding to Neutral: missed risks are the
                # expensive error in ethics screening. Keep its opinion as a note instead.
                if out["category"] == "Neutral" and analysis.category != "Neutral":
                    out["category"] = analysis.category
                    out["category_changed"] = False
                    out["note"] = "LLM suggested Neutral; rule-engine category kept for review."
                    out["summary"] = analysis.summary   # LLM's summary would contradict the result
                else:
                    out["category_changed"] = out["category"] != analysis.category
                out["provider"] = f"{provider} / {_model_for(provider)}"
                last_provider = provider
                return out
            except Exception as e:
                last_error = e
                if _is_quota_error(e) and "quota" in str(e).lower():
                    _exhausted.add(provider)   # daily quota: don't retry, move to next provider
                    break
    last_failure = f"{type(last_error).__name__}: {str(last_error)[:200]}" if last_error else "no provider"
    return None
