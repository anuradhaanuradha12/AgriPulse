"""
Train the KrushiIQ Nova models (software edition).

  1. Crop Suitability Classifier  (8 soil/environment features -> crop label)
  2. Irrigation Timing Regressor   (soil + atmosphere -> minutes of irrigation)
  3. Yield Regressor               (crop, soil, weather, fertilizer, area -> t/ha)

Datasets are generated from agronomic crop profiles typical of South-Indian farms,
so the project works out of the box. To use your own field data instead, drop a CSV
at ml/data/crop_dataset.csv with the columns in CROP_FEATURES + "label" and re-run:
  python -m ml.train_models
"""
import os
import json
import numpy as np
import pandas as pd
import joblib
try:
    from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
    from sklearn.model_selection import train_test_split
    from sklearn.metrics import accuracy_score, mean_absolute_error, r2_score
except ImportError as e:
    print(f"[ML] Warning: sklearn unavailable ({e}). ML features will be disabled.")
    RandomForestClassifier = RandomForestRegressor = None
    train_test_split = accuracy_score = mean_absolute_error = r2_score = None

BASE = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(BASE, "models")
DATA_DIR = os.path.join(BASE, "data")

CROP_FEATURES = ["soil_moisture", "soil_temp", "soil_ph", "nitrogen", "phosphorus",
                 "potassium", "air_temp", "air_humidity"]
IRRIGATION_FEATURES = ["soil_moisture", "soil_temp", "bulk_density", "air_temp",
                       "air_humidity", "target_moisture"]
YIELD_FEATURES = ["crop_code", "nitrogen", "phosphorus", "potassium", "soil_ph",
                  "rainfall_mm", "air_temp", "fertilizer_kg_per_acre", "irrigation_adequacy"]

# mean values: moisture %, soil temp C, pH, N, P, K (mg/kg), air temp C, humidity %
CROP_PROFILES = {
    "rice":       [80, 26, 6.2,  80, 45,  40, 27, 82],
    "maize":      [55, 24, 6.3,  78, 48,  20, 23, 65],
    "chickpea":   [30, 22, 7.2,  40, 68,  80, 19, 17],
    "ragi":       [40, 26, 5.8,  50, 30,  35, 27, 60],
    "groundnut":  [38, 27, 6.4,  25, 55,  30, 28, 55],
    "cotton":     [45, 27, 7.0, 118, 46,  20, 25, 80],
    "sugarcane":  [70, 27, 6.8, 100, 40, 120, 29, 75],
    "tomato":     [60, 22, 6.5,  60, 50, 150, 24, 65],
    "banana":     [75, 27, 6.0, 100, 82,  50, 27, 80],
    "coffee":     [60, 20, 6.2, 101, 28,  30, 25, 58],
    "mango":      [35, 29, 5.8,  20, 27,  30, 31, 50],
    "pigeonpea":  [35, 26, 5.8,  20, 68,  20, 27, 48],
}
CROP_CODES = {name: i for i, name in enumerate(CROP_PROFILES)}
FEATURE_STD = [7, 2, 0.4, 12, 8, 12, 2.5, 6]
FEATURE_BOUNDS = [(0, 100), (5, 45), (4.0, 9.0), (0, 200), (0, 150), (0, 250), (-5, 50), (0, 100)]

# Target soil moisture (%) each crop should be irrigated back to
CROP_TARGET_MOISTURE = {
    "rice": 85, "maize": 60, "chickpea": 40, "ragi": 50, "groundnut": 50, "cotton": 55,
    "sugarcane": 75, "tomato": 65, "banana": 75, "coffee": 65, "mango": 45, "pigeonpea": 45,
}
DEFAULT_TARGET_MOISTURE = 60

# Baseline realistic yields (tonnes per hectare) under average management
BASE_YIELD_T_HA = {
    "rice": 4.0, "maize": 3.5, "chickpea": 1.1, "ragi": 2.5, "groundnut": 1.8,
    "cotton": 2.2, "sugarcane": 75.0, "tomato": 25.0, "banana": 30.0, "coffee": 1.2,
    "mango": 8.0, "pigeonpea": 1.2,
}


def build_crop_dataset(samples_per_crop=400, seed=42):
    custom = os.path.join(DATA_DIR, "crop_dataset.csv")
    if os.path.exists(custom):
        print(f"[ML] Using custom crop dataset {custom}")
        return pd.read_csv(custom)
    rng = np.random.default_rng(seed)
    rows = []
    for crop, means in CROP_PROFILES.items():
        data = rng.normal(means, FEATURE_STD, size=(samples_per_crop, len(means)))
        for i, (lo, hi) in enumerate(FEATURE_BOUNDS):
            data[:, i] = np.clip(data[:, i], lo, hi)
        df = pd.DataFrame(data, columns=CROP_FEATURES)
        df["label"] = crop
        rows.append(df)
    return pd.concat(rows, ignore_index=True)


def irrigation_minutes(moisture, soil_temp, bulk_density, air_temp, humidity, target):
    """Physically-motivated water-balance approximation used to label training data."""
    deficit = np.maximum(0.0, target - moisture)
    base = deficit * (bulk_density / 1.3) * 1.2           # denser soil holds more water per % point
    evap = 1 + 0.03 * (air_temp - 25) + 0.01 * (soil_temp - 24) - 0.006 * (humidity - 60)
    return np.maximum(0.0, base * np.clip(evap, 0.5, 2.0))


