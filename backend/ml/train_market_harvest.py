"""
Trains the two models the brief asks for that the original pipeline did not have:

  MODEL 2 - Harvest duration regressor
      Input : crop, variety reference duration, sowing month (season)
      Output: days to maturity
      Provenance: derived from the reference crop/variety durations in
      services.knowledge_base plus a seasonal (temperature / day-length) adjustment.
      It is NOT validated against field-observed harvest records, and a high R2 here
      only means it reproduces the reference rule - it is not evidence of field accuracy.

  MODEL 4 - Market price regressor
      Input : lagged modal prices, day-of-year seasonality, day of week
      Output: next-day modal price
      Provenance: trained on the labelled sample/reference series produced by
      services.market_data.build_sample_series, because no live AGMARKNET feed is
      wired yet. Evaluation uses a strictly time-ordered split (train on the older
      80% of days, test on the newer 20%) so no future price leaks into training.

Run from `backend/`:

    venv/Scripts/python.exe -m ml.train_market_harvest
"""
import json
import math
import os
from datetime import date

import joblib
import numpy as np
import pandas as pd

from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from services.knowledge_base import CROPS
from services.market_data import build_sample_series, REFERENCE_PRICES

BASE = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(BASE, "models")

CROP_CODES = {k: float(i) for i, k in enumerate(sorted(CROPS))}

HARVEST_FEATURES = ["crop_code", "reference_duration_days", "has_variety",
                    "sow_month_sin", "sow_month_cos", "is_kharif"]

MARKET_FEATURES = ["lag1_price", "lag2_price", "lag3_price",
                   "doy_sin", "doy_cos", "dow"]


# --------------------------------------------------------------- MODEL 2: harvest
def _season_factor(month):
    """
    Agronomic seasonal modifier: crops sown into the monsoon/kharif window run close
    to their reference duration; late-summer and winter sowings are stretched slightly
    by lower temperatures and shorter days. Kept deliberately mild (0.96-1.06).
    """
    # month 1..12 -> factor
    return {
        1: 1.05, 2: 1.04, 3: 1.01, 4: 1.00, 5: 0.99, 6: 0.97,
        7: 0.96, 8: 0.97, 9: 0.99, 10: 1.01, 11: 1.03, 12: 1.05,
    }.get(int(month), 1.0)


def build_harvest_dataset():
    """One row per (crop, variety) x sowing month, target = reference duration x season factor."""
    rows = []
    for crop_key, info in CROPS.items():
        base_duration = float(info["duration_days"])
        entries = [("__base__", None, base_duration)]
        for vk, vv in (info.get("varieties") or {}).items():
            entries.append((vk, vv["name"], float(vv["duration_days"])))
        for _vk, _vn, duration in entries:
            for month in range(1, 13):
                factor = _season_factor(month)
                rows.append({
                    "crop_code": CROP_CODES[crop_key],
                    "reference_duration_days": duration,
                    "has_variety": 1.0 if _vk != "__base__" else 0.0,
                    "sow_month_sin": math.sin(2 * math.pi * month / 12.0),
                    "sow_month_cos": math.cos(2 * math.pi * month / 12.0),
                    "is_kharif": 1.0 if month in (6, 7, 8, 9, 10) else 0.0,
                    "days_to_maturity": duration * factor,
                })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- MODEL 4: market
def build_market_dataset(min_days=60):
    """Lag-feature matrix over the sample/reference series, one row per predicted day."""
    frames = []
    for crop in REFERENCE_PRICES:
        series = build_sample_series(crop, market="reference")
        if not series or len(series) < min_days:
            continue
        prices = [r["modal_price"] for r in series]
        dates = [date.fromisoformat(r["date"]) for r in series]
        rows = []
        for i in range(3, len(prices)):
            d = dates[i]
            doy = d.timetuple().tm_yday
            rows.append({
                "crop": crop,
                "date": d.isoformat(),
                "lag1_price": prices[i - 1],
                "lag2_price": prices[i - 2],
                "lag3_price": prices[i - 3],
                "doy_sin": math.sin(2 * math.pi * doy / 365.0),
                "doy_cos": math.cos(2 * math.pi * doy / 365.0),
                "dow": float(d.weekday()),
                "target_price": prices[i],
            })
        frames.append(pd.DataFrame(rows))
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def _time_split(df, test_fraction=0.2):
    """Split by date so the test set is strictly later than the training set."""
    df = df.sort_values("date")
    cutoff = int(len(df) * (1 - test_fraction))
    return df.iloc[:cutoff], df.iloc[cutoff:]


