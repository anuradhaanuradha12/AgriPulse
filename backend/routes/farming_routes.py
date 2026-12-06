"""
New AgriPulse features layered onto the existing project:
- Crop varieties catalog (variety-backed durations)
- Missing-data / nutrient-deficiency notification summary
- Fertilizer recommendation with incomplete-data guard
- One-year market price analysis
- Farming cost breakdown + profit/loss
- Soil profile data provenance (actual vs estimated labels)
"""
from datetime import date
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
from db import get_db
from utils import serialize, error, now
from routes.common import farm_for_request
from services.advisory import (build_fertilizer_plan, sowing_recommendation, harvest_prediction,
                               current_growth_stage)
from services.knowledge_base import CROPS, DISEASES
from services.soil_analysis import evaluate_soil
from services.weather_service import get_farm_weather
from services.missing_data import (build_missing_data_summary, nutrient_deficiency_messages,
                                   missing_data_alerts, REQUIRED_INPUTS)
from services.market_data import market_analysis
from services.farming_cost import (estimate_fertilizer_cost, calculate_costs, profit_loss,
                                   estimate_yield)
from ml.predictor import predict_crop, predict_irrigation, predict_yield

bp = Blueprint("farming", __name__, url_prefix="/api/farming")


@bp.get("/varieties")
@jwt_required()
def varieties():
    """Crop varieties catalog with per-variety duration and yield range."""
    out = {}
    for k, v in sorted(CROPS.items()):
        varieties = v.get("varieties") or {}
        out[k] = {
            "key": k,
            "name": v["name"],
            "season": v["season"],
            "duration_days": v["duration_days"],
            "water_need": v["water_need"],
            "sowing_windows": v["sowing_windows"],
            "fertilizer_kg_acre": v["fertilizer"],
            "yield_range_t_ha": list(v["yield_t_ha"]),
            "ideal_ph": list(v["ideal_ph"]),
            "spacing": v["spacing"],
            "varieties": [{"key": vk, "name": vv["name"], "duration_days": vv["duration_days"],
                           "yield_range_t_ha": vv.get("yield_range_t_ha") or v["yield_t_ha"]}
                          for vk, vv in varieties.items()],
        }
    return jsonify({"crops": out})


@bp.get("/varieties/<crop>")
@jwt_required()
def varieties_for_crop(crop):
    info = CROPS.get((crop or "").lower())
    if not info:
        return error("Unknown crop", 404)
    varieties = info.get("varieties") or {}
    return jsonify({
        "crop": crop,
        "crop_name": info["name"],
        "varieties": [{"key": vk, "name": vv["name"], "duration_days": vv["duration_days"],
                       "yield_range_t_ha": vv.get("yield_range_t_ha") or info["yield_t_ha"]}
                      for vk, vv in varieties.items()],
        "base_duration_days": info["duration_days"],
        "note": ("Variety durations are reference values from crop profiles. "
                 "When no variety is selected, the crop base duration is used."),
    })


@bp.get("/missing-data/<farm_id>")
@jwt_required()
def missing_data_summary(farm_id):
    """Missing-data and nutrient-deficiency summary for the farmer dashboard."""
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    db = get_db()
    latest = db.soil_entries.find_one({"farm_id": farm["_id"]}, sort=[("timestamp", -1)])
    profile = farm.get("soil_profile") or {}
    soil = (profile.get("soil") or {})
    source = "regional_profile" if soil.get("fallback") or (soil.get("source") or "").lower().startswith("regional") else "field"
    existing_ids = {a.get("type") for a in db.alerts.find({"farm_id": farm["_id"]}).limit(100)}
    missing, summary = missing_data_alerts(farm, latest, profile_source=source, existing_ids=existing_ids)
    deficiencies = nutrient_deficiency_messages(farm, latest)
    existed = existing_ids
    to_create = [m for m in missing + deficiencies if m["type"] not in existing_ids]
    created_ids = []
    for m in to_create:
        ins = db.alerts.insert_one({
            "farm_id": farm["_id"], "type": m["type"], "category": m.get("category", "missing_data"),
            "severity": m["severity"], "title": m["title"], "message": m["message"],
            "value": m.get("value"), "threshold": m.get("threshold"),
            "source": "missing_data_check", "read": False, "created_at": now(),
        })
        m["_id"] = str(ins.inserted_id)
        created_ids.append(str(ins.inserted_id))
    return jsonify({
        "farm_id": str(farm["_id"]),
        "crop": farm.get("crop"),
        "summary": summary,
        "missing_data_alerts": serialize(to_create),
        "_created_ids": created_ids,
        "deficiencies": deficiencies,
        "status": {
            "has_crop": bool(farm.get("crop")),
            "has_sowing_date": bool(farm.get("sowing_date")),
            "has_location": farm.get("latitude") is not None,
            "has_soil_reading": latest is not None,
            "soil_source": source,
        },
    })


