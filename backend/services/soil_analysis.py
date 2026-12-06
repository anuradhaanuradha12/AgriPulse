"""
Shared pipeline for manually entered soil readings (replaces the IoT telemetry ingestion).
Every reading runs the same analysis chain: store -> NPK / environment alerts -> WebSocket emit.
"""
from datetime import timedelta
from config import Config
from extensions import socketio
from utils import now, serialize
from ml.predictor import target_moisture_for

ANALYSIS_FIELDS = ["soil_moisture", "soil_temp", "soil_ph", "nitrogen", "phosphorus", "potassium",
                   "air_temp", "air_humidity"]
NUTRIENT_LABELS = {"nitrogen": "Nitrogen (N)", "phosphorus": "Phosphorus (P)", "potassium": "Potassium (K)"}


def farm_room(farm_id):
    return f"farm_{farm_id}"


def clean_entry(payload):
    """Validate and normalise a farmer-entered soil reading."""
    rec = {}
    errors = []
    for f in ANALYSIS_FIELDS:
        raw = payload.get(f)
        if raw in (None, ""):
            rec[f] = None
            continue
        try:
            val = round(float(raw), 2)
        except (TypeError, ValueError):
            rec[f] = None
            errors.append(f"{f} is not a number")
            continue
        lo, hi = FIELD_RANGES[f]
        if not (lo <= val <= hi):
            errors.append(f"{f} must be between {lo} and {hi}")
        rec[f] = val
    rain = str(payload.get("rain_status") or "clear").strip().lower()[:20]
    rec["rain_status"] = rain if rain in ("clear", "rain", "drizzle", "heavy") else "clear"
    rec["notes"] = str(payload.get("notes") or "")[:500]
    return rec, errors


FIELD_RANGES = {
    "soil_moisture": (0, 100), "soil_temp": (-10, 60), "soil_ph": (0, 14),
    "nitrogen": (0, 500), "phosphorus": (0, 300), "potassium": (0, 600),
    "air_temp": (-20, 55), "air_humidity": (0, 100),
    "rain_status": ("clear", "drizzle", "rain", "heavy"),
}


def evaluate_soil(rec):
    """Turn one soil reading into agronomic insights (deficiencies, pH class, moisture status)."""
    insights = {}
    for nutrient, threshold in Config.NPK_THRESHOLDS.items():
        val = rec.get(nutrient)
        if val is None:
            insights[nutrient] = None
        elif val < threshold:
            insights[nutrient] = "Low"
        elif val < threshold * 1.75:
            insights[nutrient] = "Optimal"
        else:
            insights[nutrient] = "High"
    ph = rec.get("soil_ph")
    insights["ph_class"] = None if ph is None else (
        "Acidic" if ph < 5.5 else "Slightly acidic" if ph < 6.2 else
        "Neutral" if ph <= 7.3 else "Slightly alkaline" if ph <= 8.0 else "Alkaline")
    moist = rec.get("soil_moisture")
    insights["moisture_status"] = None if moist is None else (
        "Dry" if moist < 30 else "Adequate" if moist < 75 else "Moist" if moist < 90 else "Waterlogged")
    insights["target_moisture"] = target_moisture_for(rec.get("crop"))
    return insights


