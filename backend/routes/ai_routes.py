from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
from db import get_db
from utils import error, now, serialize
from routes.common import farm_for_request
from ml.predictor import predict_crop, predict_irrigation, predict_yield
from services.gemini_service import generate_agronomy_response
from services.advisory import current_growth_stage
from services.weather_service import get_farm_weather

bp = Blueprint("ai", __name__, url_prefix="/api/ai")


@bp.post("/agronomist")
@jwt_required()
def agronomist():
    """
    Body: {farm_id, crop?, symptoms?, irrigation_method?, question?, mode: "report"|"chat"}
    Header: X-Language: kn | te | hi | mr | ta | pa | es | en
    """
    d = request.get_json(silent=True) or {}
    farm = farm_for_request(d.get("farm_id"))
    if not farm:
        return error("Farm not found", 404)
    db = get_db()
    reading = db.soil_entries.find_one({"farm_id": farm["_id"]}, sort=[("timestamp", -1)])
    soil = (farm.get("soil_profile") or {}).get("soil")
    crop = (d.get("crop") or farm.get("crop") or "").strip()
    growth = current_growth_stage(farm.get("crop"), farm.get("sowing_date")) if farm.get("sowing_date") else None
    weather = get_farm_weather(farm, reading)

    context = {
        "farm": farm, "soil": soil, "latest_reading": reading, "crop": crop,
        "symptoms": (d.get("symptoms") or "").strip(),
        "irrigation_method": d.get("irrigation_method") or farm.get("irrigation_method"),
        "growth": growth, "weather": {"current": weather.get("current")},
    }
    if reading:
        context["crop_prediction"] = predict_crop(reading)
        context["irrigation"] = predict_irrigation(reading, crop=crop,
                                                   bulk_density=(soil or {}).get("bulk_density", 1.35),
                                                   rain_status=reading.get("rain_status"))
        if crop:
            context["yield"] = predict_yield(crop,
                                             {k: reading.get(k) for k in ("nitrogen", "phosphorus", "potassium", "soil_ph")},
                                             {"rainfall_mm": 800, "air_temp": reading.get("air_temp") or 27})
    language = request.headers.get("X-Language") or d.get("language") or "en"
    result = generate_agronomy_response(context, (d.get("question") or "").strip() or None,
                                        language, d.get("mode", "report"))
    db.recommendations.insert_one({"farm_id": farm["_id"], "type": "ai_" + d.get("mode", "report"),
                                   "result": {"text": result["text"], "engine": result["engine"],
                                              "language": result["language"], "question": d.get("question")},
                                   "created_at": now()})
    result["context"] = serialize({"crop_prediction": context.get("crop_prediction"),
                                   "irrigation": context.get("irrigation"),
                                   "growth": context.get("growth")})
    return jsonify(result)
