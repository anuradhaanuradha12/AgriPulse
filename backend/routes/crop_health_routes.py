"""Crop health routes: leaf image analysis (disease/pest), severity, prevention, health score."""
import os
import time
from flask import Blueprint, request, jsonify, current_app
from flask_jwt_extended import jwt_required
from db import get_db
from utils import as_utc, serialize, error, now
from routes.common import farm_for_request
from services import crop_health
from services.advisory import crop_health_score, current_growth_stage
from services.knowledge_base import DISEASES, PESTS

bp = Blueprint("crop_health", __name__, url_prefix="/api/crop-health")


@bp.post("/analyze")
@jwt_required()
def analyze():
    """Upload a leaf image: multipart field 'image'. Optional fields: crop, farm_id."""
    if "image" not in request.files:
        return error("Attach a leaf photo in the 'image' field")
    f = request.files["image"]
    data = f.read()
    if not data:
        return error("Uploaded file is empty")
    if len(data) > current_app.config.get("MAX_CONTENT_LENGTH", 8 * 1024 * 1024):
        return error("Image too large (max 8 MB)", 413)

    farm = None
    if request.form.get("farm_id"):
        farm = farm_for_request(request.form["farm_id"])
        if not farm:
            return error("Farm not found", 404)
    crop = (request.form.get("crop") or (farm or {}).get("crop") or "").lower() or None

    result = crop_health.analyze_leaf_image(data, crop=crop)
    if result.get("error"):
        return error(result["error"])

    # keep an audit copy of uploads (best-effort; never breaks the API)
    try:
        updir = current_app.config.get("UPLOAD_DIR")
        os.makedirs(updir, exist_ok=True)
        ext = (f.filename or "leaf.jpg").rsplit(".", 1)[-1][:5] or "jpg"
        with open(os.path.join(updir, f"leaf_{int(time.time())}_{os.getpid()}.{ext}"), "wb") as out:
            out.write(data)
    except Exception:
        pass

    db = get_db()
    doc = {"farm_id": farm["_id"] if farm else None, "crop": crop, "result": result, "created_at": now()}
    if farm:
        db.health_checks.insert_one(dict(doc))
    return jsonify(result)


@bp.get("/history/<farm_id>")
@jwt_required()
def history(farm_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    docs = list(get_db().health_checks.find({"farm_id": farm["_id"]}).sort("created_at", -1).limit(30))
    return jsonify({"checks": serialize(docs)})


@bp.get("/pests")
@jwt_required()
def pests():
    """Pest / symptom identification reference (feature 20)."""
    return jsonify({"pests": [{"key": k, **v} for k, v in sorted(PESTS.items())],
                    "diseases": [{"key": k, "name": v["name"], "pathogen": v["pathogen"],
                                  "type": v["type"], "symptoms": v["symptoms"],
                                  "conditions": v["conditions"]} for k, v in sorted(DISEASES.items())]})


@bp.get("/score/<farm_id>")
@jwt_required()
def score(farm_id):
    """Software crop health score from latest soil entry, alerts, disease pressure and stage."""
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    db = get_db()
    latest = db.soil_entries.find_one({"farm_id": farm["_id"]}, sort=[("timestamp", -1)])
    open_alerts = list(db.alerts.find({"farm_id": farm["_id"], "read": False}).sort("created_at", -1).limit(10))
    last_check = db.health_checks.find_one({"farm_id": farm["_id"], "result.category": {"$ne": "healthy"}},
                                           sort=[("created_at", -1)])
    disease_penalty = 0.0
    if last_check:
        confidence = (last_check.get("result") or {}).get("confidence") or 0
        sev = (last_check.get("result") or {}).get("severity")
        sev_mult = {"mild": 0.4, "moderate": 0.7, "severe": 1.0}.get(sev, 0.5)
        # decay: only consider checks from the last 14 days
        checked_at = as_utc(last_check.get("created_at"))
        age_days = (now() - checked_at).days if checked_at else 30
        disease_penalty = float(confidence) * sev_mult * max(0.0, 1.0 - age_days / 14.0)

    growth = current_growth_stage(farm.get("crop"), farm.get("sowing_date")) if farm.get("sowing_date") else None
    result = crop_health_score(serialize(latest) if latest else None, serialize(open_alerts),
                               disease_penalty=disease_penalty, growth=growth)
    return jsonify({
        "score": result,
        "based_on": {"has_soil_data": bool(latest), "open_alerts": len(open_alerts),
                     "disease_penalty": round(disease_penalty, 3), "growth": growth},
    })