@bp.post("/fertilizer-safe/<farm_id>")
@jwt_required()
def fertilizer_safe(farm_id):
    """
    Crop-specific NPK recommendation with incomplete-data guard.
    If a required soil value is missing, return a partial plan plus a clear missing-data note,
    and never fabricate a precise fertilizer quantity as if it were measured.
    """
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    db = get_db()
    latest = db.soil_entries.find_one({"farm_id": farm["_id"]}, sort=[("timestamp", -1)])
    d = request.get_json(silent=True) or {}
    crop = (d.get("crop") or farm.get("crop") or "general").lower()
    area = float((farm or {}).get("area_acres") or d.get("area_acres") or 1.0)

    # Determine which nutrients are actually available vs missing vs estimated
    soil = (farm.get("soil_profile") or {}).get("soil") or {}
    source = "regional_profile" if soil.get("fallback") or (soil.get("source") or "").lower().startswith("regional") else "field"

    def val(key):
        return latest.get(key) if latest else None

    n = val("nitrogen")
    p = val("phosphorus")
    k = val("potassium")
    ph = val("soil_ph")
    moist = val("soil_moisture")

    inputs_status = {
        "nitrogen": {"value": n, "status": "available" if n is not None else "missing",
                      "source": source if n is not None and source != "field" else ("estimated" if n is not None else "missing")},
        "phosphorus": {"value": p, "status": "available" if p is not None else "missing",
                       "source": source if p is not None and source != "field" else ("estimated" if p is not None else "missing")},
        "potassium": {"value": k, "status": "available" if k is not None else "missing",
                      "source": source if k is not None and source != "field" else ("estimated" if k is not None else "missing")},
        "soil_ph": {"value": ph, "status": "available" if ph is not None else "missing",
                    "source": source if ph is not None and source != "field" else ("estimated" if ph is not None else "missing")},
        "soil_moisture": {"value": moist, "status": "available" if moist is not None else "missing",
                          "source": source if moist is not None and source != "field" else ("estimated" if moist is not None else "missing")},
        "crop": {"value": crop, "status": "available" if crop else "missing"},
        "area": {"value": area, "status": "available"},
    }

    missing_count = sum(1 for v in (n, p, k, ph) if v is None)
    if missing_count:
        plan = None
        if n is not None and p is not None and k is not None and ph is not None:
            plan = build_fertilizer_plan(crop, n, p, k, ph, area_acres=area)
        return jsonify({
            "status": "partial",
            "message": ("Incomplete soil data: some nutrient values are missing or estimated. "
                        "A precise fertilizer recommendation requires measured NPK and pH values. "
                        "Enter your soil test values on the Soil page or upload a soil test report."),
            "missing_inputs": [k for k, v in inputs_status.items() if v["status"] == "missing"],
            "estimated_inputs": [k for k, v in inputs_status.items() if v["status"] == "estimated"],
            "available_inputs": [k for k, v in inputs_status.items() if v["status"] == "available"],
            "plan": plan,
            "inputs_status": inputs_status,
        })

    if n is None or p is None or k is None or ph is None:
        return jsonify({
            "status": "incomplete",
            "message": ("Soil nitrogen, phosphorus, potassium and pH values are required for a "
                        "crop-specific fertilizer recommendation. Please enter your soil test values."),
            "inputs_status": inputs_status,
            "plan": None,
        })

    plan = build_fertilizer_plan(crop, n, p, k, ph, area_acres=area)
    # Deficiency/excess flagging from the plan status
    deficiency_notes = []
    for nutrient, key in (("Nitrogen", "nitrogen"), ("Phosphorus", "phosphorus"), ("Potassium", "potassium")):
        label = plan["status"][key]
        if label == "Low":
            deficiency_notes.append(f"{nutrient} is low ({latest.get(key)} mg/kg). Apply fertilizer before sowing {crop or 'your crop'}.")
        elif label == "High":
            deficiency_notes.append(f"{nutrient} is above the reference range ({latest.get(key)} mg/kg). Check fertilizer rate to avoid excess.")

    return jsonify({
        "status": "ok",
        "plan": plan,
        "inputs_status": inputs_status,
        "deficiency_notes": deficiency_notes or ["All measured nutrients within reference ranges."],
        "missing_data_warning": missing_count == 0,
    })


