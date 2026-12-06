"""Smart irrigation routes: ML prediction, scheduling, water logs and saving analysis."""
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
from db import get_db
from utils import serialize, error, now
from routes.common import farm_for_request
from ml.predictor import predict_irrigation
from services.advisory import (build_irrigation_schedule, estimate_water_requirement,
                               water_saving_analysis)
from services.irrigation_cost import estimate_irrigation_cost, DEFAULTS as COST_DEFAULTS

bp = Blueprint("irrigation", __name__, url_prefix="/api/irrigation")


def _features_from(d):
    farm = None
    if d.get("farm_id"):
        farm = farm_for_request(d["farm_id"])
        if not farm:
            return None, None, "Farm not found"
    feats = d.get("features")
    if not feats:
        if not farm:
            return None, None, "Provide farm_id or features"
        feats = get_db().soil_entries.find_one({"farm_id": farm["_id"]}, sort=[("timestamp", -1)])
        if not feats:
            return None, None, "No soil data yet for this farm - enter soil data first"
    return farm, feats, None


@bp.post("/predict")
@jwt_required()
def predict():
    """ML + rule irrigation prediction: is irrigation required now, and how much."""
    d = request.get_json(silent=True) or {}
    farm, feats, err = _features_from(d)
    if err:
        return error(err, 404 if "not found" in err else 400)
    soil = ((farm or {}).get("soil_profile") or {}).get("soil") or {}
    result = predict_irrigation(feats, crop=d.get("crop") or (farm or {}).get("crop"),
                                bulk_density=soil.get("bulk_density", 1.35),
                                rain_status=feats.get("rain_status", "clear"))
    if farm:
        get_db().recommendations.insert_one({"farm_id": farm["_id"], "type": "irrigation", "result": result,
                                             "created_at": now()})
    return jsonify(result)


@bp.post("/schedule")
@jwt_required()
def schedule():
    """Generate a season-long smart irrigation schedule (feature 10)."""
    d = request.get_json(silent=True) or {}
    farm = farm_for_request(d.get("farm_id")) if d.get("farm_id") else None
    if d.get("farm_id") and not farm:
        return error("Farm not found", 404)
    crop = (d.get("crop") or (farm or {}).get("crop") or "").lower()
    if not crop:
        return error("Provide crop (or set one on the farm)")
    soil_texture = (((farm or {}).get("soil_profile") or {}).get("soil") or {}).get("texture") \
        or (farm or {}).get("soil_type")
    plan = build_irrigation_schedule(
        crop, float((farm or {}).get("area_acres") or d.get("area_acres") or 1.0),
        soil_texture, method=d.get("method") or (farm or {}).get("irrigation_method") or "drip",
        season=d.get("season"), start_date=d.get("start_date"), duration_days=d.get("duration_days"))
    if not plan:
        return error("Unknown crop", 404)
    if farm:
        get_db().irrigation_plans.insert_one({"farm_id": farm["_id"], "plan": plan, "created_at": now()})
    return jsonify(plan)


@bp.post("/requirement")
@jwt_required()
def requirement():
    """Static seasonal water requirement estimate for a crop/area (feature 9)."""
    d = request.get_json(silent=True) or {}
    farm = farm_for_request(d.get("farm_id")) if d.get("farm_id") else None
    if d.get("farm_id") and not farm:
        return error("Farm not found", 404)
    crop = (d.get("crop") or (farm or {}).get("crop") or "").lower()
    result = estimate_water_requirement(crop, float((farm or {}).get("area_acres") or d.get("area_acres") or 1.0),
                                        method=d.get("method") or (farm or {}).get("irrigation_method") or "drip")
    if not result:
        return error("Unknown crop", 404)
    return jsonify(result)