def _check_alerts(db, farm_id, rec):
    created = []
    cutoff = now() - timedelta(minutes=10)
    candidates = []

    for nutrient, threshold in Config.NPK_THRESHOLDS.items():
        val = rec.get(nutrient)
        if val is not None and val < threshold:
            candidates.append({
                "type": f"low_{nutrient}", "severity": "high", "category": "nutrient",
                "title": f"{NUTRIENT_LABELS[nutrient]} deficiency",
                "message": f"{NUTRIENT_LABELS[nutrient]} is {val} mg/kg, below the optimal {threshold} mg/kg.",
                "value": val, "threshold": threshold,
            })

    if str(rec.get("rain_status", "")).lower() in ("rain", "heavy", "drizzle"):
        candidates.append({
            "type": "rain_observed", "severity": "medium", "category": "weather",
            "title": "Rainfall Reported",
            "message": "Rain reported at the farm. Postpone irrigation and fertilizer application.",
            "value": rec.get("rain_status"), "threshold": "clear",
        })

    air_t = rec.get("air_temp")
    if air_t is not None:
        if air_t >= Config.WEATHER_ALERT_THRESHOLDS["max_air_temp"]:
            candidates.append({
                "type": "extreme_heat", "severity": "high", "category": "weather",
                "title": "Extreme Heat Warning",
                "message": f"Ambient air temperature is {air_t}°C. Severe evapotranspiration; ensure evening watering and seedling shade.",
                "value": air_t, "threshold": Config.WEATHER_ALERT_THRESHOLDS["max_air_temp"],
            })
        elif air_t <= Config.WEATHER_ALERT_THRESHOLDS["min_air_temp"]:
            candidates.append({
                "type": "low_temperature", "severity": "high", "category": "weather",
                "title": "Low Temperature / Frost Warning",
                "message": f"Ambient air temperature dropped to {air_t}°C. High risk of cold injury to tender crops.",
                "value": air_t, "threshold": Config.WEATHER_ALERT_THRESHOLDS["min_air_temp"],
            })

    hum = rec.get("air_humidity")
    if hum is not None and hum >= Config.WEATHER_ALERT_THRESHOLDS["max_humidity"]:
        candidates.append({
            "type": "high_humidity", "severity": "medium", "category": "weather",
            "title": "High Humidity Alert (Blight Risk)",
            "message": f"Air humidity is {hum}%. Persistent dampness fosters fungal and bacterial foliar diseases.",
            "value": hum, "threshold": Config.WEATHER_ALERT_THRESHOLDS["max_humidity"],
        })

    moist = rec.get("soil_moisture")
    if moist is not None:
        if moist <= Config.WEATHER_ALERT_THRESHOLDS["min_moisture"]:
            candidates.append({
                "type": "severe_drought", "severity": "high", "category": "soil",
                "title": "Severe Soil Moisture Deficit",
                "message": f"Soil moisture dropped to {moist}%. Crop is under acute water stress; irrigate immediately.",
                "value": moist, "threshold": Config.WEATHER_ALERT_THRESHOLDS["min_moisture"],
            })
        elif moist >= Config.WEATHER_ALERT_THRESHOLDS["max_moisture"]:
            candidates.append({
                "type": "waterlogging", "severity": "medium", "category": "soil",
                "title": "Soil Waterlogging Warning",
                "message": f"Soil moisture reached {moist}%. Check drainage channels to prevent anaerobic root asphyxiation.",
                "value": moist, "threshold": Config.WEATHER_ALERT_THRESHOLDS["max_moisture"],
            })
        elif moist <= 35:
            candidates.append({
                "type": "low_moisture", "severity": "medium", "category": "soil",
                "title": "Low Soil Moisture",
                "message": "Soil moisture is " + str(moist) + "%. Consider light irrigation before the crop enters peak demand.",
                "value": moist, "threshold": 35,
            })

    ph = rec.get("soil_ph")
    if ph is not None:
        if ph < Config.WEATHER_ALERT_THRESHOLDS["min_ph"]:
            candidates.append({
                "type": "acidic_soil", "severity": "medium", "category": "soil",
                "title": "Acidic Soil Condition",
                "message": f"Soil pH is {ph} (acidic). Nutrient bioavailability restricted. Consider agricultural lime amendment.",
                "value": ph, "threshold": Config.WEATHER_ALERT_THRESHOLDS["min_ph"],
            })
        elif ph > Config.WEATHER_ALERT_THRESHOLDS["max_ph"]:
            candidates.append({
                "type": "alkaline_soil", "severity": "medium", "category": "soil",
                "title": "Alkaline Soil Condition",
                "message": f"Soil pH is {ph} (alkaline). Micronutrient lockout risk. Apply agricultural gypsum and compost.",
                "value": ph, "threshold": Config.WEATHER_ALERT_THRESHOLDS["max_ph"],
            })

    for c in candidates:
        recent = db.alerts.find_one({"farm_id": farm_id, "type": c["type"], "created_at": {"$gte": cutoff}})
        if recent:
            continue
        alert = {
            "farm_id": farm_id, "type": c["type"], "category": c.get("category", "general"),
            "severity": c["severity"], "title": c["title"], "message": c["message"],
            "value": c.get("value"), "threshold": c.get("threshold"), "read": False, "created_at": now(),
        }
        alert["_id"] = db.alerts.insert_one(alert).inserted_id
        created.append(alert)
    return created


def process_soil_entry(db, farm, rec):
    """Store a manual soil entry, derive alerts and emit them over WebSocket."""
    farm_id = farm["_id"]
    rec.update({"farm_id": farm_id, "crop": farm.get("crop") or "", "timestamp": now()})
    rec["_id"] = db.soil_entries.insert_one(dict(rec)).inserted_id

    alerts = _check_alerts(db, farm_id, rec)
    frame = serialize(rec)
    frame["insights"] = evaluate_soil(rec)
    frame["new_alerts"] = serialize(alerts)
    socketio.emit(f"soil_{farm_id}", frame, to=farm_room(farm_id))
    socketio.emit("soil_admin", frame, to="admins")
    for a in alerts:
        socketio.emit(f"alerts_{farm_id}", serialize(a), to=farm_room(farm_id))
    return rec, alerts
