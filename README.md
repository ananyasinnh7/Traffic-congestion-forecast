# Traffic Congestion Predictor

A full-stack final-year project that forecasts congestion (0-100) for city road segments over the next 1 to 6 hours and shows the results on an interactive map.

- **Backend:** FastAPI, scikit-learn gradient boosting, Open-Meteo weather forecasts (with fallback)
- **Frontend:** Leaflet map, Chart.js forecast charts, plain HTML/CSS/JS (no build step)
- **Model:** One gradient boosting model that takes a forecast horizon as an input feature
- **Evaluation:** Compared against a seasonal naive baseline ("same hour last week") on a held-out test period

## Project structure

```
traffic-congestion-predictor/
├── README.md
├── requirements.txt
├── backend/
│   ├── __init__.py
│   ├── data_gen.py      # Road segments + synthetic data generator (swap for real data)
│   ├── features.py      # Lag, rolling, time, and weather features; supervised dataset builder
│   ├── weather.py       # Open-Meteo forecast with persistence fallback
│   ├── train.py         # Trains model, evaluates, saves artifacts
│   ├── main.py          # FastAPI app: /api/forecast, /api/metrics, serves frontend
│   └── artifacts/       # Created by train.py (model.joblib, metrics.json)
└── frontend/
    ├── index.html
    ├── style.css
    └── app.js
```

## Quick start

Requires Python 3.9 or newer and an internet connection (for map tiles and the weather API).

```bash
cd traffic-congestion-predictor
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 1. Train the model and save metrics (takes about 30 to 60 seconds)
python -m backend.train

# 2. Start the server
uvicorn backend.main:app --reload

# 3. Open the dashboard
#    http://localhost:8000
```

API endpoints:

| Endpoint | Description |
|---|---|
| `GET /api/forecast?hours=6` | Last 24h observed + 1 to 6h forecast for every segment |
| `GET /api/metrics` | Model vs baseline error, overall and per horizon |
| `GET /docs` | Interactive Swagger documentation |

## How it works

1. **Data.** Each road segment has hourly congestion, temperature, rainfall, and a holiday flag. `data_gen.py` simulates this with realistic patterns: morning and evening peaks on weekdays, weaker weekend leisure traffic, slower traffic in rain, holiday reductions, random incidents, and seasonal temperature.
2. **Features.** For each time `t` and horizon `h`, the model sees:
   - Current congestion and lags (1, 2, 3, 24, 168 hours), plus 3h and 24h rolling means
   - Target-time features: hour (cyclical encoding), day of week, weekend, month, holiday
   - Weather at the target time (temperature, rainfall)
   - The "same hour last week" value, used as a strong seasonal signal
3. **Model.** `HistGradientBoostingRegressor` predicts congestion `h` hours ahead. Training uses all segments and horizons 1 to 6, with a time-based split: the last 14 days are held out for testing.
4. **Serving.** On each request, the backend pulls the latest history, fetches the weather forecast, builds features for the next hours, and returns predictions.
5. **Dashboard.** Segments are colored by predicted congestion. The slider moves between "now" and +6 hours. Clicking a road shows its recent history and forecast on a chart. The metrics panel compares the model to the baseline.

## Using real data

The project runs on synthetic data by default so it works out of the box. To use real data, replace `generate()` in `backend/data_gen.py` with a loader that returns a DataFrame with these columns:

| Column | Type | Notes |
|---|---|---|
| `timestamp` | datetime (UTC, hourly) | One row per segment per hour |
| `segment_id` | string | Must look like `S01`, `S02`, ... (the code parses the digits) |
| `congestion` | float 0-100 | Could be derived from speed: `100 * (1 - speed / free_flow_speed)` |
| `temp` | float | Temperature in °C |
| `rain_mm` | float | Hourly precipitation |
| `is_holiday` | int 0/1 | From a holiday calendar |

Good sources:
- **Speed or probe data:** TomTom Traffic API (free tier), HERE Traffic API, or your city's open data portal
- **Road geometry:** OpenStreetMap (via Overpass API), to define the segments and their coordinates
- **Weather history:** Open-Meteo historical archive (free, no key needed)
- **Holidays:** the `holidays` Python package

Then update `SEGMENTS` to match your real roads and set `CITY_LAT` and `CITY_LON` to your city.

Retrain after switching data with `python -m backend.train`. The metrics will then reflect real performance.

## Evaluation

`metrics.json` reports mean absolute error (MAE) in congestion points on the test period, for the model and for the baseline, overall and by horizon. For your report, include:
- A table of MAE by horizon (model vs baseline)
- A plot of predicted vs actual congestion for one segment on a test day
- Feature importance (use `sklearn.inspection.permutation_importance` on the trained model)
- A short discussion of where the model fails, such as sudden incidents or first rainfall of the day

## Limitations

- With synthetic data, the numbers show that the pipeline works, not how well it would perform on real traffic. Be explicit about this in the report.
- Congestion is a simplified index, not measured speed or flow. Real data should be used to make accuracy claims.
- The model has no knowledge of road events such as construction or accidents, except through the incident noise in the simulator.
- Weather forecast fallback (persistence) is less accurate than Open-Meteo forecasts; the dashboard notes this in the logs if the API is unavailable.

## Possible extensions

- LSTM or temporal convolution model for comparison (PyTorch)
- Per-segment models, or a multi-output model predicting all segments at once
- A route planner that uses the forecasts to suggest the fastest path
- Scheduled retraining with a cron job or APScheduler
- Authentication and a database (PostgreSQL) for storing historical readings
