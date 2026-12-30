"""FastAPI backend: forecast API for the dashboard, plus static frontend hosting.

Run from the project root:
    uvicorn backend.main:app --reload
"""
import json
from datetime import datetime
from pathlib import Path
from typing import Optional

import joblib
import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles

from backend.data_gen import (
    CITY_LAT, CITY_LON, SEGMENTS, generate, is_holiday, segment_path, utc_now_floor,
)
from backend.features import FEATURES, make_supervised
from backend.routing import MODES, geocode, plan_route
from backend.weather import get_weather

BASE = Path(__file__).resolve().parent
ART = BASE / "artifacts"
FRONTEND = BASE.parent / "frontend"
MODEL_PATH = ART / "model.joblib"
METRICS_PATH = ART / "metrics.json"

MODEL = joblib.load(MODEL_PATH) if MODEL_PATH.exists() else None

app = FastAPI(title="Traffic Congestion Predictor", version="1.0.0")


def level(c: float) -> str:
    if c < 30:
        return "free"
    if c < 60:
        return "moderate"
    if c < 80:
        return "heavy"
    return "severe"


def iso(ts) -> str:
    return pd.Timestamp(ts).strftime("%Y-%m-%dT%H:%M:%SZ")


def run_forecast(hours: int) -> dict:
    """Build the latest features and predict congestion for the next `hours` hours."""
    if MODEL is None:
        raise HTTPException(503, "Model not trained yet. Run: python -m backend.train")

    now = utc_now_floor()

    # Recent history (in a real system this comes from a database or sensor feed)
    hist = generate(days=14, end=now)
    last = hist[hist["timestamp"] == now].iloc[0]

    # Future rows carry forecast weather and no congestion value
    fut_times = pd.date_range(now + pd.Timedelta(hours=1), periods=hours, freq="h")
    wx = get_weather(CITY_LAT, CITY_LON, fut_times, last["temp"], last["rain_mm"])
    fut = pd.concat([
        pd.DataFrame({
            "timestamp": fut_times,
            "segment_id": seg["id"],
            "congestion": np.nan,
            "temp": wx["temp"].to_numpy(),
            "rain_mm": wx["rain_mm"].to_numpy(),
            "is_holiday": is_holiday(fut_times),
        })
        for seg in SEGMENTS
    ], ignore_index=True)

    sup = make_supervised(pd.concat([hist, fut], ignore_index=True), require_target=False)
    cur = sup[sup["timestamp"] == now].copy()
    cur["pred"] = np.clip(MODEL.predict(cur[FEATURES]), 0, 100)

    current_by_seg = hist[hist["timestamp"] == now].set_index("segment_id")["congestion"]
    recent = hist[hist["timestamp"] > now - pd.Timedelta(hours=24)]

    segments = []
    for seg in SEGMENTS:
        sid = seg["id"]
        h_df = recent[recent["segment_id"] == sid]
        f_df = cur[cur["segment_id"] == sid].sort_values("horizon")
        current = float(current_by_seg[sid])
        segments.append({
            "id": sid,
            "name": seg["name"],
            "path": segment_path(seg),
            "current": round(current, 1),
            "level": level(current),
            "history": [
                {"time": iso(t), "congestion": round(float(c), 1)}
                for t, c in zip(h_df["timestamp"], h_df["congestion"])
            ],
            "forecast": [
                {"time": iso(t), "congestion": round(float(p), 1), "level": level(p)}
                for t, p in zip(f_df["target_time"], f_df["pred"])
            ],
        })

    return {"now": iso(now), "hours": hours, "segments": segments}


@app.get("/api/forecast")
def forecast(hours: int = Query(6, ge=1, le=6)):
    """Observed history (last 24h) and congestion forecast for every road segment."""
    return run_forecast(hours)


@app.get("/api/metrics")
def metrics():
    """Model vs baseline evaluation metrics from the last training run."""
    if not METRICS_PATH.exists():
        raise HTTPException(404, "No metrics yet. Run: python -m backend.train")
    return json.loads(METRICS_PATH.read_text())


@app.get("/api/geocode")
def geocode_place(q: str = Query(..., min_length=2)):
    """Search places by name (OpenStreetMap)."""
    return {"results": geocode(q)}


@app.get("/api/route")
def route(
    from_lat: float,
    from_lon: float,
    to_lat: float,
    to_lon: float,
    mode: str = "car",
    depart: Optional[str] = None,
):
    """Alternative routes between two points, compared on time, distance, and road types."""
    when = datetime.fromisoformat(depart) if depart else datetime.now()
    return plan_route(from_lat, from_lon, to_lat, to_lon, mode, when)


@app.get("/api/modes")
def modes():
    """Available transport modes with their icons."""
    return MODES


# Serve the dashboard at /. Must come after the API routes.
app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
