"""Deterministic risk scoring and levels. No LLM."""

from __future__ import annotations

import math
from typing import Literal

RiskLevel = Literal["LOW", "MEDIUM", "HIGH"]
AnomalyType = Literal["DISTANCE_ANOMALY", "ROUTE_DEVIATION", "NORMAL"]

ANOMALY_COMPONENT_THRESHOLD = 0.45


def _exp_component(x: float, full_scale: float) -> float:
    if x <= 0 or full_scale <= 0:
        return 0.0
    return min(1.0, 1.0 - math.exp(-x / full_scale))


def compute_risk_with_components(
    distance_km: float,
    *,
    distance_full_km: float,
    route_deviation_km: float | None = None,
    route_deviation_full_km: float = 30.0,
    route_weight: float = 0.35,
) -> tuple[float, float, float | None]:
    d_comp = _exp_component(distance_km, distance_full_km)
    if route_deviation_km is None:
        risk = round(min(1.0, d_comp), 4)
        return risk, d_comp, None
    r_comp = _exp_component(route_deviation_km, route_deviation_full_km)
    w = max(0.0, min(1.0, route_weight))
    combined = (1.0 - w) * d_comp + w * r_comp
    risk = round(min(1.0, combined), 4)
    return risk, d_comp, r_comp


def compute_risk_score(
    distance_km: float,
    *,
    distance_full_km: float,
    route_deviation_km: float | None = None,
    route_deviation_full_km: float = 30.0,
    route_weight: float = 0.35,
) -> float:
    r, _, _ = compute_risk_with_components(
        distance_km,
        distance_full_km=distance_full_km,
        route_deviation_km=route_deviation_km,
        route_deviation_full_km=route_deviation_full_km,
        route_weight=route_weight,
    )
    return r


def risk_level(score: float) -> RiskLevel:
    """LOW < 0.4; MEDIUM 0.4–0.8; HIGH > 0.8."""
    if score < 0.4:
        return "LOW"
    if score <= 0.8:
        return "MEDIUM"
    return "HIGH"


def is_fraud(score: float, threshold: float) -> bool:
    return score > threshold


def compute_confidence(
    distance_km: float,
    route_deviation_km: float | None,
    d_comp: float,
    r_comp: float | None,
) -> float:
    if route_deviation_km is not None and r_comp is not None:
        base = 0.8 + 0.2 * ((d_comp + r_comp) / 2.0)
        if distance_km < 2.0:
            base -= 0.06
        return max(0.0, min(1.0, base))
    base = 0.5 + 0.2 * d_comp
    if distance_km < 2.0:
        base -= 0.12
    return max(0.0, min(1.0, base))


def classify_anomaly(d_comp: float, r_comp: float | None) -> AnomalyType:
    if d_comp >= ANOMALY_COMPONENT_THRESHOLD:
        return "DISTANCE_ANOMALY"
    if r_comp is not None and r_comp >= ANOMALY_COMPONENT_THRESHOLD:
        return "ROUTE_DEVIATION"
    return "NORMAL"
