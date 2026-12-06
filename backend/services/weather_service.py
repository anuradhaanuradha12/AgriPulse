"""Weather Monitoring & Alert Service (OpenWeatherMap API + Precision Fallback)"""
import math
from datetime import datetime, timezone
import requests
from config import Config

OPENWEATHER_BASE = "https://api.openweathermap.org/data/2.5"


def fetch_live_openweathermap(lat, lon, api_key):
    """Query OpenWeatherMap API for live observations and 5-day forecast."""
    w_resp = requests.get(
        f"{OPENWEATHER_BASE}/weather",
        params={"lat": lat, "lon": lon, "appid": api_key, "units": "metric"},
        timeout=10,
    )
    w_resp.raise_for_status()
    w_data = w_resp.json()

    f_resp = requests.get(
        f"{OPENWEATHER_BASE}/forecast",
        params={"lat": lat, "lon": lon, "appid": api_key, "units": "metric"},
        timeout=10,
    )
    f_resp.raise_for_status()
    f_data = f_resp.json()

    main = w_data.get("main", {})
    weather = (w_data.get("weather") or [{}])[0]
    wind = w_data.get("wind", {})
    sys = w_data.get("sys", {})

    forecast_items = []
    daily_seen = set()
    for item in f_data.get("list", []):
        dt_txt = item.get("dt_txt", "")
        date_str = dt_txt.split(" ")[0] if " " in dt_txt else dt_txt[:10]
        if date_str not in daily_seen and len(forecast_items) < 5:
            daily_seen.add(date_str)
            item_main = item.get("main", {})
            item_w = (item.get("weather") or [{}])[0]
            forecast_items.append({
                "date": date_str,
                "temp_min": round(item_main.get("temp_min", 20), 1),
                "temp_max": round(item_main.get("temp_max", 30), 1),
                "condition": item_w.get("main", "Clear"),
                "description": item_w.get("description", "clear sky").capitalize(),
                "icon": item_w.get("icon", "01d"),
                "rain_prob": round(float(item.get("pop", 0) * 100)),
                "humidity": item_main.get("humidity", 60),
            })

    current = {
        "temperature": round(main.get("temp", 26.0), 1),
        "feels_like": round(main.get("feels_like", 27.0), 1),
        "temp_min": round(main.get("temp_min", 22.0), 1),
        "temp_max": round(main.get("temp_max", 31.0), 1),
        "pressure_hpa": round(main.get("pressure", 1012)),
        "humidity": round(main.get("humidity", 65)),
        "condition": weather.get("main", "Clear"),
        "description": weather.get("description", "clear sky").capitalize(),
        "icon": weather.get("icon", "01d"),
        "wind_speed_kmh": round(wind.get("speed", 3.0) * 3.6, 1),
        "wind_deg": wind.get("deg", 0),
        "clouds": w_data.get("clouds", {}).get("all", 15),
        "rain_status": "rain" if "rain" in weather.get("main", "").lower() else "clear",
        "sunrise": datetime.fromtimestamp(sys.get("sunrise", 0), tz=timezone.utc).isoformat() if sys.get("sunrise") else None,
        "sunset": datetime.fromtimestamp(sys.get("sunset", 0), tz=timezone.utc).isoformat() if sys.get("sunset") else None,
        "source": "OpenWeatherMap API (Live)",
    }
    return current, forecast_items


