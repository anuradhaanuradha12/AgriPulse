from datetime import date
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from db import get_db
from utils import serialize, error, to_oid, now
from routes.common import farm_for_request, is_admin

bp = Blueprint("farms", __name__, url_prefix="/api/farms")
EDITABLE = {"name": str, "crop": str, "irrigation_method": str, "village": str,
            "soil_type": str, "previous_crop": str, "area_acres": float}


def _parse_date(v):
    try:
        return date.fromisoformat(str(v)[:10])
    except (TypeError, ValueError):
        return None


@bp.get("")
@jwt_required()
def list_farms():
    db = get_db()
    query = {} if is_admin() else {"farmer_id": to_oid(get_jwt_identity())}
    farms = list(db.farms.find(query).sort("created_at", 1))
    if is_admin():
        users = {u["_id"]: u["name"] for u in db.users.find({}, {"name": 1})}
        for f in farms:
            f["farmer_name"] = users.get(f["farmer_id"], "?")
    return jsonify({"farms": serialize(farms)})


@bp.post("")
@jwt_required()
def create_farm():
    """Add a new farm/field for the signed-in farmer."""
    d = request.get_json(silent=True) or {}
    name = (d.get("name") or "").strip()
    if len(name) < 2:
        return error("Farm name must be at least 2 characters")
    farm = {
        "farmer_id": to_oid(get_jwt_identity()), "name": name,
        "village": (d.get("village") or "").strip(), "address": (d.get("village") or "").strip(),
        "crop": (d.get("crop") or "").strip().lower(), "previous_crop": (d.get("previous_crop") or "").strip().lower(),
        "soil_type": (d.get("soil_type") or "").strip(), "irrigation_method": d.get("irrigation_method") or "drip",
        "area_acres": float(d.get("area_acres") or 1.0), "latitude": None, "longitude": None,
        "soil_profile": None, "sowing_date": _parse_date(d.get("sowing_date").isoformat()) if _parse_date(d.get("sowing_date")) else None,
        "auto_irrigation": False, "created_at": now(),
    }
    db = get_db()
    farm["_id"] = db.farms.insert_one(farm).inserted_id
    return jsonify({"farm": serialize(farm)}), 201


@bp.get("/<farm_id>")
@jwt_required()
def get_farm(farm_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    return jsonify({"farm": serialize(farm)})


@bp.put("/<farm_id>")
@jwt_required()
def update_farm(farm_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    d = request.get_json(silent=True) or {}
    upd = {}
    for k, typ in EDITABLE.items():
        if k in d:
            try:
                upd[k] = typ(d[k]) if typ is not float else (float(d[k]) if d[k] not in (None, "") else None)
            except (TypeError, ValueError):
                return error(f"Invalid value for {k}")
    if "sowing_date" in d:
        parsed = _parse_date(d["sowing_date"])
        if d["sowing_date"] and not parsed:
            return error("Invalid sowing date")
        upd["sowing_date"] = parsed.isoformat() if parsed else None
    if upd:
        get_db().farms.update_one({"_id": farm["_id"]}, {"$set": upd})
    return get_farm(farm_id)


@bp.delete("/<farm_id>")
@jwt_required()
def delete_farm(farm_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    db = get_db()
    for coll in ("soil_entries", "alerts", "recommendations", "activities", "crop_events",
                 "crop_cycles", "water_logs", "irrigation_plans", "health_checks", "reports",
                 "plots", "tasks", "expenses", "inventory", "harvest_records", "sales"):
        db[coll].delete_many({"farm_id": farm["_id"]})
    db.farms.delete_one({"_id": farm["_id"]})
    return jsonify({"deleted": True})
