"""Route planning: place search, several route options, and traffic-aware time estimates.

Data sources
- Place search: Nominatim (OpenStreetMap). No key needed.
- Routes: OpenRouteService (free API key, needed for bicycle and walking routes),
  or the OSRM demo server (car only, no key, best effort).

Important: the "estimated" time is a rush-hour heuristic applied to free-flow
routing times. It is NOT live traffic. Live traffic needs a provider such as
TomTom or HERE (see the README, "Next steps").
"""
import math
import os
from datetime import datetime

import requests
from fastapi import HTTPException

USER_AGENT = "smart-route-planner/2.0 (final-year project)"
ORS_KEY = os.getenv("ORS_API_KEY")
ORS_URL = "https://api.openrouteservice.org/v2/directions/{profile}"
OSRM_URL = "https://router.project-osrm.org/route/v1/driving/{coords}"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"

MODES = {
    "car": {"label": "Car", "icon": "🚗", "profile": "driving-car", "traffic_sensitivity": 1.0},
    "motorbike": {"label": "Motorbike", "icon": "🏍️", "profile": "driving-car", "traffic_sensitivity": 0.8},
    "bicycle": {"label": "Bicycle", "icon": "🚲", "profile": "cycling-regular", "traffic_sensitivity": 0.3},
    "walk": {"label": "Walk", "icon": "🚶", "profile": "foot-walking", "traffic_sensitivity": 0.0},
}

# OpenRouteService "waytype" codes, used to describe what kind of roads a route uses
WAYTYPES = {
    0: "Unknown", 1: "State road", 2: "Road", 3: "Street", 4: "Path", 5: "Track",
    6: "Cycleway", 7: "Footway", 8: "Steps", 9: "Ferry", 10: "Construction",
}
MAIN_ROAD_TYPES = {"State road", "Road"}


def geocode(query: str, limit: int = 5) -> list:
    """Find places matching a name. Returns name, lat, lon for each match."""
    try:
        resp = requests.get(
            NOMINATIM_URL,
            params={"q": query, "format": "json", "limit": limit},
            headers={"User-Agent": USER_AGENT},
            timeout=8,
        )
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise HTTPException(502, f"Place search failed: {exc}")
    return [
        {"name": item["display_name"], "lat": float(item["lat"]), "lon": float(item["lon"])}
        for item in resp.json()
    ]


