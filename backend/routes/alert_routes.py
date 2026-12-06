from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
from db import get_db
from utils import serialize, error
from routes.common import farm_for_request
from services.alert_engine import refresh_farm_alerts, resolve_preferences, normalize_preferences

bp = Blueprint("alerts", __name__, url_prefix="/api/alerts")


@bp.get("/<farm_id>")
@jwt_required()
def list_alerts(farm_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    db = get_db()
    q = {"farm_id": farm["_id"]}
    if request.args.get("category"):
        q["category"] = request.args["category"]
    docs = list(db.alerts.find(q).sort("created_at", -1).limit(50))
    unread = db.alerts.count_documents({"farm_id": farm["_id"], "read": False})
    return jsonify({"alerts": serialize(docs), "unread": unread})


@bp.get("/<farm_id>/preferences")
@jwt_required()
def get_preferences(farm_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    return jsonify({"preferences": resolve_preferences(farm)})


@bp.put("/<farm_id>/preferences")
@jwt_required()
def update_preferences(farm_id):
    """Body: {enabled?, categories?{weather,soil,nutrient,irrigation}, thresholds?{...}}"""
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    body = request.get_json(silent=True) or {}
    prefs = normalize_preferences(body, farm.get("alert_preferences") or {})
    get_db().farms.update_one({"_id": farm["_id"]}, {"$set": {"alert_preferences": prefs}})
    return jsonify({"preferences": prefs})


@bp.post("/<farm_id>/refresh")
@jwt_required()
def refresh(farm_id):
    """Run the forecast check for this farm now instead of waiting for the worker."""
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    if farm.get("latitude") is None or farm.get("longitude") is None:
        return error("Set the farm location from the Soil profile page before refreshing weather alerts", 400)
    created = refresh_farm_alerts(get_db(), farm, force=True)
    return jsonify({"new_alerts": serialize(created), "count": len(created)})


@bp.post("/<farm_id>/read")
@jwt_required()
def mark_read(farm_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    get_db().alerts.update_many({"farm_id": farm["_id"], "read": False}, {"$set": {"read": True}})
    return jsonify({"ok": True})
