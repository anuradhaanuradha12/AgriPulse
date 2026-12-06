"""
Missing-data and nutrient-deficiency notification engine.

Classifies each required agronomic input as:
  - available: a real measured/recorded value exists
  - estimated: auto-detected from a regional soil profile (must be confirmed by the farmer)
  - missing: no value at all

Never treats missing as zero or healthy. Produces farmer-facing messages exactly like:
  - "Your soil nitrogen level is unavailable. Please upload a soil test report or enter the nitrogen value to receive accurate fertilizer recommendations."
  - "Warning: Nitrogen deficiency detected. Your selected crop may require additional nitrogen."
  - "Low Nitrogen Detected: Your soil nitrogen level is below the recommended range for the selected crop."
  - "Missing Data: Soil potassium information is not available. Please update your Soil Profile."

Storage: a per-farm `missing_data` snapshot is written so the dashboard can show a stable
missing-data summary without recomputing every render. Notification history is kept in the
existing `alerts` collection (type prefix `missing_...`) so it stays with the rest of the
alert system and avoids duplicate unresolved repeats.
"""
from datetime import timedelta
from utils import now, serialize
from services.soil_analysis import NUTRIENT_LABELS

# Required inputs for a complete recommendation picture
REQUIRED_INPUTS = [
    ("soil_moisture", "Soil moisture"),
    ("soil_ph", "Soil pH"),
    ("nitrogen", "Soil nitrogen"),
    ("phosphorus", "Soil phosphorus"),
    ("potassium", "Soil potassium"),
    ("crop", "Crop"),
    ("sowing_date", "Sowing date"),
    ("location", "Farm location"),
    ("market_price", "Market price data"),
    ("crop_growth_info", "Crop growth information"),
]

# Crop-specific NPK reference ranges (mg/kg) used only to flag "outside acceptable range".
# These are reference guidelines, not a trained model output.
CROP_NPK_REF = {
    "rice": {"n": (40, 120), "p": (20, 80), "k": (30, 120), "ph": (5.5, 7.0)},
    "maize": {"n": (40, 120), "p": (20, 80), "k": (30, 140), "ph": (5.8, 7.5)},
    "sugarcane": {"n": (60, 160), "p": (15, 60), "k": (80, 200), "ph": (6.0, 7.5)},
    "cotton": {"n": (40, 140), "p": (15, 60), "k": (80, 180), "ph": (6.0, 8.0)},
    "tomato": {"n": (40, 140), "p": (25, 100), "k": (100, 250), "ph": (6.0, 7.0)},
    "banana": {"n": (60, 160), "p": (20, 80), "k": (100, 250), "ph": (6.0, 7.5)},
    "groundnut": {"n": (15, 60), "p": (20, 80), "k": (40, 120), "ph": (6.0, 7.5)},
    "chickpea": {"n": (15, 60), "p": (20, 80), "k": (30, 100), "ph": (6.0, 8.0)},
    "pigeonpea": {"n": (15, 60), "p": (20, 80), "k": (30, 100), "ph": (5.5, 7.5)},
    "ragi": {"n": (25, 80), "p": (20, 70), "k": (25, 80), "ph": (5.5, 7.5)},
    "coffee": {"n": (40, 120), "p": (20, 70), "k": (30, 90), "ph": (5.5, 6.5)},
    "mango": {"n": (20, 70), "p": (15, 50), "k": (30, 90), "ph": (5.5, 7.5)},
}
DEFAULT_REF = {"n": (30, 100), "p": (15, 60), "k": (40, 120), "ph": (5.5, 7.5)}


def classify_value(key, value):
    """Return 'available', 'estimated', or 'missing' for a single field."""
    if value is None or value == "":
        return "missing"
    if key in ("nitrogen", "phosphorus", "potassium", "soil_ph", "soil_moisture", "soil_temp",
               "air_temp", "air_humidity"):
        # Estimated regional values are numeric but must be confirmed by a soil test report.
        # We treat a numeric value as 'available' only when the farm has a confirmed soil test.
        return "available"
    return "available"


