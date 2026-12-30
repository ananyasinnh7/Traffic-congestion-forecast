"""Train the forecasting model and save it with evaluation metrics.

Run from the project root:
    python -m backend.train
"""
import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from backend.data_gen import generate
from backend.features import FEATURES, make_supervised

ART = Path(__file__).resolve().parent / "artifacts"


def main(days: int = 180, test_days: int = 14) -> None:
    ART.mkdir(exist_ok=True)

    print(f"Generating {days} days of data...")
    raw = generate(days=days)
    data = make_supervised(raw)

    # Time-based split: the last `test_days` are never seen during training
    cutoff = data["target_time"].max() - pd.Timedelta(days=test_days)
    train = data[data["target_time"] <= cutoff]
    test = data[data["target_time"] > cutoff].copy()
    print(f"Training on {len(train):,} rows, testing on {len(test):,} rows...")

    model = HistGradientBoostingRegressor(
        max_iter=400,
        learning_rate=0.05,
        max_leaf_nodes=31,
        early_stopping=True,
        random_state=0,
    )
    model.fit(train[FEATURES], train["target"])
    test["pred"] = np.clip(model.predict(test[FEATURES]), 0, 100)

    by_horizon = {}
    for h, d in test.groupby("horizon"):
        by_horizon[str(h)] = {
            "model_mae": round(float((d["target"] - d["pred"]).abs().mean()), 2),
            "baseline_mae": round(float((d["target"] - d["naive_weekly"]).abs().mean()), 2),
        }
    overall = {
        "model_mae": round(float((test["target"] - test["pred"]).abs().mean()), 2),
        "baseline_mae": round(float((test["target"] - test["naive_weekly"]).abs().mean()), 2),
    }

    metrics = {
        "overall": overall,
        "by_horizon": by_horizon,
        "train_rows": int(len(train)),
        "test_rows": int(len(test)),
        "trained_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "note": "Trained on synthetic data. Baseline = value at the same hour last week.",
    }

    joblib.dump(model, ART / "model.joblib")
    (ART / "metrics.json").write_text(json.dumps(metrics, indent=2))

    print("Overall MAE  model:", overall["model_mae"], "| baseline:", overall["baseline_mae"])
    print("Saved model and metrics to", ART)


if __name__ == "__main__":
    main()
