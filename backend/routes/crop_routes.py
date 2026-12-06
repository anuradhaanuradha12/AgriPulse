"""Crop intelligence routes: ML recommendations, suitability, fertilizer, sowing & harvest."""
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
from db import get_db
from utils import serialize, error, now
from routes.common import farm_for_request
from ml.predictor import predict_crop, model_metrics
from services.advisory import build_fertilizer_plan, sowing_recommendation, harvest_prediction
from services.knowledge_base import CROPS

bp = Blueprint("crops", __name__, url_prefix="/api/crops")


def _features_from(d):
    """Use explicit features if sent, otherwise the farm's latest soil entry."""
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


@bp.post("/recommend")
@jwt_required()
def recommend():
    """ML crop recommendation with top-5 alternatives and suitability values."""
    d = request.get_json(silent=True) or {}
    farm, feats, err = _features_from(d)
    if err:
        return error(err, 404 if "not found" in err else 400)
    result = predict_crop(feats)
    if farm:
        get_db().recommendations.insert_one({"farm_id": farm["_id"], "type": "crop", "result": result,
                                             "created_at": now()})
    return jsonify(result)


@bp.post("/suitability")
@jwt_required()
def suitability():
    """Analyze whether current soil conditions suit a specific crop (feature 7)."""
    d = request.get_json(silent=True) or {}
    farm, feats, err = _features_from(d)
    if err:
        return error(err, 404 if "not found" in err else 400)
    crop = (d.get("crop") or (farm or {}).get("crop") or "").lower()
    variety_key = (d.get("variety") or (farm or {}).get("variety") or "").lower()
    info = CROPS.get(crop)
    if not info:
        return error("Unknown crop. Choose from: " + ", ".join(sorted(CROPS)))
    varieties = info.get("varieties") or {}
    variety = varieties.get(variety_key) if variety_key else None
    prediction = predict_crop(feats)
    match = next((a for a in prediction["alternatives"] if a["crop"] == crop), None)
    ml_probability = match["probability"] if match else 0.0

    # Rule-based agronomic fit
    reasons, penalties = [], 0.0
    ph = feats.get("soil_ph")
    ideal = info["ideal_ph"]
    if ph is not None:
        if ph < ideal[0] - 0.7:
            reasons.append(f"Soil pH {ph} is well below the ideal {ideal[0]}-{ideal[1]} for {info['name']}")
            penalties += 0.15
        elif ph > ideal[1] + 0.7:
            reasons.append(f"Soil pH {ph} is well above the ideal {ideal[0]}-{ideal[1]} for {info['name']}")
            penalties += 0.15
    moist = feats.get("soil_moisture")
    target = info["target_moisture"]
    if moist is not None:
        if moist < target - 25:
            reasons.append(f"Soil moisture {moist}% is much drier than {info['name']} needs (~{target}%)")
            penalties += 0.1
        elif moist > target + 25:
            reasons.append(f"Soil moisture {moist}% is wetter than {info['name']} prefers (~{target}%)")
            penalties += 0.08
    for nutrient, threshold in (("nitrogen", 40), ("phosphorus", 28), ("potassium", 100)):
        val = feats.get(nutrient)
        if val is not None and val < threshold:
            reasons.append(f"{nutrient.capitalize()} is low ({val} mg/kg); apply fertilizer before sowing {info['name']}")
            penalties += 0.05

    rule_score = max(0.0, 1.0 - penalties)
    final_score = round((ml_probability * 0.6 + rule_score * 0.4) * 100, 1)
    verdict = ("Highly suitable" if final_score >= 75 else "Suitable with amendments" if final_score >= 55
               else "Marginal" if final_score >= 35 else "Not suitable under current conditions")
    duration_days = float(variety["duration_days"]) if variety else info["duration_days"]
    yield_range = variety.get("yield_range_t_ha") if variety else info["yield_t_ha"]
    result = {
        "crop": crop, "crop_name": info["name"],
        "variety": variety["name"] if variety else None,
        "variety_key": variety_key if variety_key else None,
        "varieties": [{"key": k, "name": v["name"], "duration_days": v["duration_days"],
                       "yield_range_t_ha": v.get("yield_range_t_ha") or info.get("yield_t_ha")}
                      for k, v in varieties.items()],
        "ml_probability": round(ml_probability, 4),
        "rule_score": round(rule_score, 3),
        "suitability_score": final_score, "verdict": verdict,
        "ideal_ph": list(ideal), "target_moisture": target,
        "season": info["season"], "duration_days": duration_days, "water_need": info["water_need"],
        "yield_range_t_ha": list(yield_range),
        "reasons": reasons or ["All measured parameters are within the ideal range for this crop."],
        "best_crop_for_conditions": prediction["recommended_crop"],
    }
    if farm:
        get_db().recommendations.insert_one({"farm_id": farm["_id"], "type": "suitability", "result": result,
                                             "created_at": now()})
    return jsonify(result)


