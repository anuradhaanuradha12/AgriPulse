"""Manual soil data management + geolocation soil profiling."""
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
from db import get_db
from utils import serialize, error, now
from routes.common import farm_for_request
from services.soil_service import build_soil_profile
from services.soil_analysis import (clean_entry, evaluate_soil, process_soil_entry,
                                    ANALYSIS_FIELDS, FIELD_RANGES)
from services.soil_service import soil_reading_from_profile as _soil_reading_from_profile

bp = Blueprint("soil", __name__, url_prefix="/api/soil")


@bp.post("/data/<farm_id>")
@jwt_required()
def add_soil_data(farm_id):
    """Farmer enters a soil reading (N, P, K, pH, moisture, temperature...)."""
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    d = request.get_json(silent=True) or {}
    rec, errors = clean_entry(d)
    if errors:
        return error("; ".join(errors))
    if all(rec.get(f) is None for f in ANALYSIS_FIELDS):
        return error("Enter at least one soil parameter")
    rec, alerts = process_soil_entry(db=get_db(), farm=farm, rec=rec)
    return jsonify({"entry": serialize(rec), "insights": evaluate_soil(rec), "new_alerts": serialize(alerts)}), 201


@bp.get("/data/<farm_id>")
@jwt_required()
def soil_history(farm_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    limit = min(int(request.args.get("limit", 60)), 500)
    docs = list(get_db().soil_entries.find({"farm_id": farm["_id"]}).sort("timestamp", -1).limit(limit))
    docs.reverse()
    return jsonify({"entries": serialize(docs)})


@bp.get("/data/<farm_id>/latest")
@jwt_required()
def soil_latest(farm_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    doc = get_db().soil_entries.find_one({"farm_id": farm["_id"]}, sort=[("timestamp", -1)])
    if not doc:
        return jsonify({"entry": None, "insights": None})
    return jsonify({"entry": serialize(doc), "insights": evaluate_soil(doc)})


@bp.get("/ranges")
@jwt_required()
def ranges():
    """Expose valid field ranges so the frontend form can validate."""
    return jsonify({"fields": ANALYSIS_FIELDS, "ranges": {k: list(v) for k, v in FIELD_RANGES.items()}})


@bp.post("/profile")
@jwt_required()
def soil_profile():
    """Geolocation soil profiling. Body: {latitude, longitude, farm_id?}"""
    d = request.get_json(silent=True) or {}
    try:
        lat, lon = float(d.get("latitude")), float(d.get("longitude"))
        assert -90 <= lat <= 90 and -180 <= lon <= 180
    except Exception:
        return error("Valid latitude and longitude are required")
    profile = build_soil_profile(lat, lon)
    reading = _soil_reading_from_profile(profile["soil"])
    if d.get("farm_id"):
        farm = farm_for_request(d["farm_id"])
        if not farm:
            return error("Farm not found", 404)
        loc = profile["location"]
        address = ", ".join(x for x in (loc.get("village"), loc.get("district"), loc.get("state"), loc.get("country")) if x)
        get_db().farms.update_one({"_id": farm["_id"]}, {"$set": {
            "latitude": lat, "longitude": lon, "address": address or loc.get("display_name"),
            "soil_profile": profile, "soil_updated_at": now()}})
        try:
            process_soil_entry(get_db(), farm, reading)
        except Exception as exc:
            print(f"[SOIL] profile reading insert skipped: {exc}")
    return jsonify({"profile": profile, "reading": _soil_reading_from_profile(profile["soil"])})