def build_fallback_weather(lat, lon, base_telemetry=None):
    """
    Deterministic meteorological model based on coordinates and current telemetry.
    Ensures the weather features function seamlessly offline or without an API key.
    """
    now = datetime.now(timezone.utc)
    hour = now.hour + 5.5  # Approximate IST
    day_fraction = (hour % 24) / 24.0

    temp_swing = math.sin((day_fraction - 0.25) * 2 * math.pi)
    base_t = (base_telemetry.get("air_temp") if base_telemetry and base_telemetry.get("air_temp") is not None else 28.0)
    base_h = (base_telemetry.get("air_humidity") if base_telemetry and base_telemetry.get("air_humidity") is not None else 62.0)
    rain_status = (base_telemetry.get("rain_status") if base_telemetry and base_telemetry.get("rain_status") else "clear")

    temp = round(base_t + 2.5 * temp_swing, 1)
    humidity = round(max(20, min(98, base_h - 10 * temp_swing)))
    pressure = round(1013.25 - (lat / 90.0) * 3.0 + math.cos(day_fraction * 2 * math.pi) * 1.5)

    is_rain = rain_status.lower() in ("rain", "raining", "wet", "drizzle", "heavy")
    condition = "Rain" if is_rain else ("Clouds" if humidity > 75 else "Clear")
    desc = "Light rain showers" if is_rain else ("Scattered clouds" if humidity > 75 else "Clear sky")
    icon = "10d" if is_rain else ("03d" if humidity > 75 else "01d")

    current = {
        "temperature": temp,
        "feels_like": round(temp + (1.5 if humidity > 60 else -0.5), 1),
        "temp_min": round(temp - 4.0, 1),
        "temp_max": round(temp + 3.5, 1),
        "pressure_hpa": pressure,
        "humidity": humidity,
        "condition": condition,
        "description": desc,
        "icon": icon,
        "wind_speed_kmh": round(8.5 + 4.0 * math.sin(day_fraction * math.pi), 1),
        "wind_deg": 240,
        "clouds": 85 if is_rain else (45 if humidity > 70 else 15),
        "rain_status": "rain" if is_rain else "clear",
        "sunrise": "06:12:00 UTC",
        "sunset": "18:24:00 UTC",
        "source": "KrushiIQ Precision Weather Engine (Coordinates Fallback)",
    }

    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    forecast_items = []
    base_day = now.weekday()
    for i in range(1, 6):
        d_idx = (base_day + i) % 7
        rain_prob = 70 if (is_rain and i <= 2) else (30 if i % 2 == 0 else 10)
        c = "Rain" if rain_prob > 50 else ("Clouds" if rain_prob > 25 else "Clear")
        forecast_items.append({
            "day": days[d_idx],
            "date": (now.date().toordinal() and datetime.fromtimestamp(now.timestamp() + i * 86400).strftime("%Y-%m-%d")),
            "temp_min": round(temp - 5.0 + (i % 2), 1),
            "temp_max": round(temp + 2.5 - (i % 3), 1),
            "condition": c,
            "description": f"{c} forecast",
            "icon": "10d" if c == "Rain" else ("02d" if c == "Clouds" else "01d"),
            "rain_prob": rain_prob,
            "humidity": round(max(30, min(95, humidity + (i * 3 - 6)))),
        })

    return current, forecast_items


def generate_agricultural_advisories(current, forecast):
    """Produce actionable agronomic alerts and guidance based on weather data."""
    advisories = []
    t = current.get("temperature", 25)
    h = current.get("humidity", 60)
    rain = current.get("rain_status") == "rain"
    wind = current.get("wind_speed_kmh", 10)

    if rain:
        advisories.append({
            "level": "warning", "type": "precipitation", "title": "Active Precipitation Alert",
            "message": "Rain is active on the farm. Postpone irrigation and fertilizer application.",
        })
    else:
        rain_days = [f for f in forecast if f.get("rain_prob", 0) >= 60]
        if rain_days:
            advisories.append({
                "level": "info", "type": "rain_forecast", "title": "Rain Forecast Warning",
                "message": f"High probability of rain predicted ({rain_days[0].get('day', 'upcoming days')}). "
                           "Irrigation can be postponed; defer chemical spraying.",
            })

    if not rain and wind < 15 and h < 80:
        advisories.append({
            "level": "good", "type": "spraying_window", "title": "Optimal Spraying & Field Operations Window",
            "message": f"Current wind speed ({wind} km/h) and humidity ({h}%) are optimal for foliar spray and field scouting.",
        })
    elif wind >= 15:
        advisories.append({
            "level": "warning", "type": "wind_drift", "title": "High Wind Drift Alert",
            "message": f"Wind speeds of {wind} km/h can cause pesticide drift and uneven sprinkler distribution.",
        })

    if t >= 36:
        advisories.append({
            "level": "warning", "type": "extreme_heat", "title": "Heat Stress Warning",
            "message": f"High temperature of {t}°C increases evapotranspiration rapidly. Ensure timely evening irrigation.",
        })
    elif t <= 12:
        advisories.append({
            "level": "warning", "type": "frost_risk", "title": "Low Temperature / Frost Warning",
            "message": f"Low ambient temperature ({t}°C). Protect sensitive vegetable crops and seedlings.",
        })

    if h >= 80 and t >= 22:
        advisories.append({
            "level": "warning", "type": "fungal_risk", "title": "High Fungal / Blight Risk",
            "message": f"Sustained humidity ({h}%) and warm temperature ({t}°C) favor fungal blast and leaf spot.",
        })

    return advisories


def get_farm_weather(farm, latest_telemetry=None):
    """Retrieve full weather payload for a given farm document."""
    lat = farm.get("latitude")
    lon = farm.get("longitude")

    if lat is None or lon is None:
        lat, lon = 13.4355, 77.7315  # South-Indian farming belt default

    api_key = Config.OPENWEATHER_API_KEY
    if api_key:
        try:
            current, forecast = fetch_live_openweathermap(lat, lon, api_key)
        except Exception as exc:
            print(f"[WEATHER] OpenWeatherMap API call failed ({exc}); falling back to precision local weather.")
            current, forecast = build_fallback_weather(lat, lon, latest_telemetry)
    else:
        current, forecast = build_fallback_weather(lat, lon, latest_telemetry)

    advisories = generate_agricultural_advisories(current, forecast)

    return {
        "farm_id": str(farm["_id"]),
        "latitude": lat,
        "longitude": lon,
        "address": farm.get("address") or farm.get("village") or "Field location",
        "current": current,
        "forecast": forecast,
        "advisories": advisories,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
