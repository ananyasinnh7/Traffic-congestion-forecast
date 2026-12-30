"""Feature engineering.

Each row describes one (segment, forecast origin time t, horizon h) combination.
Features use only information available at time t, plus weather and calendar
information for the target time t+h (weather forecasts are known in advance).
"""
import numpy as np
import pandas as pd

HORIZONS = list(range(1, 7))  # forecast 1 to 6 hours ahead

FEATURES = [
    "segment_code", "horizon",
    "current", "lag_1", "lag_2", "lag_3", "lag_24", "lag_168",
    "roll_3", "roll_24", "naive_weekly",
    "hour", "dow", "is_weekend", "month", "hour_sin", "hour_cos",
    "temp", "rain_mm", "is_holiday",
]


def make_supervised(df: pd.DataFrame, horizons=HORIZONS, require_target: bool = True) -> pd.DataFrame:
    """Build the supervised dataset.

    require_target=False is used at prediction time, where future congestion
    is unknown and the target column is allowed to be empty.
    """
    df = df.sort_values(["segment_id", "timestamp"]).reset_index(drop=True)
    df["segment_code"] = df["segment_id"].str.extract(r"(\d+)")[0].astype(int)

    g = df.groupby("segment_id")
    cong = g["congestion"]

    # History features (known at time t)
    df["current"] = df["congestion"]
    df["lag_1"] = cong.shift(1)
    df["lag_2"] = cong.shift(2)
    df["lag_3"] = cong.shift(3)
    df["lag_24"] = cong.shift(24)
    df["lag_168"] = cong.shift(168)
    df["roll_3"] = cong.transform(lambda s: s.rolling(3).mean())
    df["roll_24"] = cong.transform(lambda s: s.rolling(24).mean())

    parts = []
    for h in horizons:
        p = df.copy()
        p["horizon"] = h
        p["target_time"] = p["timestamp"] + pd.Timedelta(hours=h)
        p["target"] = cong.shift(-h)
        # Seasonal naive baseline: value at the same hour one week before the target
        p["naive_weekly"] = cong.shift(168 - h)
        # Weather and calendar at the target time
        p["temp"] = g["temp"].shift(-h)
        p["rain_mm"] = g["rain_mm"].shift(-h)
        p["is_holiday"] = g["is_holiday"].shift(-h)

        tt = p["target_time"]
        p["hour"] = tt.dt.hour
        p["dow"] = tt.dt.dayofweek
        p["is_weekend"] = (p["dow"] >= 5).astype(int)
        p["month"] = tt.dt.month
        p["hour_sin"] = np.sin(2 * np.pi * p["hour"] / 24)
        p["hour_cos"] = np.cos(2 * np.pi * p["hour"] / 24)
        parts.append(p)

    out = pd.concat(parts, ignore_index=True)
    subset = FEATURES + (["target"] if require_target else [])
    return out.dropna(subset=subset).reset_index(drop=True)
