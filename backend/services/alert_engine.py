"""
Scheduled weather-driven alert generation (feature FR-14 / section 16.2).

Soil-entry alerts are produced whenever a farmer saves a reading. This module covers the
other half: a background worker that pulls the forecast on a timer and raises weather
alerts on its own, honouring per-farm preferences and thresholds.
"""
import threading
import time
from datetime import timedelta, timezone

from config import Config
from utils import now, serialize
from extensions import socketio
from services.weather_service import get_farm_weather

CATEGORIES = ("weather", "soil", "nutrient", "irrigation")

THRESHOLD_BOUNDS = {
    "max_air_temp": (20.0, 55.0),
    "min_air_temp": (-10.0, 25.0),
    "max_humidity": (40.0, 100.0),
    "min_moisture": (0.0, 70.0),
    "max_moisture": (40.0, 100.0),
    "min_ph": (3.0, 7.0),
    "max_ph": (6.5, 10.0),
    "rain_prob": (30.0, 100.0),
    "max_wind_kmh": (5.0, 80.0),
}

_worker_started = False


def default_preferences():
    th = Config.WEATHER_ALERT_THRESHOLDS
    return {
        "enabled": True,
        "categories": {c: True for c in CATEGORIES},
        "thresholds": {
            "max_air_temp": th["max_air_temp"],
            "min_air_temp": th["min_air_temp"],
            "max_humidity": th["max_humidity"],
            "min_moisture": th["min_moisture"],
            "max_moisture": th["max_moisture"],
            "min_ph": th["min_ph"],
            "max_ph": th["max_ph"],
            "rain_prob": 60.0,
            "max_wind_kmh": 15.0,
        },
        "refresh_minutes": Config.ALERT_REFRESH_MINUTES,
    }


def normalize_preferences(payload, base=None):
    """Merge a partial preferences payload onto defaults, dropping anything invalid."""
    prefs = default_preferences()
    if base:
        for key in ("enabled",):
            if key in base:
                prefs[key] = bool(base[key])
        for cat, on in (base.get("categories") or {}).items():
            if cat in prefs["categories"]:
                prefs["categories"][cat] = bool(on)
        for name, val in (base.get("thresholds") or {}).items():
            if name in prefs["thresholds"]:
                try:
                    prefs["thresholds"][name] = float(val)
                except (TypeError, ValueError):
                    pass
        if base.get("refresh_minutes"):
            prefs["refresh_minutes"] = int(base["refresh_minutes"])

    payload = payload or {}
    if "enabled" in payload:
        prefs["enabled"] = bool(payload["enabled"])
    for cat, on in (payload.get("categories") or {}).items():
        if cat in prefs["categories"]:
            prefs["categories"][cat] = bool(on)
    for name, val in (payload.get("thresholds") or {}).items():
        if name not in prefs["thresholds"]:
            continue
        try:
            num = float(val)
        except (TypeError, ValueError):
            continue
        lo, hi = THRESHOLD_BOUNDS[name]
        prefs["thresholds"][name] = round(min(max(num, lo), hi), 1)
    if payload.get("refresh_minutes") is not None:
        try:
            prefs["refresh_minutes"] = min(max(int(payload["refresh_minutes"]), 5), 1440)
        except (TypeError, ValueError):
            pass

    # Guard rails: a min_ph above max_ph would make every soil acidic.
    t = prefs["thresholds"]
    if t["min_ph"] > t["max_ph"]:
        t["min_ph"], t["max_ph"] = t["max_ph"], t["min_ph"]
    if t["min_moisture"] > t["max_moisture"]:
        t["min_moisture"], t["max_moisture"] = t["max_moisture"], t["min_moisture"]
    if t["min_air_temp"] > t["max_air_temp"]:
        t["min_air_temp"], t["max_air_temp"] = t["max_air_temp"], t["min_air_temp"]
    return prefs


def resolve_preferences(farm):
    return normalize_preferences(None, farm.get("alert_preferences") or {})


