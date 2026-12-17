from typing import Self

from pydantic import BaseModel, Field, model_validator

from app.risk import AnomalyType, RiskLevel
from app.tms import resolve_default_swipe_coords


class FuelSwipeEvent(BaseModel):
    """Payload from fuel card provider webhook."""

    truck_id: str = Field(..., description="Fleet vehicle identifier")
    swipe_lat: float | None = Field(
        default=None,
        ge=-90,
        le=90,
        description="Swipe latitude; omit or null to use demo defaults for truck_id (Streamlit/n8n).",
    )
    swipe_lon: float | None = Field(
        default=None,
        ge=-180,
        le=180,
        description="Swipe longitude; omit or null to use demo defaults for truck_id.",
    )

    @model_validator(mode="after")
    def fill_or_validate_swipe_coords(self) -> Self:
        if self.swipe_lat is None and self.swipe_lon is None:
            lat, lon = resolve_default_swipe_coords(self.truck_id)
            self.swipe_lat = lat
            self.swipe_lon = lon
        elif self.swipe_lat is None or self.swipe_lon is None:
            raise ValueError("swipe_lat and swipe_lon must both be set or both omitted")
        return self
    card_last4: str | None = None
    amount_usd: float | None = None
    timestamp_iso: str | None = None
    route_deviation_km: float | None = Field(
        default=None,
        ge=0,
        description="Optional km off assigned route (from TMS/planning).",
    )


class FraudAssessment(BaseModel):
    request_id: str
    truck_id: str
    distance_km: float
    risk_score: float
    risk_level: RiskLevel
    fraud: bool
    confidence: float = Field(..., ge=0.0, le=1.0)
    anomaly_type: AnomalyType
    historical_good_neighbors: int = Field(
        0,
        ge=0,
        description="Benign-pattern neighbors from vector store for this truck.",
    )
    historical_context: str | None = Field(
        None,
        description="Short retrieved context for explanation (not used in scoring).",
    )
    reason: str
    timestamp: str


class GoodSwipeIngest(BaseModel):
    """Record a verified benign swipe into the vector store (same shape as webhook)."""

    truck_id: str
    swipe_lat: float = Field(..., ge=-90, le=90)
    swipe_lon: float = Field(..., ge=-180, le=180)
    label: str = "benign_verified"
