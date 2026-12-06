"""Farm activity management (feature 26): irrigation, fertilizer, pesticide, sowing, harvest records."""
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
from db import get_db
from utils import serialize, error, now, to_oid
from routes.common import farm_for_request

bp = Blueprint("activities", __name__, url_prefix="/api/activities")

ACTIVITY_TYPES = ("irrigation", "fertilizer", "pesticide", "sowing", "harvest", "other")


@bp.get("/<farm_id>")
@jwt_required()
def list_activities(farm_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    q = {"farm_id": farm["_id"]}
    if request.args.get("type") in ACTIVITY_TYPES:
        q["type"] = request.args["type"]
    limit = min(int(request.args.get("limit", 100)), 500)
    docs = list(get_db().activities.find(q).sort("date", -1).limit(limit))
    return jsonify({"activities": serialize(docs)})


@bp.post("/<farm_id>")
@jwt_required()
def add_activity(farm_id):
    """Record an activity: {type, date?, details{...}, cost?, notes?}"""
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    d = request.get_json(silent=True) or {}
    atype = (d.get("type") or "").lower()
    if atype not in ACTIVITY_TYPES:
        return error(f"type must be one of: {', '.join(ACTIVITY_TYPES)}")
    try:
        cost = round(float(d["cost"]), 2) if d.get("cost") not in (None, "") else None
    except (TypeError, ValueError):
        return error("cost must be a number")
    activity = {
        "farm_id": farm["_id"], "type": atype,
        "date": (d.get("date") or now().date().isoformat())[:10],
        "details": {k: str(v)[:200] for k, v in (d.get("details") or {}).items()},
        "cost": cost, "notes": (d.get("notes") or "")[:500], "created_at": now(),
    }
    activity["_id"] = get_db().activities.insert_one(activity).inserted_id
    return jsonify({"activity": serialize(activity)}), 201


@bp.delete("/<farm_id>/<activity_id>")
@jwt_required()
def delete_activity(farm_id, activity_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    res = get_db().activities.delete_one({"_id": to_oid(activity_id), "farm_id": farm["_id"]})
    if not res.deleted_count:
        return error("Activity not found", 404)
    return jsonify({"deleted": True})
