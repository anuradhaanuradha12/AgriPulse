from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
from db import get_db
from utils import error
from routes.common import farm_for_request
from services.weather_service import get_farm_weather, build_fallback_weather, generate_agricultural_advisories

bp = Blueprint("weather", __name__, url_prefix="/api/weather")


@bp.get("/<farm_id>")
@jwt_required()
def farm_weather(farm_id):
    """Retrieve live weather, pressure, and agricultural forecast advisories for a farm."""
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)

    latest_reading = get_db().sensor_data.find_one({"farm_id": farm["_id"]}, sort=[("timestamp", -1)])
    payload = get_farm_weather(farm, latest_reading)
    return jsonify(payload)


@bp.get("/coordinates")
@jwt_required()
def coordinates_weather():
    """Retrieve weather data for arbitrary coordinates (e.g. while selecting farm location)."""
    try:
        lat = float(request.args.get("lat"))
        lon = float(request.args.get("lon"))
        assert -90 <= lat <= 90 and -180 <= lon <= 180
    except Exception:
        return error("Valid lat and lon query parameters are required")

    current, forecast = build_fallback_weather(lat, lon)
    advisories = generate_agricultural_advisories(current, forecast)
    return jsonify({
        "latitude": lat,
        "longitude": lon,
        "current": current,
        "forecast": forecast,
        "advisories": advisories,
    })