def build_irrigation_dataset(n=6000, seed=7):
    rng = np.random.default_rng(seed)
    df = pd.DataFrame({
        "soil_moisture": rng.uniform(5, 95, n),
        "soil_temp": rng.uniform(12, 40, n),
        "bulk_density": rng.uniform(1.0, 1.7, n),
        "air_temp": rng.uniform(10, 45, n),
        "air_humidity": rng.uniform(15, 98, n),
        "target_moisture": rng.choice(list(CROP_TARGET_MOISTURE.values()), n).astype(float),
    })
    y = irrigation_minutes(df.soil_moisture, df.soil_temp, df.bulk_density,
                           df.air_temp, df.air_humidity, df.target_moisture)
    df["minutes"] = np.maximum(0, y + rng.normal(0, 1.0, n))
    return df


def yield_t_ha(crop_code, n, p, k, ph, rainfall, air_temp, fert, irrigation_adequacy):
    """Agronomic response function used to label yield training data (tonnes/hectare)."""
    names = list(CROP_CODES)
    crop = names[int(np.clip(np.asarray(crop_code).reshape(-1)[0], 0, len(names) - 1))] if np.ndim(crop_code) == 0 \
        else [names[int(min(max(c, 0), len(names) - 1))] for c in np.asarray(crop_code).reshape(-1)]
    base = BASE_YIELD_T_HA[crop] if np.ndim(crop_code) == 0 else np.array([BASE_YIELD_T_HA[c] for c in crop])
    # Nutrient response: log-shaped, saturating; low pH and drought stress reduce it
    nutr = (np.log1p(n / 45.0) + np.log1p(p / 30.0) + np.log1p(k / 100.0)) / 3.0
    ph_penalty = np.clip(1.0 - 0.12 * np.abs(ph - 6.5), 0.55, 1.0)
    rain_factor = np.clip(rainfall / 700.0, 0.35, 1.35)
    heat = np.clip(1.0 - 0.03 * (air_temp - 30.0) ** 2 / 10.0, 0.5, 1.0)
    fert = np.clip(fert, 0, 400)
    fert_factor = 0.75 + 0.35 * np.log1p(fert / 100.0) / np.log1p(4.0)
    y = base * (0.55 + 0.45 * nutr) * ph_penalty * rain_factor * heat * fert_factor * irrigation_adequacy
    return np.maximum(0.05, y)


def build_yield_dataset(n=7000, seed=11):
    rng = np.random.default_rng(seed)
    codes = rng.integers(0, len(CROP_CODES), n).astype(float)
    n_n = rng.uniform(10, 180, n)
    n_p = rng.uniform(8, 120, n)
    n_k = rng.uniform(15, 220, n)
    ph = rng.uniform(4.8, 8.6, n)
    rain = rng.uniform(300, 2400, n)
    at = rng.uniform(18, 40, n)
    fert = rng.uniform(0, 300, n)
    irr = rng.beta(5, 2, n)  # 0..1 adequacy
    y = yield_t_ha(codes, n_n, n_p, n_k, ph, rain, at, fert, irr)
    return pd.DataFrame({
        "crop_code": codes, "nitrogen": n_n, "phosphorus": n_p, "potassium": n_k,
        "soil_ph": ph, "rainfall_mm": rain, "air_temp": at,
        "fertilizer_kg_per_acre": fert, "irrigation_adequacy": irr, "yield_t_ha": y,
    })


def train_all(verbose=True):
    if RandomForestClassifier is None:
        print("[ML] Cannot train models because sklearn is not available.")
        return {}
    os.makedirs(MODEL_DIR, exist_ok=True)
    metrics = {}

    crop_df = build_crop_dataset()
    X, y = crop_df[CROP_FEATURES], crop_df["label"]
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
    clf = RandomForestClassifier(n_estimators=200, max_depth=18, min_samples_leaf=2,
                                 random_state=42, n_jobs=-1)
    clf.fit(Xtr, ytr)
    metrics["crop_accuracy"] = round(float(accuracy_score(yte, clf.predict(Xte))), 4)
    metrics["crop_feature_importance"] = {f: round(float(i), 4) for f, i in
                                          zip(CROP_FEATURES, clf.feature_importances_)}
    joblib.dump(clf, os.path.join(MODEL_DIR, "crop_classifier.joblib"))

    irr_df = build_irrigation_dataset()
    X, y = irr_df[IRRIGATION_FEATURES], irr_df["minutes"]
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, random_state=42)
    reg = RandomForestRegressor(n_estimators=150, max_depth=16, random_state=42, n_jobs=-1)
    reg.fit(Xtr, ytr)
    pred = reg.predict(Xte)
    metrics["irrigation_mae_minutes"] = round(float(mean_absolute_error(yte, pred)), 3)
    metrics["irrigation_r2"] = round(float(r2_score(yte, pred)), 4)
    joblib.dump(reg, os.path.join(MODEL_DIR, "irrigation_regressor.joblib"))

    yld_df = build_yield_dataset()
    X, y = yld_df[YIELD_FEATURES], yld_df["yield_t_ha"]
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, random_state=42)
    yreg = RandomForestRegressor(n_estimators=200, max_depth=20, random_state=42, n_jobs=-1)
    yreg.fit(Xtr, ytr)
    pred = yreg.predict(Xte)
    metrics["yield_mae_t_ha"] = round(float(mean_absolute_error(yte, pred)), 3)
    metrics["yield_r2"] = round(float(r2_score(yte, pred)), 4)
    metrics["yield_feature_importance"] = {f: round(float(i), 4) for f, i in
                                           zip(YIELD_FEATURES, yreg.feature_importances_)}
    joblib.dump(yreg, os.path.join(MODEL_DIR, "yield_regressor.joblib"))

    with open(os.path.join(MODEL_DIR, "metrics.json"), "w") as f:
        json.dump(metrics, f, indent=2)
    if verbose:
        print("[ML] Models trained:", json.dumps(metrics, indent=2))
    return metrics


if __name__ == "__main__":
    train_all()