def _candidates(weather, prefs, reading):
    """Turn a weather payload (plus a fresh soil reading) into alert candidates."""
    th = prefs["thresholds"]
    cur = weather.get("current") or {}
    forecast = weather.get("forecast") or []
    out = []
    t = cur.get("temperature")
    h = cur.get("humidity")
    wind = cur.get("wind_speed_kmh", 0)
    rain = cur.get("rain_status") == "rain"

    if rain:
        out.append({
            "type": "rain_observed", "severity": "high", "category": "weather",
            "title": "Rainfall Reported", "message": "Rain is falling at the farm. Postpone irrigation and fertilizer application.",
            "value": "rain", "threshold": "clear",
        })

    wet_days = [f for f in forecast[:3] if (f.get("rain_prob") or 0) >= th["rain_prob"]]
    if wet_days and not rain:
        day = wet_days[0]
        out.append({
            "type": "rain_forecast", "severity": "medium", "category": "weather",
            "title": "Rain Forecast Warning",
            "message": f"{day.get('rain_prob')}% chance of rain on {day.get('day', 'an upcoming day')}. "
                       "Irrigation can be postponed; defer chemical spraying.",
            "value": day.get("rain_prob"), "threshold": th["rain_prob"],
        })

    if t is not None and t >= th["max_air_temp"]:
        out.append({
            "type": "extreme_heat", "severity": "high", "category": "weather",
            "title": "Extreme Heat Warning",
            "message": f"Ambient air temperature is {t}°C. Severe evapotranspiration; irrigate in the evening and shade seedlings.",
            "value": t, "threshold": th["max_air_temp"],
        })
    elif t is not None and t <= th["min_air_temp"]:
        out.append({
            "type": "low_temperature", "severity": "high", "category": "weather",
            "title": "Low Temperature / Frost Warning",
            "message": f"Ambient air temperature dropped to {t}°C. High risk of cold injury to tender crops.",
            "value": t, "threshold": th["min_air_temp"],
        })

    hot = [f for f in forecast[:3] if (f.get("temp_max") or 0) >= th["max_air_temp"]]
    if hot and not (t is not None and t >= th["max_air_temp"]):
        out.append({
            "type": "heatwave_forecast", "severity": "medium", "category": "weather",
            "title": "Heatwave in Forecast",
            "message": f"{hot[0].get('day', 'An upcoming day')} is forecast to reach {hot[0].get('temp_max')}°C. "
                       "Plan irrigation and harvest labour around the peak.",
            "value": hot[0].get("temp_max"), "threshold": th["max_air_temp"],
        })

    cold = [f for f in forecast[:3] if (f.get("temp_min") or 0) <= th["min_air_temp"]]
    if cold and not (t is not None and t <= th["min_air_temp"]):
        out.append({
            "type": "frost_forecast", "severity": "medium", "category": "weather",
            "title": "Frost Risk in Forecast",
            "message": f"{cold[0].get('day', 'An upcoming day')} may drop to {cold[0].get('temp_min')}°C. "
                       "Cover nurseries and delay transplanting.",
            "value": cold[0].get("temp_min"), "threshold": th["min_air_temp"],
        })

    if h is not None and h >= th["max_humidity"]:
        out.append({
            "type": "high_humidity", "severity": "medium", "category": "weather",
            "title": "High Humidity Alert (Blight Risk)",
            "message": f"Air humidity is {h}%. Persistent dampness fosters fungal and bacterial foliar diseases.",
            "value": h, "threshold": th["max_humidity"],
        })

    if wind is not None and wind >= th["max_wind_kmh"]:
        out.append({
            "type": "wind_drift", "severity": "medium", "category": "weather",
            "title": "High Wind Drift Warning",
            "message": f"Wind speed is {wind} km/h. Avoid spraying to prevent drift; check sprinkler uniformity.",
            "value": wind, "threshold": th["max_wind_kmh"],
        })

    if reading:
        moist = reading.get("soil_moisture")
        if moist is not None and moist <= th["min_moisture"]:
            out.append({
                "type": "severe_drought", "severity": "high", "category": "irrigation",
                "title": "Severe Soil Moisture Deficit",
                "message": f"Soil moisture is {moist}%, below your {th['min_moisture']}% floor. Irrigate immediately.",
                "value": moist, "threshold": th["min_moisture"],
            })
        elif moist is not None and moist >= th["max_moisture"]:
            out.append({
                "type": "waterlogging", "severity": "medium", "category": "irrigation",
                "title": "Soil Waterlogging Warning",
                "message": f"Soil moisture is {moist}%. Check drainage to prevent anaerobic root asphyxiation.",
                "value": moist, "threshold": th["max_moisture"],
            })
        ph = reading.get("soil_ph")
        if ph is not None and (ph < th["min_ph"] or ph > th["max_ph"]):
            acidic = ph < th["min_ph"]
            out.append({
                "type": "acidic_soil" if acidic else "alkaline_soil",
                "severity": "medium", "category": "soil",
                "title": "Acidic Soil Condition" if acidic else "Alkaline Soil Condition",
                "message": f"Soil pH is {ph}. Nutrient bioavailability is restricted; "
                           + ("apply agricultural lime." if acidic else "apply gypsum and compost."),
                "value": ph, "threshold": th["min_ph"] if acidic else th["max_ph"],
            })
    return out