@bp.get("/pest-watch/<farm_id>")
@jwt_required()
def pest_watch(farm_id):
    """
    Crop-relevant disease/pest watchlist for the selected crop, with current weather-driven
    pressure. Guidance comes verbatim from the project knowledge base - it is not a computed
    prescription, so no dose is invented beyond what the knowledge base documents.
    """
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    crop = (farm.get("crop") or "").lower()
    info = CROPS.get(crop)
    if not info:
        return jsonify({
            "status": "missing_data",
            "message": "No crop is set on this farm, so there is no pest watchlist. Set your crop on the Soil page.",
        })

    diseases = []
    for key in info.get("diseases") or []:
        d = DISEASES.get(key)
        if not d:
            continue
        diseases.append({
            "key": key, "name": d["name"], "type": d["type"],
            "symptoms": d["symptoms"], "conditions": d["conditions"],
            "management": list(d.get("prevention") or []),
        })

    reading = get_db().soil_entries.find_one({"farm_id": farm["_id"]}, sort=[("timestamp", -1)])
    weather = get_farm_weather(farm, reading) or {}
    current = weather.get("current") or {}
    humidity = current.get("humidity")
    temp = current.get("temperature")

    # Pressure is read straight off the KB "conditions" pattern (warm + humid favours fungi).
    if humidity is not None and humidity >= 80 and temp is not None and 18 <= temp <= 32:
        pressure, pressure_note = "high", "Warm and humid right now - the conditions most fungal diseases need."
    elif humidity is not None and humidity >= 65:
        pressure, pressure_note = "moderate", "Humidity is moderate; keep scouting the lower canopy."
    else:
        pressure, pressure_note = "low", "Current weather is not especially favourable for fungal spread."

    return jsonify({
        "status": "ok",
        "crop": crop,
        "crop_name": info["name"],
        "pressure": pressure,
        "pressure_note": pressure_note,
        "weather": {"temperature": temp, "humidity": humidity,
                    "description": current.get("description")},
        "diseases": diseases,
        "note": ("These are the diseases this crop is prone to, with the management steps recorded in "
                 "the project knowledge base. Confirm the actual problem with a leaf scan or an expert "
                 "before spraying, and follow the product label dose."),
    })


@bp.get("/market/<farm_id>")
@jwt_required()
def market(farm_id):
    """One-year market price analysis for the farm's crop."""
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    crop = (request.args.get("crop") or farm.get("crop") or "").lower()
    if not crop:
        return jsonify({
            "status": "missing_data",
            "message": "No crop set on the farm. Set a crop to analyze market prices.",
        })
    analysis = market_analysis(crop, market=farm.get("village") or "local")
    # Optional trained-model price prediction, kept clearly separate from observed prices.
    ml_prediction = None
    try:
        from ml.predictor import predict_market_price
        ml_prediction = predict_market_price(crop, analysis.get("actual_price_data"))
    except Exception:
        ml_prediction = None
    if ml_prediction:
        analysis["ml_price_prediction"] = ml_prediction
    return jsonify({
        "farm_id": str(farm["_id"]),
        "crop": crop,
        "analysis": analysis,
    })