@bp.post("/cost")
@jwt_required()
def cost_estimate():
    """Running-cost estimate for one irrigation session (NF-21).

    Body: {farm_id?, litres?, hours?, pump_hp?, energy_source?, tariff_per_kwh?,
           diesel_price_per_litre?, flow_lph?}
    """
    d = request.get_json(silent=True) or {}
    farm = farm_for_request(d.get("farm_id")) if d.get("farm_id") else None
    if d.get("farm_id") and not farm:
        return error("Farm not found", 404)

    litres = d.get("litres")
    if litres in (None, "") and farm:
        crop = (farm.get("crop") or "").lower()
        plan = estimate_water_requirement(crop, float(farm.get("area_acres") or 1.0),
                                          method=farm.get("irrigation_method") or "drip") or {}
        litres = plan.get("daily_average_litres")
    if litres in (None, ""):
        return error("Provide litres, or a farm with a crop so a daily volume can be estimated")

    result = estimate_irrigation_cost(
        litres=litres, hours=d.get("hours"), pump_hp=d.get("pump_hp"),
        energy_source=d.get("energy_source"), tariff_per_kwh=d.get("tariff_per_kwh"),
        diesel_price_per_litre=d.get("diesel_price_per_litre"), flow_lph=d.get("flow_lph"),
    )
    if result.get("error"):
        return error(result["error"])
    result["defaults"] = COST_DEFAULTS
    return jsonify(result)


# ------------------------------------------------------------- water usage logs
@bp.get("/water-logs/<farm_id>")
@jwt_required()
def list_logs(farm_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    limit = min(int(request.args.get("limit", 100)), 500)
    docs = list(get_db().water_logs.find({"farm_id": farm["_id"]}).sort("date", -1).limit(limit))
    return jsonify({"logs": serialize(docs)})


@bp.post("/water-logs/<farm_id>")
@jwt_required()
def add_log(farm_id):
    """Record water usage: {date, litres, hours?, source?, notes?}"""
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    d = request.get_json(silent=True) or {}
    try:
        litres = float(d.get("litres"))
        assert litres >= 0
    except (TypeError, ValueError, AssertionError):
        return error("litres (positive number) is required")
    log = {"farm_id": farm["_id"], "date": (d.get("date") or now().date().isoformat())[:10],
           "litres": round(litres, 1), "hours": d.get("hours"), "source": (d.get("source") or "pump")[:40],
           "notes": (d.get("notes") or "")[:300], "created_at": now()}
    log["_id"] = get_db().water_logs.insert_one(log).inserted_id
    return jsonify({"log": serialize(log)}), 201


@bp.delete("/water-logs/<farm_id>/<log_id>")
@jwt_required()
def delete_log(farm_id, log_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    from utils import to_oid
    res = get_db().water_logs.delete_one({"_id": to_oid(log_id), "farm_id": farm["_id"]})
    if not res.deleted_count:
        return error("Log not found", 404)
    return jsonify({"deleted": True})


@bp.get("/water-analysis/<farm_id>")
@jwt_required()
def water_analysis(farm_id):
    """Compare logged usage with the optimized estimate (feature 12)."""
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    crop = (farm.get("crop") or "").lower()
    logs = list(get_db().water_logs.find({"farm_id": farm["_id"]}).sort("date", 1).limit(365))
    est = estimate_water_requirement(crop, float(farm.get("area_acres") or 1.0),
                                     method=farm.get("irrigation_method") or "drip")
    est_litres = (est or {}).get("seasonal_requirement_litres")
    result = water_saving_analysis(serialize(logs), est_litres)
    result["crop"] = crop or None
    result["method"] = farm.get("irrigation_method")
    # monthly breakdown for the dashboard chart
    monthly = {}
    for l in serialize(logs):
        month = (l.get("date") or "")[:7]
        if month:
            monthly[month] = monthly.get(month, 0) + float(l.get("litres") or 0)
    result["monthly_litres"] = [{"month": m, "litres": round(v)} for m, v in sorted(monthly.items())]
    return jsonify(result)