def decode_polyline(encoded: str, precision: int = 5) -> list:
    """Decode a Google/ORS encoded polyline into [lat, lon] pairs."""
    coords, index, lat, lng = [], 0, 0, 0
    factor = 10 ** precision
    while index < len(encoded):
        for axis in ("lat", "lng"):
            shift, result = 0, 0
            while True:
                byte = ord(encoded[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            delta = ~(result >> 1) if result & 1 else result >> 1
            if axis == "lat":
                lat += delta
            else:
                lng += delta
        coords.append([lat / factor, lng / factor])
    return coords


def traffic_multiplier(mode: str, when: datetime) -> float:
    """Rush-hour heuristic: 1.0 = free flow. Peaks around 9:00 and 18:30 on weekdays."""
    hour = when.hour + when.minute / 60
    morning = math.exp(-((hour - 9) ** 2) / (2 * 1.5 ** 2))
    evening = math.exp(-((hour - 18.5) ** 2) / (2 * 2.0 ** 2))
    peak = 0.35 * morning + 0.5 * evening
    if when.weekday() >= 5:  # weekends are calmer
        peak *= 0.4
    return 1 + MODES[mode]["traffic_sensitivity"] * peak


def _ors_raw(lat1, lon1, lat2, lon2, profile: str) -> list:
    body = {
        "coordinates": [[lon1, lat1], [lon2, lat2]],
        "instructions": True,
        "extra_info": ["waytype"],
        "alternative_routes": {"target_count": 3, "share_factor": 0.6, "weight_factor": 1.6},
    }
    headers = {"Authorization": ORS_KEY, "Content-Type": "application/json"}
    url = ORS_URL.format(profile=profile)
    try:
        resp = requests.post(url, json=body, headers=headers, timeout=20)
        if resp.status_code == 400:
            # Some profiles do not support alternative routes; retry for a single route
            body.pop("alternative_routes")
            resp = requests.post(url, json=body, headers=headers, timeout=20)
        resp.raise_for_status()
    except requests.RequestException as exc:
        detail = getattr(exc.response, "text", str(exc))[:200]
        raise HTTPException(502, f"OpenRouteService error: {detail}")

    raw = []
    for rt in resp.json()["routes"]:
        seg = rt["segments"][0]
        geom = rt["geometry"]
        path = decode_polyline(geom) if isinstance(geom, str) else [[c[1], c[0]] for c in geom["coordinates"]]
        steps = [
            {"instruction": s["instruction"], "name": s.get("name", ""),
             "distance_m": round(s["distance"]), "duration_s": round(s["duration"])}
            for s in seg["steps"]
        ]
        waytypes_m = {}
        for item in rt.get("extras", {}).get("waytypes", {}).get("summary", []):
            waytypes_m[item["value"]] = waytypes_m.get(item["value"], 0) + item["distance"]
        raw.append({
            "distance_m": rt["summary"]["distance"],
            "duration_s": rt["summary"]["duration"],
            "path": path,
            "steps": steps,
            "waytypes_m": waytypes_m,
        })
    return raw


def _osrm_raw(lat1, lon1, lat2, lon2) -> list:
    coords = f"{lon1},{lat1};{lon2},{lat2}"
    try:
        resp = requests.get(
            OSRM_URL.format(coords=coords),
            params={"alternatives": "true", "steps": "true", "overview": "full", "geometries": "geojson"},
            headers={"User-Agent": USER_AGENT},
            timeout=20,
        )
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise HTTPException(502, f"Routing service unavailable: {exc}")

    data = resp.json()
    if data.get("code") != "Ok":
        raise HTTPException(404, "No driving route found between these points")

    raw = []
    for rt in data["routes"]:
        steps = []
        for s in rt["legs"][0]["steps"]:
            m = s.get("maneuver", {})
            instruction = " ".join(x for x in [m.get("type", ""), m.get("modifier", "")] if x).capitalize() or "Continue"
            steps.append({"instruction": instruction, "name": s.get("name", ""),
                          "distance_m": round(s["distance"]), "duration_s": round(s["duration"])})
        raw.append({
            "distance_m": rt["distance"],
            "duration_s": rt["duration"],
            "path": [[c[1], c[0]] for c in rt["geometry"]["coordinates"]],
            "steps": steps,
            "waytypes_m": {},  # OSRM does not report road classes
        })
    return raw


def _finish(raw_routes: list, mode: str, when: datetime) -> list:
    """Turn raw provider routes into the response format used by the frontend."""
    mult = traffic_multiplier(mode, when)
    out = []
    for rt in raw_routes:
        roads = []
        for s in rt["steps"]:
            if s["name"] and s["name"] not in roads:
                roads.append(s["name"])

        road_km = {}
        for code, meters in rt["waytypes_m"].items():
            name = WAYTYPES.get(code, "Unknown")
            road_km[name] = road_km.get(name, 0) + meters / 1000
        total_km = sum(road_km.values())
        main_km = sum(v for k, v in road_km.items() if k in MAIN_ROAD_TYPES)

        out.append({
            "id": len(out),
            "distance_km": round(rt["distance_m"] / 1000, 2),
            "free_flow_min": round(rt["duration_s"] / 60, 1),
            "estimated_min": round(rt["duration_s"] / 60 * mult, 1),
            "traffic_factor": round(mult, 2),
            "main_road_share_pct": round(100 * main_km / total_km) if total_km else None,
            "road_types_km": {k: round(v, 2) for k, v in road_km.items()},
            "roads": roads[:6],
            "steps": rt["steps"],
            "path": rt["path"],
        })
    return out


def plan_route(lat1, lon1, lat2, lon2, mode: str, when: datetime) -> dict:
    """Return alternative routes, tagged and compared on time and distance."""
    if mode not in MODES:
        raise HTTPException(400, f"Unknown mode. Use one of: {', '.join(MODES)}")
    cfg = MODES[mode]

    if ORS_KEY:
        raw = _ors_raw(lat1, lon1, lat2, lon2, cfg["profile"])
        source = "OpenRouteService"
    elif cfg["profile"] == "driving-car":
        raw = _osrm_raw(lat1, lon1, lat2, lon2)
        source = "OSRM demo server"
    else:
        raise HTTPException(
            400,
            "Bicycle and walking routes need a free OpenRouteService key. "
            "Set ORS_API_KEY and restart the server (see README).",
        )
    if not raw:
        raise HTTPException(404, "No route found")

    routes = _finish(raw, mode, when)
    fastest = min(routes, key=lambda r: r["estimated_min"])
    shortest = min(routes, key=lambda r: r["distance_km"])
    for r in routes:
        r["tags"] = (["fastest"] if r is fastest else []) + (["shortest"] if r is shortest else [])
        r["extra_min_vs_fastest"] = round(r["estimated_min"] - fastest["estimated_min"], 1)
        r["extra_km_vs_shortest"] = round(r["distance_km"] - shortest["distance_km"], 2)

    routes.sort(key=lambda r: r["estimated_min"])
    for i, r in enumerate(routes):
        r["id"] = i

    note = None
    if fastest is not shortest:
        km_gap = fastest["distance_km"] - shortest["distance_km"]
        min_gap = shortest["estimated_min"] - fastest["estimated_min"]
        note = (
            f"The shortest route is {km_gap:.1f} km shorter, but the fastest route saves "
            f"about {min_gap:.0f} min (estimate). Compare the main-road share before choosing the shorter one."
        )

    return {
        "mode": mode,
        "departure": when.strftime("%Y-%m-%dT%H:%M"),
        "source": source,
        "note": note,
        "routes": routes,
    }