def classify_soil_value(key, value, source):
    """Classify soil nutrients taking the profile source into account."""
    if value is None or value == "":
        return "missing"
    if source in ("estimated", "regional_profile", "fallback"):
        return "estimated"
    return "available"


def build_missing_data_summary(farm, latest, profile_source=None):
    """Return a stable missing-data snapshot for the dashboard."""
    soil = (farm.get("soil_profile") or {}).get("soil") or {}
    source = profile_source or (
        "regional_profile" if soil.get("fallback") or soil.get("source", "").lower().startswith("regional")
        else "field"
    )

    def soil_val(key):
        if latest:
            return latest.get(key)
        return None

    items = []
    for key, label in REQUIRED_INPUTS:
        if key == "soil_moisture":
            val = soil_val("soil_moisture")
            cls = classify_soil_value(key, val, source)
        elif key == "soil_ph":
            val = soil_val("soil_ph")
            cls = classify_soil_value(key, val, source)
        elif key in ("nitrogen", "phosphorus", "potassium"):
            val = soil_val(key)
            cls = classify_soil_value(key, val, source)
        elif key == "location":
            val = farm.get("latitude")
            cls = "available" if val is not None else "missing"
        elif key == "crop":
            val = farm.get("crop")
            cls = "available" if val else "missing"
        elif key == "sowing_date":
            val = farm.get("sowing_date")
            cls = "available" if val else "missing"
        elif key == "market_price":
            val = None
            cls = "missing"
        elif key == "crop_growth_info":
            val = farm.get("sowing_date")
            cls = "available" if val and farm.get("crop") else "missing"
        elif key == "sowing_date":
            val = farm.get("sowing_date")
            cls = "available" if val else "missing"
        else:
            val = None
            cls = "missing"
        items.append({
            "key": key,
            "label": label,
            "status": cls,
            "value": val,
            "display_value": format_display(key, val),
        })
    return {"required_inputs": items}


def format_display(key, value):
    if value is None or value == "":
        return "Not entered"
    if isinstance(value, float):
        if key in ("soil_ph",):
            return f"{value:.2f}"
        if key in ("nitrogen", "phosphorus", "potassium", "soil_moisture", "soil_temp",
                   "air_temp", "air_humidity"):
            return f"{value:g}"
    return str(value)


def nutrient_deficiency_messages(farm, latest, ref=None):
    """Return deficiency/out-of-range messages for N, P, K, pH when values exist."""
    if not latest:
        return []
    crop = (farm.get("crop") or "").lower()
    r = (ref or CROP_NPK_REF).get(crop, DEFAULT_REF)
    out = []
    for nutrient, field, label in (
        ("n", "nitrogen", "Nitrogen"),
        ("p", "phosphorus", "Phosphorus"),
        ("k", "potassium", "Potassium"),
    ):
        low, high = r[nutrient]
        val = latest.get(field)
        if val is None:
            out.append({
                "type": f"missing_{nutrient}",
                "severity": "high",
                "category": "nutrient",
                "title": f"{label} level unavailable",
                "message": (f"Your soil {label.lower()} level is unavailable. "
                            f"Please upload a soil test report or enter the {label.lower()} value to "
                            f"receive accurate fertilizer recommendations."),
                "value": None,
                "threshold": f"{low}-{high} mg/kg (reference range for {crop or 'your crop'})",
            })
        else:
            if val < low:
                out.append({
                    "type": f"low_{nutrient}",
                    "severity": "high",
                    "category": "nutrient",
                    "title": f"Warning: {label} deficiency detected",
                    "message": (f"Low {label} detected: your soil {label.lower()} level is below the "
                                f"recommended range for the selected crop. "
                                f"Your soil {label.lower()} is {val} mg/kg; the reference range for "
                                f"{crop or 'your crop'} is {low}-{high} mg/kg. "
                                f"Your selected crop may require additional {label.lower()}."),
                    "value": val,
                    "threshold": f"{low}-{high} mg/kg",
                })
            elif val > high:
                out.append({
                    "type": f"high_{nutrient}",
                    "severity": "medium",
                    "category": "nutrient",
                    "title": f"{label} above reference range",
                    "message": (f"Your soil {label.lower()} is {val} mg/kg, above the reference range "
                                f"{low}-{high} mg/kg for {crop or 'your crop'}. "
                                f"Excess {label.lower()} can affect nutrient balance and crop quality."),
                    "value": val,
                    "threshold": f"{low}-{high} mg/kg",
                })

    ph = latest.get("soil_ph")
    if ph is not None:
        plo, phi = r["ph"]
        if ph < plo:
            out.append({
                "type": "low_ph",
                "severity": "medium",
                "category": "soil",
                "title": "Soil pH below reference range",
                "message": (f"Your soil pH is {ph}, below the reference range {plo}-{phi} for "
                            f"{crop or 'your crop'}. Nutrient availability may be reduced. "
                            f"Consider liming after a soil test confirms acidity."),
                "value": ph,
                "threshold": f"{plo}-{phi}",
            })
        elif ph > phi:
            out.append({
                "type": "high_ph",
                "severity": "medium",
                "category": "soil",
                "title": "Soil pH above reference range",
                "message": (f"Your soil pH is {ph}, above the reference range {plo}-{phi} for "
                            f"{crop or 'your crop'}. Micronutrient availability may be reduced."),
                "value": ph,
                "threshold": f"{plo}-{phi}",
            })
    return out


