"""Loads the trained Random Forest models (training them on first run if missing)."""
import os
import json
import math
import threading
from datetime import date, timedelta
import joblib
import pandas as pd
from ml.train_models import (MODEL_DIR, CROP_FEATURES, IRRIGATION_FEATURES, YIELD_FEATURES,
                             train_all, CROP_TARGET_MOISTURE, DEFAULT_TARGET_MOISTURE,
                             BASE_YIELD_T_HA, CROP_CODES)

_lock = threading.Lock()
_crop_model = None
_irr_model = None
_yield_model = None
_harvest_artifact = None
_market_artifact = None
_extra_loaded = False


def _load():
    global _crop_model, _irr_model, _yield_model
    with _lock:
        if _crop_model is not None:
            return
        crop_path = os.path.join(MODEL_DIR, "crop_classifier.joblib")
        irr_path = os.path.join(MODEL_DIR, "irrigation_regressor.joblib")
        yld_path = os.path.join(MODEL_DIR, "yield_regressor.joblib")
        try:
            if not (os.path.exists(crop_path) and os.path.exists(irr_path) and os.path.exists(yld_path)):
                print("[ML] Model files not found - training now (takes a few seconds)...")
                train_all()
            
            if os.path.exists(crop_path):
                _crop_model = joblib.load(crop_path)
                _irr_model = joblib.load(irr_path)
                _yield_model = joblib.load(yld_path)
            else:
                print("[ML] Sklearn is unavailable, cannot load models.")
        except Exception as exc:  # e.g. scikit-learn version mismatch
            print(f"[ML] Could not load saved models ({exc}); disabling ML models.")
            _crop_model = _irr_model = _yield_model = None


def warm_up():
    _load()


def model_metrics():
    path = os.path.join(MODEL_DIR, "metrics.json")
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return {}


def _load_extra():
    """Lazily load the harvest + market models (they are optional side models)."""
    global _harvest_artifact, _market_artifact, _extra_loaded
    with _lock:
        if _extra_loaded:
            return
        _extra_loaded = True
        for attr, name in (("_harvest_artifact", "harvest_regressor.joblib"),
                           ("_market_artifact", "market_price_regressor.joblib")):
            path = os.path.join(MODEL_DIR, name)
            try:
                artifact = joblib.load(path) if os.path.exists(path) else None
            except Exception as exc:
                print(f"[ML] Could not load {name} ({exc}); that side model is disabled.")
                artifact = None
            globals()[attr] = artifact


