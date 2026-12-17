import logging
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException

from app.config import settings
from app.geo import haversine_km
from app.llm import generate_reason_with_llm
from app.risk import (
    classify_anomaly,
    compute_confidence,
    compute_risk_with_components,
    is_fraud,
    risk_level,
)
from app.schemas import FraudAssessment, FuelSwipeEvent, GoodSwipeIngest
from app.tms import get_truck_position
from app.vector_store import add_good_swipe, search_similar_good_swipes

if not logging.getLogger().handlers:
    logging.basicConfig(level=logging.INFO, format="%(message)s")

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield


app = FastAPI(
    title="Fuel-Fraud Watchdog",
    description="Fuel swipe vs truck GPS — deterministic risk + optional LLM + vector memory.",
    version="0.4.0",
    lifespan=lifespan,
)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/admin/ingest-good-swipe")
async def ingest_good_swipe(body: GoodSwipeIngest):
    """Append a verified benign swipe to the historical vector store."""
    truck = get_truck_position(body.truck_id)
    if truck is None:
        raise HTTPException(status_code=404, detail=f"Unknown truck_id: {body.truck_id}")
    d = haversine_km(body.swipe_lat, body.swipe_lon, truck.lat, truck.lon)
    add_good_swipe(
        body.truck_id,
        round(d, 3),
        body.swipe_lat,
        body.swipe_lon,
        label=body.label,
    )
    return {"status": "ok", "distance_km": round(d, 3)}


@app.post("/webhook/fuel-swipe", response_model=FraudAssessment)
async def fuel_swipe_webhook(event: FuelSwipeEvent) -> FraudAssessment:
    request_id = str(uuid.uuid4())

    lat, lon = event.swipe_lat, event.swipe_lon
    if not (-90.0 <= lat <= 90.0):
        raise HTTPException(
            status_code=400,
            detail={
                "message": "swipe_lat must be between -90 and 90",
                "request_id": request_id,
            },
        )
    if not (-180.0 <= lon <= 180.0):
        raise HTTPException(
            status_code=400,
            detail={
                "message": "swipe_lon must be between -180 and 180",
                "request_id": request_id,
            },
        )

    truck = get_truck_position(event.truck_id)
    if truck is None:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown truck_id: {event.truck_id}",
        )

    distance_km = round(
        haversine_km(
            event.swipe_lat,
            event.swipe_lon,
            truck.lat,
            truck.lon,
        ),
        3,
    )

    risk_score, d_comp, r_comp = compute_risk_with_components(
        distance_km,
        distance_full_km=settings.distance_risk_full_km,
        route_deviation_km=event.route_deviation_km,
        route_deviation_full_km=settings.route_deviation_full_km,
        route_weight=settings.route_deviation_weight,
    )
    level = risk_level(risk_score)
    fraud = is_fraud(risk_score, settings.fraud_risk_threshold)
    confidence = compute_confidence(distance_km, event.route_deviation_km, d_comp, r_comp)
    anomaly_type = classify_anomaly(d_comp, r_comp)

    query_text = (
        f"truck={event.truck_id} fuel_card_swipe distance_km={distance_km:.3f} "
        f"coords=({event.swipe_lat:.5f},{event.swipe_lon:.5f})"
    )
    neighbors, hist_ctx = search_similar_good_swipes(event.truck_id, query_text)

    reason_data = {
        "truck_id": event.truck_id,
        "distance_km": distance_km,
        "risk_score": risk_score,
        "risk_level": level,
        "anomaly_type": anomaly_type,
        "historical_context": hist_ctx or None,
    }
    reason = await generate_reason_with_llm(reason_data)

    ts = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    log_fields = {
        "event": "fuel_swipe_assessed",
        "request_id": request_id,
        "truck_id": event.truck_id,
        "distance_km": distance_km,
        "risk_score": risk_score,
        "risk_level": level,
        "fraud": fraud,
        "confidence": confidence,
        "anomaly_type": anomaly_type,
        "historical_good_neighbors": neighbors,
    }
    logger.info(log_fields)

    if settings.vector_store_auto_ingest_benign and not fraud and level == "LOW":
        add_good_swipe(
            event.truck_id,
            distance_km,
            event.swipe_lat,
            event.swipe_lon,
            label="auto_benign",
        )

    return FraudAssessment(
        request_id=request_id,
        truck_id=event.truck_id,
        distance_km=distance_km,
        risk_score=risk_score,
        risk_level=level,
        fraud=fraud,
        confidence=confidence,
        anomaly_type=anomaly_type,
        historical_good_neighbors=neighbors,
        historical_context=hist_ctx if hist_ctx else None,
        reason=reason,
        timestamp=ts,
    )


@app.post("/demo/swipe-30mi-off-route", response_model=FraudAssessment)
async def demo_swipe_30_miles_off_route():
    swipe_lat = 40.7128 + (48.0 / 111.0)
    swipe_lon = -74.0060
    event = FuelSwipeEvent(
        truck_id="TRK-DEMO-FAR",
        swipe_lat=swipe_lat,
        swipe_lon=swipe_lon,
        card_last4="4242",
        amount_usd=250.0,
    )
    return await fuel_swipe_webhook(event)