@bp.post("/fertilizer")
@jwt_required()
def fertilizer():
    """Fertilizer recommendation + split application schedule from soil test."""
    d = request.get_json(silent=True) or {}
    farm, feats, err = _features_from(d)
    if err:
        return error(err, 404 if "not found" in err else 400)
    crop = (d.get("crop") or (farm or {}).get("crop") or "general").lower()
    area = float((farm or {}).get("area_acres") or d.get("area_acres") or 1.0)
    plan = build_fertilizer_plan(
        crop, float(feats.get("nitrogen", 50) or 50), float(feats.get("phosphorus", 30) or 30),
        float(feats.get("potassium", 110) or 110), float(feats.get("soil_ph", 6.5) or 6.5), area)
    if farm:
        get_db().recommendations.insert_one({"farm_id": farm["_id"], "type": "fertilizer", "result": plan,
                                             "created_at": now()})
    return jsonify(plan)


@bp.get("/catalog")
@jwt_required()
def catalog():
    """Crop catalog with windows, durations and fertilizer reference."""
    return jsonify({"crops": [
        {"key": k, "name": v["name"], "season": v["season"], "duration_days": v["duration_days"],
         "water_need": v["water_need"], "sowing_windows": v["sowing_windows"],
         "fertilizer_kg_acre": v["fertilizer"], "yield_range_t_ha": list(v["yield_t_ha"]),
         "ideal_ph": list(v["ideal_ph"]), "spacing": v["spacing"],
         "varieties": [{"key": vk, "name": vv["name"], "duration_days": vv["duration_days"],
                       "yield_range_t_ha": vv.get("yield_range_t_ha") or v.get("yield_t_ha")}
                      for vk, vv in (v.get("varieties") or {}).items()]}
        for k, v in sorted(CROPS.items())]})


@bp.get("/sowing/<crop>")
@jwt_required()
def sowing(crop):
    result = sowing_recommendation(crop)
    if not result:
        return error("Unknown crop", 404)
    return jsonify(result)


@bp.post("/harvest")
@jwt_required()
def harvest():
    """Expected harvesting period from crop + sowing date."""
    d = request.get_json(silent=True) or {}
    crop = (d.get("crop") or "").lower()
    sowing_date = d.get("sowing_date")
    if farm_id := d.get("farm_id"):
        farm = farm_for_request(farm_id)
        if not farm:
            return error("Farm not found", 404)
        crop = crop or (farm.get("crop") or "").lower()
        sowing_date = sowing_date or farm.get("sowing_date")
    variety_key = d.get("variety") or d.get("variety_key")
    result = harvest_prediction(crop, sowing_date, variety_key=variety_key)
    if not result:
        return error("Provide a known crop and sowing_date (YYYY-MM-DD)", 400)
    # Optional trained-model cross-check; the reference estimate stays the primary answer.
    try:
        from ml.predictor import predict_harvest_days
        model_view = predict_harvest_days(crop, variety_key=variety_key, sowing_date=sowing_date)
        if model_view:
            result["ml_estimate"] = model_view
    except Exception:
        pass
    return jsonify(result)