def _evaluate(model, Xtr, ytr, Xte, yte):
    model.fit(Xtr, ytr)
    pred = model.predict(Xte)
    return {
        "mae": round(float(mean_absolute_error(yte, pred)), 3),
        "rmse": round(float(math.sqrt(mean_squared_error(yte, pred))), 3),
        "r2": round(float(r2_score(yte, pred)), 4),
    }, model


def train_all(verbose=True):
    os.makedirs(MODEL_DIR, exist_ok=True)

    # ---- Model 2: harvest duration
    harvest_df = build_harvest_dataset()
    Xtr, Xte, ytr, yte = _train_test_split_frame(harvest_df, "days_to_maturity")
    rf_metrics, rf_model = _evaluate(
        RandomForestRegressor(n_estimators=200, max_depth=14, random_state=42, n_jobs=-1),
        Xtr, ytr, Xte, yte)
    lr_metrics, lr_model = _evaluate(LinearRegression(), Xtr, ytr, Xte, yte)
    best_name, best_model, best_metrics = (
        ("RandomForestRegressor", rf_model, rf_metrics)
        if rf_metrics["mae"] <= lr_metrics["mae"]
        else ("LinearRegression", lr_model, lr_metrics)
    )
    joblib.dump({
        "model": best_model,
        "algorithm": best_name,
        "feature_names": HARVEST_FEATURES,
        "metrics": best_metrics,
    }, os.path.join(MODEL_DIR, "harvest_regressor.joblib"))

    harvest_report = {
        "name": "Harvest duration prediction",
        "task": "regression (days to maturity)",
        "algorithm": best_name,
        "features": HARVEST_FEATURES,
        "target": "days_to_maturity",
        "selected_metrics": best_metrics,
        "candidates": {"RandomForestRegressor": rf_metrics, "LinearRegression": lr_metrics},
        "training_samples": int(len(harvest_df)),
        "validation": "random 80/20 split",
        "data_provenance": "reference crop/variety durations (services.knowledge_base) with a seasonal adjustment",
        "provenance_note": ("Derived from published reference durations, not from field-observed harvest "
                            "records. High R2 means the model reproduces the reference rule; it is not "
                            "evidence of field accuracy. The app labels harvest output as a reference-based "
                            "estimate."),
        "trained_at": date.today().isoformat(),
    }

    # ---- Model 4: market price
    market_df = build_market_dataset()
    market_report = None
    if not market_df.empty:
        train_df, test_df = _time_split(market_df, 0.2)
        Xtr, ytr = train_df[MARKET_FEATURES], train_df["target_price"]
        Xte, yte = test_df[MARKET_FEATURES], test_df["target_price"]
        rf_metrics, rf_model = _evaluate(
            RandomForestRegressor(n_estimators=200, max_depth=12, random_state=42, n_jobs=-1),
            Xtr, ytr, Xte, yte)
        lr_metrics, lr_model = _evaluate(LinearRegression(), Xtr, ytr, Xte, yte)
        best_name, best_model, best_metrics = (
            ("RandomForestRegressor", rf_model, rf_metrics)
            if rf_metrics["mae"] <= lr_metrics["mae"]
            else ("LinearRegression", lr_model, lr_metrics)
        )
        joblib.dump({
            "model": best_model,
            "algorithm": best_name,
            "feature_names": MARKET_FEATURES,
            "metrics": best_metrics,
        }, os.path.join(MODEL_DIR, "market_price_regressor.joblib"))

        market_report = {
            "name": "Market price prediction",
            "task": "regression (next-day modal price, INR/quintal)",
            "algorithm": best_name,
            "features": MARKET_FEATURES,
            "target": "target_price",
            "selected_metrics": best_metrics,
            "candidates": {"RandomForestRegressor": rf_metrics, "LinearRegression": lr_metrics},
            "training_samples": int(len(train_df)),
            "test_samples": int(len(test_df)),
            "validation": "time-ordered split (older 80% train, newer 20% test)",
            "data_provenance": "sample/reference price series (services.market_data)",
            "provenance_note": ("Trained on the labelled sample/reference series because no live "
                                "AGMARKNET feed is wired yet. Predictions are model output, not "
                                "observed market prices, and the app labels them accordingly."),
            "trained_at": date.today().isoformat(),
        }

    report = {"harvest": harvest_report, "market_price": market_report}
    with open(os.path.join(MODEL_DIR, "market_harvest_metrics.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    if verbose:
        print("[ML] Market + harvest models trained")
        print(json.dumps(report, indent=2)[:1200])
    return report


def _train_test_split_frame(df, target_col, test_size=0.2, seed=42):
    from sklearn.model_selection import train_test_split
    return train_test_split(df[HARVEST_FEATURES], df[target_col], test_size=test_size,
                            random_state=seed)


if __name__ == "__main__":
    train_all()