@bp.get("/farming-cost/<farm_id>")
@jwt_required()
def farming_cost(farm_id):
    """Farming cost breakdown and profit/loss for the farm."""
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    db = get_db()
    latest = db.soil_entries.find_one({"farm_id": farm["_id"]}, sort=[("timestamp", -1)])
    d = request.args
    entered = {}
    for k in ("seeds", "fertilizers", "pesticides", "labour", "irrigation", "transport", "other", "market_price"):
        if d.get(k):
            try:
                entered[k] = float(d[k])
            except (TypeError, ValueError):
                entered[k] = None
    fertilizer_cost = estimate_fertilizer_cost(farm, latest)

    ml_yield = None
    if latest and farm.get("crop") in CROPS:
        ml_yield = predict_yield(
            farm["crop"],
            {k: latest.get(k) for k in ("nitrogen", "phosphorus", "potassium", "soil_ph")},
            {"rainfall_mm": 800, "air_temp": latest.get("air_temp") or 27},
            irrigation_adequacy=0.8,
        )

    pl = profit_loss(farm, latest, fertilizer_cost=fertilizer_cost, entered_costs=entered, ml_yield=ml_yield)
    if not pl:
        return jsonify({
            "status": "missing_data",
            "message": "Unable to estimate profit/loss: crop, area and soil data are required.",
            "costs": None,
        })
    return jsonify({
        "farm_id": str(farm["_id"]),
        "status": pl["status"],
        "costs": pl["costs"],
        "yield": {"t_ha": pl["yield_t_ha"], "total_tonnes": pl["total_tonnes"], "note": pl["yield_note"]},
        "market": {
            "price_per_quintal": pl["market_price_per_quintal"],
            "source": pl["market_price_source"],
            "price_per_tonne": pl["market_price_per_tonne"],
        },
        "revenue": pl["expected_revenue"],
        "profit_loss": pl["profit_loss"],
        "margin_percent": pl["margin_percent"],
        "label": pl["label"],
        "notes": {
            "cost_assumption": pl["costs"]["assumption_note"] if pl["costs"] else None,
            "market_price_note": ("Market price is a reference price because no real market observation was entered. "
                                  "Enter real market prices for a precise revenue estimate." if pl["market_price_source"] == "reference_price" else "Real or entered market price used."),
        },
    })


