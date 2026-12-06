"""Legacy-compatible ML endpoints (the main ones live under /api/crops and /api/irrigation)."""
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
from db import get_db
from utils import error, now
from routes.common import farm_for_request
from ml.predictor import (predict_crop, predict_irrigation, model_metrics,
                          full_model_registry)

bp = Blueprint("ml", __name__, url_prefix="/api/ml")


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
            return None, None, "No soil data yet for this farm"
    return farm, feats, None


@bp.post("/crop-recommendation")
@jwt_required()
def crop_recommendation():
    d = request.get_json(silent=True) or {}
    farm, feats, err = _features_from(d)
    if err:
        return error(err, 404 if "not found" in err else 400)
    result = predict_crop(feats)
    if farm:
        get_db().recommendations.insert_one({"farm_id": farm["_id"], "type": "crop", "result": result,
                                             "created_at": now()})
    return jsonify(result)


@bp.post("/irrigation")
@jwt_required()
def irrigation():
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


@bp.get("/metrics")
@jwt_required()
def metrics():
    return jsonify(model_metrics())


@bp.get("/models")
@jwt_required()
def models():
    """AI Model Management: every trained model with its real metrics and data provenance."""
    return jsonify(full_model_registry())
