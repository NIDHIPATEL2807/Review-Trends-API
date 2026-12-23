"""Tone + sentiment inference via an LLM (Groq default, Gemini optional).

If no API key is configured for the selected provider, falls back to a simple
stars-based heuristic so the app still runs end to end.
"""

import json
import logging

from app.config import settings

logger = logging.getLogger(__name__)

# Constrained vocabularies keep the LLM output consistent and easy to store.
_SENTIMENTS = {"positive", "negative", "neutral"}

_PROMPT = (
    "You analyze product/service reviews. Given the review text and its star "
    "rating (1-10, where 10 is best), respond with ONLY a compact JSON object "
    'of the form {{"tone": "<one word>", "sentiment": "<positive|negative|neutral>"}}.\n'
    "- tone: a single lowercase adjective describing the writer's tone "
    "(e.g. frustrated, enthusiastic, disappointed, satisfied, neutral).\n"
    "- sentiment: exactly one of positive, negative, neutral.\n"
    "Do not include any text outside the JSON.\n\n"
    "Stars: {stars}/10\n"
    "Review text: {text}"
)


def _heuristic(stars: int) -> tuple[str, str]:
    """Deterministic fallback when no LLM is available."""
    if stars >= 7:
        return "satisfied", "positive"
    if stars <= 4:
        return "disappointed", "negative"
    return "neutral", "neutral"


def _parse(raw: str, stars: int) -> tuple[str, str]:
    """Extract tone/sentiment from a (possibly messy) LLM response."""
    try:
        start, end = raw.find("{"), raw.rfind("}")
        data = json.loads(raw[start : end + 1])
        tone = str(data.get("tone", "")).strip().lower() or _heuristic(stars)[0]
        sentiment = str(data.get("sentiment", "")).strip().lower()
        if sentiment not in _SENTIMENTS:
            sentiment = _heuristic(stars)[1]
        return tone, sentiment
    except (ValueError, KeyError, TypeError):
        logger.warning("Could not parse LLM response, using heuristic: %r", raw)
        return _heuristic(stars)


def _call_groq(prompt: str) -> str:
    from groq import Groq

    client = Groq(api_key=settings.groq_api_key)
    resp = client.chat.completions.create(
        model=settings.groq_classifier_model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
    )
    return resp.choices[0].message.content or ""


def _call_gemini(prompt: str) -> str:
    from google import genai

    client = genai.Client(api_key=settings.gemini_api_key)
    resp = client.models.generate_content(
        model=settings.gemini_reply_model, contents=prompt
    )
    return resp.text or ""


def infer_tone_sentiment(text: str | None, stars: int) -> tuple[str, str]:
    """Return (tone, sentiment) for a review. Never raises — always returns a value."""
    provider = settings.llm_provider.lower()
    key = settings.groq_api_key if provider == "groq" else settings.gemini_api_key

    # No key, or no text to analyze -> heuristic.
    if not key or not text:
        return _heuristic(stars)

    prompt = _PROMPT.format(stars=stars, text=text)
    try:
        raw = _call_groq(prompt) if provider == "groq" else _call_gemini(prompt)
    except Exception as exc:  # network/auth/etc — degrade gracefully
        logger.warning("LLM call failed (%s), using heuristic: %s", provider, exc)
        return _heuristic(stars)

    return _parse(raw, stars)