def _is_fresh(timestamp, hours=24):
    """Mongo returns naive datetimes unless tz_aware is set, so normalise before comparing."""
    if not timestamp:
        return False
    try:
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        return timestamp > now() - timedelta(hours=hours)
    except (TypeError, AttributeError):
        return False


def refresh_farm_alerts(db, farm, force=False):
    """Refresh one farm's weather alerts. Returns the alerts that were newly created."""
    prefs = resolve_preferences(farm)
    if not prefs["enabled"] and not force:
        return []

    if farm.get("latitude") is None or farm.get("longitude") is None:
        return []

    reading = db.soil_entries.find_one({"farm_id": farm["_id"]}, sort=[("timestamp", -1)])
    if reading and not _is_fresh(reading.get("timestamp")):
        reading = None

    weather = get_farm_weather(farm, reading)
    cutoff = now() - timedelta(minutes=Config.ALERT_COOLDOWN_MINUTES)
    created = []

    for cand in _candidates(weather, prefs, reading):
        if not prefs["categories"].get(cand["category"], True):
            continue
        if db.alerts.find_one({"farm_id": farm["_id"], "type": cand["type"], "created_at": {"$gte": cutoff}}):
            continue
        alert = {
            "farm_id": farm["_id"], "type": cand["type"], "category": cand["category"],
            "severity": cand["severity"], "title": cand["title"], "message": cand["message"],
            "value": cand.get("value"), "threshold": cand.get("threshold"),
            "source": "weather_worker", "read": False, "created_at": now(),
        }
        alert["_id"] = db.alerts.insert_one(alert).inserted_id
        created.append(alert)
        socketio.emit(f"alerts_{farm['_id']}", serialize(alert), to=f"farm_{farm['_id']}")
        socketio.emit("alerts_admin", serialize(alert), to="admins")

    return created


def refresh_all_farms(db=None, force=False):
    """One pass of the scheduled job over every farm with a known location."""
    if db is None:
        from db import get_db
        db = get_db()
    farms_checked = 0
    total_created = 0
    for farm in db.farms.find({"latitude": {"$ne": None}, "longitude": {"$ne": None}}):
        try:
            created = refresh_farm_alerts(db, farm, force=force)
        except Exception as exc:  # one bad farm must not stall the pass
            print(f"[ALERTS] refresh failed for farm {farm.get('_id')}: {exc}")
            continue
        farms_checked += 1
        total_created += len(created)
    return {"farms_checked": farms_checked, "alerts_created": total_created}


def _loop():
    while True:
        try:
            result = refresh_all_farms()
            if result["farms_checked"]:
                print(f"[ALERTS] {result['farms_checked']} farms refreshed, "
                      f"{result['alerts_created']} new alerts")
        except Exception as exc:
            print(f"[ALERTS] worker pass failed: {exc}")
        time.sleep(max(Config.ALERT_REFRESH_MINUTES, 5) * 60)


def start_worker():
    """Start the daemon scheduler thread once per process. Returns the thread or None."""
    global _worker_started
    if _worker_started:
        return None
    if not Config.ALERT_WORKER_ENABLED:
        print("[ALERTS] background worker disabled (ALERT_WORKER_ENABLED=false)")
        return None
    _worker_started = True
    thread = threading.Thread(target=_loop, name="alert-worker", daemon=True)
    thread.start()
    print(f"[ALERTS] background worker running every {Config.ALERT_REFRESH_MINUTES} minutes")
    return thread
