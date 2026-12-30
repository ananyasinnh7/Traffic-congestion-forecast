"""Road segments and hourly traffic data.

By default this generates synthetic data so the project runs out of the box.
To use real data, replace generate() with a loader that returns a DataFrame
with the columns: timestamp, segment_id, congestion, temp, rain_mm, is_holiday.
"""
import numpy as np
import pandas as pd

CITY_LAT, CITY_LON = 28.6139, 77.2090  # demo city centre: change to your city

# Road segments as offsets (degrees) from the city centre.
# a / b = start and end points of the road, drawn on the map.
# base  = typical off-peak congestion; sens = how strongly the road reacts to rush hour.
SEGMENTS = [
    dict(id="S01", name="Ring Road North",      a=(0.040, -0.030), b=(0.040, 0.030),  base=30, sens=0.9),
    dict(id="S02", name="Ring Road East",       a=(-0.010, 0.050), b=(0.030, 0.050),  base=28, sens=0.8),
    dict(id="S03", name="Ring Road South",      a=(-0.045, -0.030), b=(-0.045, 0.030), base=32, sens=1.0),
    dict(id="S04", name="Ring Road West",       a=(-0.010, -0.050), b=(0.030, -0.050), base=26, sens=0.8),
    dict(id="S05", name="Central Avenue",       a=(-0.010, -0.010), b=(0.010, 0.010),  base=30, sens=1.2),
    dict(id="S06", name="Station Road",         a=(-0.020, 0.005), b=(-0.005, 0.025),  base=27, sens=1.2),
    dict(id="S07", name="Market Street",        a=(0.010, -0.020), b=(0.025, -0.010),  base=25, sens=1.0),
    dict(id="S08", name="University Lane",      a=(0.025, 0.015), b=(0.035, 0.040),   base=22, sens=1.1),
    dict(id="S09", name="Airport Expressway",   a=(-0.035, -0.045), b=(-0.025, -0.030), base=28, sens=0.9),
    dict(id="S10", name="Riverside Drive",      a=(-0.005, -0.035), b=(-0.002, -0.020), base=20, sens=0.6),
]

# Holidays as MMDD integers (e.g. 126 = 26 January)
HOLIDAYS_MMDD = [101, 126, 815, 1002, 1225]


def utc_now_floor() -> pd.Timestamp:
    """Current UTC time as a naive timestamp, floored to the hour."""
    return pd.Timestamp.now(tz="UTC").tz_localize(None).floor("h")


def is_holiday(times: pd.DatetimeIndex) -> np.ndarray:
    md = times.month * 100 + times.day
    return np.isin(md, HOLIDAYS_MMDD).astype(int)


def segment_path(seg: dict) -> list:
    """Return [[lat, lon], [lat, lon]] for drawing the segment on a map."""
    return [
        [CITY_LAT + seg["a"][0], CITY_LON + seg["a"][1]],
        [CITY_LAT + seg["b"][0], CITY_LON + seg["b"][1]],
    ]


def generate(days: int = 180, end=None, seed: int = 42) -> pd.DataFrame:
    """Generate hourly congestion, weather, and holiday data for all segments.

    Weather is city-wide, so every segment shares the same temperature and rain.
    """
    rng = np.random.default_rng(seed)
    end = pd.Timestamp(end) if end is not None else utc_now_floor()
    times = pd.date_range(end - pd.Timedelta(hours=days * 24 - 1), end, freq="h")
    n = len(times)
    hour = times.hour.to_numpy()
    dow = times.dayofweek.to_numpy()
    doy = times.dayofyear.to_numpy()

    # City-wide weather
    temp = (18 + 9 * np.sin(2 * np.pi * (doy - 100) / 365)
            + 5 * np.sin(2 * np.pi * (hour - 9) / 24)
            + rng.normal(0, 1.5, n))
    rain_burst = pd.Series(rng.random(n) < 0.02).astype(float)
    rain_on = rain_burst.rolling(6, min_periods=1).max().astype(bool).to_numpy()
    rain = np.where(rain_on, rng.gamma(1.5, 1.2, n), 0.0)
    holiday = is_holiday(times)

    # Daily demand shapes
    morning = np.exp(-((hour - 8.5) ** 2) / (2 * 1.6 ** 2))
    evening = np.exp(-((hour - 18.0) ** 2) / (2 * 2.0 ** 2))
    workday = (dow < 5) * (1 - 0.6 * holiday)
    leisure = (dow >= 5) * np.exp(-((hour - 13) ** 2) / (2 * 3 ** 2)) * 0.35

    frames = []
    for seg in SEGMENTS:
        demand = workday * (25 * morning + 30 * evening) + leisure * 30
        cong = seg["base"] + seg["sens"] * demand + 6 * seg["sens"] * rain
        cong = cong + rng.normal(0, 3, n)
        incidents = rng.random(n) < 0.003
        cong = cong + incidents * rng.uniform(15, 30, n)
        frames.append(pd.DataFrame({
            "timestamp": times,
            "segment_id": seg["id"],
            "congestion": np.clip(cong, 0, 100),
            "temp": temp,
            "rain_mm": rain,
            "is_holiday": holiday,
        }))
    return pd.concat(frames, ignore_index=True)