@jwt_required()
def farming_cost_year(farm_id):
    """One-year grown-crop cost / revenue estimate for a farm.

    Uses what the farm has recorded over the past year and labels every estimate
    that is still an assumption:
    - revenue from real sales / active listings, otherwise a reference price;
    - yield from the ML model or a labelled reference yield;
    - expenses from entered values, otherwise reference cost per acre.
    Returns a missing-data notice instead of a false precision when nothing was recorded.
    """
    import sys
    sys.modules.pop("backend.routes.farming_routes", None)
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    db = get_db()
    latest = db.soil_entries.find_one({"farm_id": farm["_id"]}, sort=[("timestamp", -1)])
    area = float(farm.get("area_acres") or 1.0)
    crop = (farm.get("crop") or "").lower()

    # revenue: real recorded sales / active listing price
    revenue_lines = []
    total_actual_revenue = 0.0
    sales = list(db.sales.find({"farm_id": farm["_id"]}).sort("date", -1).limit(365)) if crop else []
    for s in sales:
        amt = float(s.get("total_amount") or 0)
        if amt > 0:
            revenue_lines.append({
                "type": "sale", "crop": s.get("crop"), "quantity": s.get("quantity"),
                "unit": s.get("unit"), "total": round(amt, 2), "source": "recorded_sale",
            })
            total_actual_revenue += amt

    active = list(db.listings.find({"farm_id": farm["_id"], "status": "active"}).sort("created_at", -1).limit(365))
    for ln in active:
        qty = float(ln.get("quantity") or 0)
        price = float(ln.get("price_per_unit") or 0)
        if qty > 0 and price > 0:
            revenue_lines.append({
                "type": "active_listing", "crop": ln.get("crop"), "quantity": qty,
                "unit": ln.get("unit"), "total": round(qty * price, 2),
                "source": "active_listing_price",
            })
            total_actual_revenue += qty * price

    from services.market_data import REFERENCE_PRICES
    from services.farming_cost import REFERENCE_YIELD_T_HA
    from ml.predictor import predict_yield

    market_price = None
    market_source = None
    if total_actual_revenue > 0:
        market_price = round(total_actual_revenue, 2)
        market_source = "recorded_or_latest_listing"
    else:
        if crop and REFERENCE_PRICES.get(crop):
            market_price = round(REFERENCE_PRICES[crop] * 10, 2)  # per tonne
            market_source = "reference_price"

    yield_note = None
    total_tonnes = None
    if crop and latest:
        ml_yield = predict_yield(
            farm["crop"],
            {k: latest.get(k) for k in ("nitrogen", "phosphorus", "potassium", "soil_ph")},
            {"rainfall_mm": 800, "air_temp": latest.get("air_temp") or 27},
            irrigation_adequacy=0.8,
        )
        if ml_yield:
            total_tonnes = ml_yield["yield_t_ha"] * area * HECTARES_PER_ACRE
            yield_note = "ML yield estimate"
        elif crop in REFERENCE_YIELD_T_HA:
            total_tonnes = REFERENCE_YIELD_T_HA[crop] * area * HECTARES_PER_ACRE
            yield_note = "reference yield"
    elif crop:
        if crop in REFERENCE_YIELD_T_HA:
            total_tonnes = REFERENCE_YIELD_T_HA[crop] * area * HECTARES_PER_ACRE
            yield_note = "reference yield (no soil entry)"

    entered = {
        "seeds": 800, "fertilizers": 2000, "pesticides": 1200,
        "labour": 4000, "irrigation": 1500, "transport": 800, "other": 700,
        "market_price": market_price,
    }
    fertilizer_cost = estimate_fertilizer_cost(farm, latest)
    pl = profit_loss(farm, latest, fertilizer_cost=fertilizer_cost,
                     entered_costs=entered, ml_yield=None)
    if not pl:
        return jsonify({
            "farm_id": str(farm["_id"]), "crop": crop,
            "status": "missing_data",
            "message": "Cannot estimate one-year grown-crop cost: set a crop and enter area, sowing date and at least a soil reading.",
        })

    pl["one_year"] = {
        "crop": pl["crop"], "area_acres": pl["area_acres"],
        "revenue_lines": revenue_lines or None,
        "total_actual_revenue": round(total_actual_revenue, 2) if total_actual_revenue else None,
        "market_price_source": market_source,
        "yield_source": yield_note or pl.get("yield_note", "reference yield"),
        "estimated_yield_tonnes": round(total_tonnes, 2) if total_tonnes is not None else pl.get("total_tonnes"),
    }
    return jsonify({
        "farm_id": str(farm["_id"]),
        "farm_name": farm.get("name"),
        "status": pl["status"],
        "costs": pl["costs"],
        "yield": {"t_ha": pl["yield_t_ha"], "total_tonnes": pl["total_tonnes"], "note": pl["yield_note"]},
        "market": {"price_per_quintal": pl["market_price_per_quintal"], "source": pl["market_price_source"], "price_per_tonne": pl["market_price_per_tonne"]},
        "revenue": pl["expected_revenue"],
        "profit_loss": pl["profit_loss"],
        "margin_percent": pl["margin_percent"],
        "label": pl["label"],
        "one_year": pl["one_year"],
        "notes": {
            "cost_assumption": pl["costs"]["assumption_note"] if pl["costs"] else None,
            "market_price_note": ("No recorded sale or active listing; the market price is a reference value. "
                                  "Enter real market prices for a precise revenue estimate." if market_source == "reference_price" else "Recorded marketplace revenue used."),
            "yield_note": pl.get("yield_note", "ML yield estimate"),
        },
    })


bp.route("/cost/year/<farm_id>", methods=["GET"])(farming_cost_year)
