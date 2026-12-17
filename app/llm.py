"""Ollama: natural-language reason only. Scoring stays in risk.py."""

from __future__ import annotations

import re

import httpx

from app.config import settings


def _truncate_words(text: str, max_words: int = 20) -> str:
    words = text.split()
    if len(words) <= max_words:
        return text.strip()
    return " ".join(words[:max_words]).strip()


def fallback_reason(data: dict) -> str:
    """Deterministic copy when Ollama is off or fails."""
    level = data["risk_level"]
    d = float(data.get("distance_km", 0))
    truck_id = data["truck_id"]
    if level == "HIGH":
        return f"{truck_id}: swipe ~{d:.1f} km from truck; high fraud risk."
    if level == "MEDIUM":
        return f"{truck_id}: elevated separation (~{d:.1f} km); review recommended."
    return f"{truck_id}: swipe near truck (~{d:.1f} km); low concern."


async def generate_reason_with_llm(data: dict) -> str:
    """
    Ask Ollama for a short explanation (max 20 words).
    `data` must include: truck_id, distance_km, risk_score, risk_level, anomaly_type.
    """
    if not settings.use_ollama:
        return fallback_reason(data)

    anomaly_type = str(data.get("anomaly_type", "NORMAL"))
    hist = data.get("historical_context")
    hist_line = ""
    if hist:
        hist_line = f"similar_benign_history: {hist}\n"

    prompt = (
        "Generate a concise fraud risk explanation (max 20 words). "
        "Focus on distance and risk level. No extra text.\n\n"
        f"truck_id: {data['truck_id']}\n"
        f"distance_km: {float(data.get('distance_km', 0)):.2f}\n"
        f"risk_score: {float(data.get('risk_score', 0)):.4f}\n"
        f"risk_level: {data['risk_level']}\n"
        f"anomaly_type: {anomaly_type}\n"
        f"{hist_line}"
    )

    url = f"{settings.ollama_base_url.rstrip('/')}/api/generate"
    payload = {
        "model": settings.ollama_model,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.2},
    }

    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            r = await client.post(url, json=payload)
            r.raise_for_status()
            text = (r.json().get("response") or "").strip()
    except (httpx.HTTPError, OSError, ValueError, TypeError):
        return fallback_reason(data)

    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return fallback_reason(data)

    return _truncate_words(text, 20)
