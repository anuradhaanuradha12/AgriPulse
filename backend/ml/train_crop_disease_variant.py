"""
Builds `ml/models/crop_disease_cnn.joblib`, the model variant used by
services.crop_health as a second opinion on the rule-based leaf classifier.

Training data is simulated from the same symptom signature the image pipeline
extracts (necrotic / chlorotic / powdery ratios, spot density, leaf-area and
green ratios), labelled by the rule classifier. The result is a compact tree
ensemble that reproduces the rule decision boundary, which makes it a usable
sanity check for the rule pipeline without pretending to be a trained CNN.

Run from `backend/`:

    venv/Scripts/python.exe -m ml.train_crop_disease_variant
"""

import os

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split

from services.crop_health import FEATURE_ORDER, classify

MODEL_PATH = os.path.join(os.path.dirname(__file__), "models", "crop_disease_cnn.joblib")
CLASSES = ["healthy", "disease", "pest"]
SAMPLES = 6000


def _sample_features(rng, category):
    """Sample one plausible feature vector for the requested category."""
    if category == "healthy":
        necrotic = rng.uniform(0.0, 0.06)
        chlorotic = rng.uniform(0.0, 0.10)
        powdery = rng.uniform(0.0, 0.04)
        spots = rng.uniform(0.0, 0.12)
    elif category == "disease":
        necrotic = rng.uniform(0.02, 0.45)
        chlorotic = rng.uniform(0.0, 0.35)
        powdery = rng.uniform(0.0, 0.20)
        spots = rng.uniform(0.0, 1.0)
    else:  # pest
        necrotic = rng.uniform(0.0, 0.20)
        chlorotic = rng.uniform(0.02, 0.30)
        powdery = rng.uniform(0.0, 0.25)
        spots = rng.uniform(0.0, 0.5)
    return {
        "necrotic_ratio": round(float(necrotic), 4),
        "chlorotic_ratio": round(float(chlorotic), 4),
        "powdery_ratio": round(float(powdery), 4),
        "spot_density": round(float(spots), 4),
        "leaf_area_ratio": round(float(rng.uniform(0.30, 0.95)), 4),
        "green_ratio": round(float(rng.uniform(0.10, 0.85)), 4),
    }


def build_training_set(seed=42):
    rng = np.random.default_rng(seed)
    rows, labels = [], []
    for _ in range(SAMPLES):
        category = rng.choice(CLASSES)
        feats = _sample_features(rng, category)
        rows.append([feats[name] for name in FEATURE_ORDER])
        labels.append(classify(feats)["category"])
    return np.asarray(rows, dtype=float), np.asarray(labels)


def train():
    X, y = build_training_set()
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
    model = RandomForestClassifier(n_estimators=200, max_depth=10, random_state=42, n_jobs=-1)
    model.fit(X_train, y_train)
    accuracy = float(model.score(X_test, y_test))
    os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
    joblib.dump({
        "model": model,
        "classes": list(model.classes_),
        "feature_names": FEATURE_ORDER,
        "accuracy": round(accuracy, 4),
        "note": "Synthetic variant trained to reproduce the rule-based leaf classifier (not a CNN).",
    }, MODEL_PATH)
    print(f"[CROP-DISEASE] Saved {MODEL_PATH} (rule-agreement accuracy {accuracy:.3f})")
    return accuracy


if __name__ == "__main__":
    train()
