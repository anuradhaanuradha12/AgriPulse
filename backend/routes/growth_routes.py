"""Growth tracking, crop cycles and yield prediction routes."""
from datetime import date, timedelta
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
from db import get_db
from utils import serialize, error, now, to_oid
from routes.common import farm_for_request
from services.advisory import current_growth_stage, harvest_prediction
from services.harvest_checklist import build_harvest_checklist
from services.weather_service import get_farm_weather
from services.knowledge_base import CROPS
from ml.predictor import predict_yield

bp = Blueprint("growth", __name__, url_prefix="/api/growth")


def _parse_date(v):
    try:
        return date.fromisoformat(str(v)[:10])
    except (TypeError, ValueError):
        return None


@bp.post("/sowing/<farm_id>")
@jwt_required()
def record_sowing(farm_id):
    """Record sowing for a farm: starts the crop cycle + growth tracking."""
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    d = request.get_json(silent=True) or {}
    crop = (d.get("crop") or farm.get("crop") or "").lower()
    info = CROPS.get(crop)
    if not info:
        return error("Set a known crop on the farm or send 'crop' in the body")
    sowing_date = _parse_date(d.get("sowing_date")) or date.today()
    db = get_db()
    db.crop_cycles.update_many({"farm_id": farm["_id"], "status": "active"}, {"$set": {"status": "completed"}})
    cycle = {"farm_id": farm["_id"], "crop": crop, "sowing_date": sowing_date.isoformat(),
             "expected_harvest_date": (sowing_date.fromordinal(sowing_date.toordinal() + info["duration_days"])).isoformat(),
             "status": "active", "created_at": now()}
    cycle["_id"] = db.crop_cycles.insert_one(cycle).inserted_id
    db.farms.update_one({"_id": farm["_id"]}, {"$set": {"sowing_date": sowing_date.isoformat(), "crop": crop}})
    return jsonify({"cycle": serialize(cycle)}), 201


@bp.get("/stage/<farm_id>")
@jwt_required()
def stage(farm_id):
    """Current growth stage for the farm's active cycle (feature 25)."""
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    db = get_db()
    cycle = db.crop_cycles.find_one({"farm_id": farm["_id"], "status": "active"}, sort=[("created_at", -1)])
    sowing_date = (cycle or {}).get("sowing_date") or farm.get("sowing_date")
    if not sowing_date:
        return jsonify({"cycle": None, "growth": None,
                        "message": "No sowing recorded yet. Record sowing to start growth tracking."})
    crop = (cycle or {}).get("crop") or farm.get("crop")
    growth = current_growth_stage(crop, sowing_date)
    events = list(db.crop_events.find({"farm_id": farm["_id"], "cycle_id": (cycle or {}).get("_id")})
                  .sort("date", -1).limit(50))
    return jsonify({"cycle": serialize(cycle), "growth": growth, "events": serialize(events)})


@bp.post("/event/<farm_id>")
@jwt_required()
def add_event(farm_id):
    """Log a growth observation: {date?, note?, photo_stage?}"""
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    d = request.get_json(silent=True) or {}
    db = get_db()
    cycle = db.crop_cycles.find_one({"farm_id": farm["_id"], "status": "active"})
    if not cycle:
        return error("Record sowing first to start a crop cycle", 400)
    event = {"farm_id": farm["_id"], "cycle_id": cycle["_id"],
             "date": (d.get("date") or date.today().isoformat())[:10],
             "note": (d.get("note") or "")[:500], "stage_observed": (d.get("stage_observed") or "")[:60],
             "created_at": now()}
    event["_id"] = db.crop_events.insert_one(event).inserted_id
    return jsonify({"event": serialize(event)}), 201


@bp.delete("/event/<farm_id>/<event_id>")
@jwt_required()
def delete_event(farm_id, event_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    res = get_db().crop_events.delete_one({"_id": to_oid(event_id), "farm_id": farm["_id"]})
    if not res.deleted_count:
        return error("Event not found", 404)
    return jsonify({"deleted": True})


@bp.get("/cycles/<farm_id>")
@jwt_required()
def cycles(farm_id):
    """Cycle history with per-cycle yield prediction summary."""
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    docs = list(get_db().crop_cycles.find({"farm_id": farm["_id"]}).sort("sowing_date", -1).limit(20))
    return jsonify({"cycles": serialize(docs)})


@bp.get("/harvest-checklist/<farm_id>")
@jwt_required()
def harvest_checklist(farm_id):
    """Go/no-go harvest readiness checklist (NF-13)."""
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    db = get_db()
    reading = db.soil_entries.find_one({"farm_id": farm["_id"]}, sort=[("timestamp", -1)])
    tasks = list(db.tasks.find({"farm_id": farm["_id"], "status": {"$ne": "done"}}).limit(20))
    cutoff = (date.today() - timedelta(days=7)).isoformat()
    water_log = db.water_logs.find_one({"farm_id": farm["_id"], "date": {"$gte": cutoff}}, sort=[("date", -1)])
    weather = get_farm_weather(farm, reading)
    result = build_harvest_checklist(farm, weather=weather, latest_reading=reading,
                                     open_tasks=serialize(tasks), recent_water_log=serialize(water_log))
    return jsonify(result)


@bp.post("/yield/<farm_id>")
@jwt_required()
def yield_prediction(farm_id):
    """ML yield prediction (feature 22) for the farm's crop (feature body overrides)."""
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    d = request.get_json(silent=True) or {}
    db = get_db()
    crop = (d.get("crop") or farm.get("crop") or "").lower()
    if crop not in CROPS:
        return error("Set a known crop on the farm or send 'crop' in the body")

    latest = db.soil_entries.find_one({"farm_id": farm["_id"]}, sort=[("timestamp", -1)])
    if not latest:
        return error("Enter soil data first - yield prediction needs soil values", 400)
    soil = {"nitrogen": latest.get("nitrogen"), "phosphorus": latest.get("phosphorus"),
            "potassium": latest.get("potassium"), "soil_ph": latest.get("soil_ph")}
    weather = {"rainfall_mm": float(d.get("rainfall_mm") or 800), "air_temp": float(d.get("air_temp") or 27)}
    fertilizer = float(d.get("fertilizer_kg_per_acre") or 100)

    # Irrigation adequacy from method + water logs coverage
    adequacy = {"drip": 0.9, "sprinkler": 0.8, "flood": 0.7, "rainfed": 0.45}.get(
        d.get("method") or farm.get("irrigation_method") or "drip", 0.75)
    logs = list(db.water_logs.find({"farm_id": farm["_id"]}).limit(60))
    if logs:
        coverage = min(1.0, len(logs) / 20.0)
        adequacy = min(1.0, adequacy * (0.7 + 0.3 * coverage))

    prev_cycles = list(db.crop_cycles.find({"farm_id": farm["_id"], "crop": crop, "actual_yield_t_ha": {"$exists": True}})
                       .sort("sowing_date", -1).limit(3))
    previous_yield = prev_cycles[0]["actual_yield_t_ha"] if prev_cycles else d.get("previous_yield")

    result = predict_yield(crop, soil, weather, fertilizer_kg_per_acre=fertilizer,
                           irrigation_adequacy=adequacy, previous_yield=previous_yield)
    if result:
        result["area_acres"] = float(farm.get("area_acres") or 1.0)
        result["estimated_total_tonnes"] = round(result["yield_t_ha"] * 2.47105 * result["area_acres"], 2)
        result["irrigation_adequacy_used"] = round(adequacy, 2)
        db.recommendations.insert_one({"farm_id": farm["_id"], "type": "yield", "result": result, "created_at": now()})
    return jsonify(result)
