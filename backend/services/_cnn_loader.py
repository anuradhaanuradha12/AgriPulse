"""
Private helper used by services.crop_health to optionally load the
`crop_disease_cnn.joblib` model variant (if present in ml/models).

This module intentionally does not import sklearn at module level and does
not raise on missing models: crop health stays software-only if no model
is dropped in.
"""

import os
import joblib


def load_cnn_variant(model_dir):
    """Return a dict describing the model variant, or None if unavailable."""
    path = os.path.join(model_dir, "crop_disease_cnn.joblib")
    if not os.path.exists(path):
        return None
    try:
        payload = joblib.load(path)
        model = payload.get("model")
        if model is None:
            return None
        return {
            "model": model,
            "classes": [str(c) for c in payload.get("classes", ["healthy", "disease", "pest"])],
            "feature_names": payload.get("feature_names",
                                          ["necrotic_ratio", "chlorotic_ratio",
                                           "powdery_ratio", "spot_density",
                                           "leaf_area_ratio", "green_ratio"]),
            "source": path,
        }
    except Exception:
        return None
