"""Chroma vector store for historical benign (normal) fuel swipe patterns."""

from __future__ import annotations

import logging
import uuid
from pathlib import Path

from app.config import settings
from app.geo import haversine_km
from app.tms import get_truck_position

logger = logging.getLogger(__name__)

_client = None
_chroma_collection = None


def _get_chroma_collection():
    """Lazy-init Chroma; returns None if disabled or unavailable."""
    global _client, _chroma_collection
    if not settings.vector_store_enabled:
        return None
    if _chroma_collection is not None:
        return _chroma_collection
    try:
        import chromadb

        Path(settings.chroma_persist_dir).mkdir(parents=True, exist_ok=True)
        _client = chromadb.PersistentClient(path=settings.chroma_persist_dir)
        _chroma_collection = _client.get_or_create_collection(
            name="good_fuel_swipes",
            metadata={"description": "Historical benign fuel swipe patterns"},
        )
        try:
            if _chroma_collection.count() == 0:
                seed_demo_good_swipes()
        except Exception as e:
            logger.warning("vector_store seed skipped: %s", e)
        return _chroma_collection
    except Exception as e:
        logger.warning("vector_store init failed: %s", e)
        _client = None
        _chroma_collection = None
        return None


def add_good_swipe(
    truck_id: str,
    distance_km: float,
    swipe_lat: float,
    swipe_lon: float,
    *,
    label: str = "benign",
) -> None:
    coll = _get_chroma_collection()
    if coll is None:
        return
    doc = (
        f"truck={truck_id} {label} fuel_swipe distance_km={distance_km:.3f} "
        f"swipe=({swipe_lat:.5f},{swipe_lon:.5f})"
    )
    try:
        coll.add(
            ids=[str(uuid.uuid4())],
            documents=[doc],
            metadatas=[
                {
                    "truck_id": truck_id,
                    "distance_km": float(distance_km),
                    "label": label,
                }
            ],
        )
    except Exception as e:
        logger.warning("vector_store add failed: %s", e)


def search_similar_good_swipes(
    truck_id: str,
    query_text: str,
    *,
    k: int = 8,
) -> tuple[int, str]:
    """
    Semantic search over stored benign patterns; filter by truck_id in metadata.
    Returns (match_count, short_snippet_for_LLM).
    """
    coll = _get_chroma_collection()
    if coll is None:
        return 0, ""
    try:
        res = coll.query(
            query_texts=[query_text],
            n_results=k,
            where={"truck_id": truck_id},
        )
        metadatas = res.get("metadatas") or [[]]
        documents = res.get("documents") or [[]]
        row_m = metadatas[0] if metadatas else []
        row_d = documents[0] if documents else []
        matched_docs = [doc or "" for doc in row_d if doc]
        n = len(matched_docs)
        snippet = ""
        if matched_docs:
            snippet = " | ".join(matched_docs[:2])[:400]
        return n, snippet
    except Exception as e:
        logger.warning("vector_store query failed: %s", e)
        return 0, ""


def seed_demo_good_swipes() -> None:
    """If empty, add benign examples near each mock truck."""
    coll = _get_chroma_collection()
    if coll is None:
        return
    try:
        if coll.count() > 0:
            return
    except Exception:
        return
    for tid in ("TRK-001", "TRK-DEMO-FAR"):
        truck = get_truck_position(tid)
        if truck is None:
            continue
        lat2 = truck.lat + 0.008
        lon2 = truck.lon
        d = haversine_km(lat2, lon2, truck.lat, truck.lon)
        add_good_swipe(tid, d, lat2, lon2, label="benign_demo")
    logger.info("vector_store seeded good_fuel_swipes demo rows")