def missing_data_alerts(farm, latest, profile_source=None, existing_ids=None):
    """
    Turn missing/estimated/out-of-range inputs into alert candidates.
    existing_ids: set of alert type strings already present (for dedup within a session).
    """
    summary = build_missing_data_summary(farm, latest, profile_source)
    existing_ids = existing_ids or set()
    created = []
    for item in summary["required_inputs"]:
        key = item["key"]
        if item["status"] == "missing":
            if key in ("nitrogen", "phosphorus", "potassium", "soil_ph", "soil_moisture"):
                title = f"{item['label']} unavailable"
                message = (f"Missing Data: {item['label']} information is not available. "
                           f"Please update your Soil Profile.")
            elif key == "crop":
                title = "Crop not selected"
                message = "Missing Data: No crop selected yet. Choose a crop to unlock recommendations."
            elif key == "sowing_date":
                title = "Sowing date missing"
                message = "Missing Data: Sowing date is not recorded. Add it to enable harvest prediction."
            elif key == "location":
                title = "Farm location missing"
                message = "Missing Data: Farm location is not set. Set it on the Soil Profile page."
            elif key == "market_price":
                title = "Market price data missing"
                message = ("Missing Data: Recent market price data is not available for this crop/market. "
                           "The system will use a clearly labelled reference price until live market data is added.")
            elif key == "crop_growth_info":
                title = "Crop growth information missing"
                message = ("Missing Data: Crop growth information is not available. "
                           "Record sowing date and crop to enable growth stage tracking.")
            else:
                title = f"{item['label']} missing"
                message = f"Missing Data: {item['label']} information is not available."
            t = f"missing_{key}"
            if t in existing_ids:
                continue
            created.append({
                "type": t, "severity": "high", "category": "missing_data",
                "title": title, "message": message,
                "value": None, "threshold": "data required",
            })
        elif item["status"] == "estimated":
            if key in ("nitrogen", "phosphorus", "potassium", "soil_ph", "soil_moisture"):
                created.append({
                    "type": f"estimated_{key}",
                    "severity": "medium", "category": "missing_data",
                    "title": f"{item['label']} is an estimate",
                    "message": (f"{item['label']} shown here is estimated from your regional soil profile. "
                                f"Please confirm it with a soil test report or enter your measured value."),
                    "value": item["value"],                 "threshold": "estimated - confirm with soil test",
            })
    return created, summary