def _extra_metrics():
    path = os.path.join(MODEL_DIR, "market_harvest_metrics.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {}


def predict_harvest_days(crop, variety_key=None, sowing_date=None):
    """Model-adjusted days-to-maturity. Returns None when the model is unavailable."""
    from services.knowledge_base import CROPS
    _load_extra()
    if not _harvest_artifact or not _extra_metrics():
        return None
    info = CROPS.get((crop or "").lower())
    if not info:
        return None
    varieties = info.get("varieties") or {}
    variety = varieties.get((variety_key or "").lower()) if variety_key else None
    duration = float(variety["duration_days"] if variety else info["duration_days"])
    try:
        d0 = date.fromisoformat(str(sowing_date)[:10])
    except (TypeError, ValueError):
        d0 = date.today()
    month = d0.month
    crop_codes = {k: float(i) for i, k in enumerate(sorted(CROPS))}
    row = pd.DataFrame([[crop_codes.get((crop or "").lower(), 0.0), duration,
                         1.0 if variety else 0.0,
                         math.sin(2 * math.pi * month / 12.0),
                         math.cos(2 * math.pi * month / 12.0),
                         1.0 if month in (6, 7, 8, 9, 10) else 0.0]],
                       columns=_harvest_artifact["feature_names"])
    days = float(_harvest_artifact["model"].predict(row)[0])
    return {
        "model_days_to_maturity": round(days, 1),
        "model_algorithm": _harvest_artifact["algorithm"],
        "model_expected_harvest_date": (d0 + timedelta(days=round(days))).isoformat(),
        "delta_vs_reference_days": round(days - duration, 1),
        "label": ("Model-adjusted estimate from reference crop durations - not a field-observed "
                  "harvest record."),
    }


def predict_market_price(crop, series, horizon_days=1):
    """Next-day modal price from the trained lag model. None when unavailable."""
    _load_extra()
    if not _market_artifact or not series or len(series) < 3:
        return None
    prices = [float(r["modal_price"]) for r in series]
    next_date = date.fromisoformat(series[-1]["date"][:10]) + timedelta(days=horizon_days)
    doy = next_date.timetuple().tm_yday
    row = pd.DataFrame([[prices[-1], prices[-2], prices[-3],
                         math.sin(2 * math.pi * doy / 365.0),
                         math.cos(2 * math.pi * doy / 365.0),
                         float(next_date.weekday())]],
                       columns=_market_artifact["feature_names"])
    predicted = float(_market_artifact["model"].predict(row)[0])
    reference = prices[-1]
    metrics = (_extra_metrics().get("market_price") or {}).get("selected_metrics") or {}
    return {
        "predicted_price": round(predicted, 2),
        "for_date": next_date.isoformat(),
        "reference_last_price": round(reference, 2),
        "change_percent": round((predicted - reference) / reference * 100, 2) if reference else None,
        "algorithm": _market_artifact["algorithm"],
        "model_metrics": metrics,
        "label": ("Model prediction trained on the sample/reference price series - not an "
                  "observed market price."),
    }


def full_model_registry():
    """Honest model registry for the AI Model Management view."""
    base = model_metrics()
    extra = _extra_metrics()
    registry = [
        {
            "key": "crop_recommendation",
            "name": "Crop suitability recommendation",
            "task": "classification (crop label)",
            "algorithm": "RandomForestClassifier",
            "features": CROP_FEATURES,
            "metrics": {"accuracy": base.get("crop_accuracy")},
            "feature_importance": base.get("crop_feature_importance"),
            "data_provenance": "simulated agronomic crop profiles (ml/train_models.py)",
            "label": "Trained and evaluated, but on simulated profiles - not field survey data.",
            "artifact": "crop_classifier.joblib",
        },
        {
            "key": "irrigation_timing",
            "name": "Irrigation timing",
            "task": "regression (minutes of irrigation)",
            "algorithm": "RandomForestRegressor",
            "features": IRRIGATION_FEATURES,
            "metrics": {"mae_minutes": base.get("irrigation_mae_minutes"),
                        "r2": base.get("irrigation_r2")},
            "data_provenance": "water-balance-labelled simulation (ml/train_models.py)",
            "label": "Trained and evaluated, but on a physically-motivated simulated labeler.",
            "artifact": "irrigation_regressor.joblib",
        },
        {
            "key": "yield_prediction",
            "name": "Yield prediction",
            "task": "regression (t/ha)",
            "algorithm": "RandomForestRegressor",
            "features": YIELD_FEATURES,
            "metrics": {"mae_t_ha": base.get("yield_mae_t_ha"), "r2": base.get("yield_r2")},
            "feature_importance": base.get("yield_feature_importance"),
            "data_provenance": "agronomic response-function simulation (ml/train_models.py)",
            "label": "Trained and evaluated, but on a simulated response function.",
            "artifact": "yield_regressor.joblib",
        },
        {
            "key": "harvest_prediction",
            "name": "Harvest duration prediction",
            "task": (extra.get("harvest") or {}).get("task"),
            "algorithm": (extra.get("harvest") or {}).get("algorithm"),
            "features": (extra.get("harvest") or {}).get("features"),
            "metrics": (extra.get("harvest") or {}).get("selected_metrics"),
            "candidates": (extra.get("harvest") or {}).get("candidates"),
            "validation": (extra.get("harvest") or {}).get("validation"),
            "data_provenance": (extra.get("harvest") or {}).get("data_provenance"),
            "label": (extra.get("harvest") or {}).get("provenance_note"),
            "artifact": "harvest_regressor.joblib",
        },
        {
            "key": "market_price",
            "name": "Market price prediction",
            "task": (extra.get("market_price") or {}).get("task"),
            "algorithm": (extra.get("market_price") or {}).get("algorithm"),
            "features": (extra.get("market_price") or {}).get("features"),
            "metrics": (extra.get("market_price") or {}).get("selected_metrics"),
            "candidates": (extra.get("market_price") or {}).get("candidates"),
            "validation": (extra.get("market_price") or {}).get("validation"),
            "data_provenance": (extra.get("market_price") or {}).get("data_provenance"),
            "label": (extra.get("market_price") or {}).get("provenance_note"),
            "artifact": "market_price_regressor.joblib",
        },
    ]
    return {
        "models": registry,
        "trained_count": sum(1 for m in registry if m.get("metrics")),
        "note": ("Every entry above was actually trained with scikit-learn and evaluated on a held-out "
                 "split. None of them is trained on surveyed field data, so their metrics measure how "
                 "well they reproduce their own labeling process, not real-world field accuracy."),
    }


def predict_crop(features: dict, top_n=5):
    _load()
    row = pd.DataFrame([[float(features.get(f, 0) or 0) for f in CROP_FEATURES]], columns=CROP_FEATURES)
    probs = _crop_model.predict_proba(row)[0]
    ranked = sorted(zip(_crop_model.classes_, probs), key=lambda x: x[1], reverse=True)[:top_n]
    return {
        "recommended_crop": ranked[0][0],
        "confidence": round(float(ranked[0][1]), 4),
        "alternatives": [{"crop": c, "probability": round(float(p), 4)} for c, p in ranked],
        "inputs": {f: float(row.iloc[0][f]) for f in CROP_FEATURES},
    }


def target_moisture_for(crop):
    return CROP_TARGET_MOISTURE.get((crop or "").lower(), DEFAULT_TARGET_MOISTURE)


def predict_irrigation(features: dict, crop=None, bulk_density=1.35, rain_status="clear"):
    _load()
    target = float(features.get("target_moisture") or target_moisture_for(crop))
    values = {
        "soil_moisture": float(features.get("soil_moisture", 0) or 0),
        "soil_temp": float(features.get("soil_temp", 24) or 24),
        "bulk_density": float(features.get("bulk_density") or bulk_density or 1.35),
        "air_temp": float(features.get("air_temp", 25) or 25),
        "air_humidity": float(features.get("air_humidity", 60) or 60),
        "target_moisture": target,
    }
    row = pd.DataFrame([[values[f] for f in IRRIGATION_FEATURES]], columns=IRRIGATION_FEATURES)
    minutes = max(0.0, float(_irr_model.predict(row)[0]))
    raining = str(rain_status or "clear").lower() in ("rain", "raining", "wet", "heavy", "drizzle")
    if values["soil_moisture"] >= target or raining:
        minutes = 0.0
    minutes = round(minutes, 1)
    # 1 minute of drip irrigation ~ 8 litres per 100 m2 plot (configurable assumption)
    return {
        "irrigation_minutes": minutes,
        "water_volume_litres": round(minutes * 8.0, 1),
        "needs_irrigation": minutes >= 1.0,
        "target_moisture": target,
        "skipped_due_to_rain": raining,
        "inputs": values,
    }


def predict_yield(crop, soil: dict, weather: dict, fertilizer_kg_per_acre=100.0,
                  irrigation_adequacy=0.8, previous_yield=None):
    """Estimate yield (t/ha) for a crop from soil, weather and management inputs."""
    _load()
    crop = (crop or "").lower()
    if crop not in CROP_CODES:
        return None
    values = {
        "crop_code": float(CROP_CODES[crop]),
        "nitrogen": float(soil.get("nitrogen", 60) or 60),
        "phosphorus": float(soil.get("phosphorus", 35) or 35),
        "potassium": float(soil.get("potassium", 110) or 110),
        "soil_ph": float(soil.get("soil_ph", 6.5) or 6.5),
        "rainfall_mm": float(weather.get("rainfall_mm", 800) or 800),
        "air_temp": float(weather.get("air_temp", 27) or 27),
        "fertilizer_kg_per_acre": float(fertilizer_kg_per_acre or 0),
        "irrigation_adequacy": float(min(1.0, max(0.0, irrigation_adequacy or 0.8))),
    }
    row = pd.DataFrame([[values[f] for f in YIELD_FEATURES]], columns=YIELD_FEATURES)
    predicted = float(_yield_model.predict(row)[0])
    result = {
        "crop": crop,
        "yield_t_ha": round(predicted, 2),
        "confidence_note": "Random Forest regression on simulated agronomic data",
        "inputs": values,
    }
    if previous_yield:
        try:
            prev = float(previous_yield)
            result["previous_yield_t_ha"] = prev
            result["change_vs_previous"] = round((predicted - prev) / prev * 100, 1) if prev > 0 else None
        except (TypeError, ValueError):
            pass
    return result
