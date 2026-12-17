"""Truck GPS from TMS — mock for demo; replace with real TMS API."""

from dataclasses import dataclass


@dataclass(frozen=True)
class TruckPosition:
    truck_id: str
    lat: float
    lon: float
    route_id: str | None = None


# Demo fleet: truck true position vs a swipe "30 miles away" scenario
# Default fuel-card swipe location when a client omits coords (Streamlit presets, n8n minimal body).
# Must match streamlit/dashboard.py demo behavior.
_DEFAULT_SWIPE_BY_TRUCK: dict[str, tuple[float, float]] = {
    "TRK-DEMO-FAR": (41.145, -74.006),
    "TRK-001": (40.7128, -74.0060),
}
_DEFAULT_SWIPE_FALLBACK: tuple[float, float] = (41.145, -74.006)


def resolve_default_swipe_coords(truck_id: str) -> tuple[float, float]:
    """Preset swipe lat/lon for demos when the webhook body does not include coordinates."""
    key = truck_id.strip()
    return _DEFAULT_SWIPE_BY_TRUCK.get(key, _DEFAULT_SWIPE_FALLBACK)


_MOCK_FLEET: dict[str, TruckPosition] = {
    "TRK-001": TruckPosition(
        truck_id="TRK-001",
        lat=40.7128,
        lon=-74.0060,
        route_id="NYC-PHL",
    ),
    "TRK-DEMO-FAR": TruckPosition(
        truck_id="TRK-DEMO-FAR",
        lat=40.7128,
        lon=-74.0060,
        route_id="NYC-PHL",
    ),
}


def get_truck_position(truck_id: str) -> TruckPosition | None:
    return _MOCK_FLEET.get(truck_id)
