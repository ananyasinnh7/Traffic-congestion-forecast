"""Hourly weather forecast from Open-Meteo (free, no API key).

If the request fails, the function falls back to persistence: it repeats the
latest observed values. The model still works, just less accurately.
"""
import pandas as pd
import requests

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"


def get_weather(lat: float, lon: float, times: pd.DatetimeIndex,
                fallback_temp: float, fallback_rain: float) -> pd.DataFrame:
    """Return a DataFrame indexed by `times` with columns temp and rain_mm (UTC)."""
    persistence = pd.DataFrame(
        {"temp": fallback_temp, "rain_mm": fallback_rain}, index=times
    )
    try:
        resp = requests.get(OPEN_METEO_URL, params={
            "latitude": lat,
            "longitude": lon,
            "hourly": "temperature_2m,precipitation",
            "forecast_days": 2,
            "timezone": "GMT",
        }, timeout=5)
        resp.raise_for_status()
        hourly = resp.json()["hourly"]
        forecast = pd.DataFrame({
            "temp": hourly["temperature_2m"],
            "rain_mm": hourly["precipitation"],
        }, index=pd.to_datetime(hourly["time"]))
        forecast = forecast.reindex(times, method="nearest", tolerance=pd.Timedelta("30min"))
        return forecast.combine_first(persistence)
    except Exception as exc:  # network down, API change, etc.
        print(f"[weather] Open-Meteo unavailable, using persistence: {exc}")
        return persistence
