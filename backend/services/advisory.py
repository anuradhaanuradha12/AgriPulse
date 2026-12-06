"""
Advisory services for the software edition: fertilizer, irrigation scheduling,
water analysis, sowing/harvest windows, growth tracking and crop health scoring.
"""
from datetime import date, timedelta
from services.knowledge_base import CROPS, crop_info



def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


# ------------------------------------------------------------------ fertilizer
def build_fertilizer_plan(crop, n, p, k, ph, area_acres=1.0):
    """Rule-based fertilizer recommendation (urea/DAP/MOP) from soil test values."""
    info = crop_info(crop)
    crop_key = (crop or "general").lower()
    demand = {
        "rice": {"n": 45, "p": 22, "k": 20}, "maize": {"n": 50, "p": 25, "k": 18},
        "ragi": {"n": 28, "p": 16, "k": 15}, "sugarcane": {"n": 95, "p": 35, "k": 65},
        "cotton": {"n": 45, "p": 20, "k": 20}, "tomato": {"n": 48, "p": 32, "k": 42},
        "banana": {"n": 80, "p": 25, "k": 90}, "groundnut": {"n": 15, "p": 28, "k": 20},
        "chickpea": {"n": 12, "p": 25, "k": 15}, "pigeonpea": {"n": 12, "p": 25, "k": 15},
        "coffee": {"n": 40, "p": 25, "k": 35}, "mango": {"n": 30, "p": 15, "k": 30},
    }.get(crop_key, {"n": 40, "p": 20, "k": 25})

    n_factor = 1.3 if n < 40 else (1.0 if n < 70 else 0.7)
    p_factor = 1.35 if p < 28 else (1.0 if p < 50 else 0.65)
    k_factor = 1.3 if k < 100 else (1.0 if k < 160 else 0.7)

    net_n, net_p, net_k = demand["n"] * n_factor, demand["p"] * p_factor, demand["k"] * k_factor

    dap_kg_acre = round(net_p / 0.46, 1)          # DAP: 46% P2O5, 18% N
    urea_kg_acre = round(max(0.0, net_n - dap_kg_acre * 0.18) / 0.46, 1)
    mop_kg_acre = round(net_k / 0.60, 1)          # MOP: 60% K2O

    total = {"urea_kg": round(urea_kg_acre * area_acres, 1), "dap_kg": round(dap_kg_acre * area_acres, 1),
             "mop_kg": round(mop_kg_acre * area_acres, 1), "fym_tonnes": round(2.5 * area_acres, 1)}

    splits = [
        {"stage": "Basal application (at sowing / transplanting)", "timing": "Day 0",
         "dap_kg": total["dap_kg"], "urea_kg": round(total["urea_kg"] * 0.33, 1),
         "mop_kg": round(total["mop_kg"] * 0.5, 1),
         "instructions": "Incorporate with soil before sowing along with well-decomposed manure."},
        {"stage": "First top dressing (vegetative / tillering stage)", "timing": "25-35 days after sowing",
         "dap_kg": 0, "urea_kg": round(total["urea_kg"] * 0.34, 1), "mop_kg": 0,
         "instructions": "Broadcast urea in moist soil followed by light irrigation."},
        {"stage": "Second top dressing (flowering / panicle stage)", "timing": "50-60 days after sowing",
         "dap_kg": 0, "urea_kg": round(total["urea_kg"] * 0.33, 1),
         "mop_kg": round(total["mop_kg"] * 0.5, 1),
         "instructions": "Apply before boot-leaf / flowering to support grain fill and fruit set."},
    ]

    soil_amendment = None
    if ph < 5.5:
        soil_amendment = (f"Acidic soil (pH {ph}): apply {int(250 * area_acres)} kg agricultural lime "
                          f"(CaCO3) 2-3 weeks before sowing.")
    elif ph > 8.0:
        soil_amendment = (f"Alkaline soil (pH {ph}): apply {int(200 * area_acres)} kg agricultural gypsum "
                          f"(CaSO4) and organic green manure.")

    return {"crop": crop_key, "area_acres": area_acres, "status": {
        "nitrogen": "Low" if n < 40 else ("Optimal" if n <= 70 else "High"),
        "phosphorus": "Low" if p < 28 else ("Optimal" if p <= 50 else "High"),
        "potassium": "Low" if k < 100 else ("Optimal" if k <= 160 else "High")},
        "per_acre_kg": {"urea": urea_kg_acre, "dap": dap_kg_acre, "mop": mop_kg_acre},
        "total_farm_requirements": total, "split_schedule": splits,
        "soil_amendment": soil_amendment,
        "package_reference": info["fertilizer"] if info else None}


# ------------------------------------------------------------- irrigation plan
def build_irrigation_schedule(crop, area_acres, soil_texture, method="drip",
                              season=None, start_date=None, duration_days=None):
    """Generate a season-long irrigation schedule table for a crop."""
    info = crop_info(crop)
    if not info:
        return None
    crop_key = (crop or "").lower()
    target = info["target_moisture"]
    start = start_date or date.today().isoformat()
    total_days = duration_days or info["duration_days"]

    method_factor = {"drip": 1.0, "sprinkler": 1.25, "flood": 2.2, "rainfed": 0.0}.get(method, 1.0)
    texture_factor = {"sand": 0.75, "loamy sand": 0.8, "sandy loam": 0.9, "loam": 1.0,
                      "silt loam": 1.05, "clay loam": 1.1, "clay": 1.15}.get((soil_texture or "").lower(), 1.0)

    # Peak-season daily water need (mm/day) from crop water need class
    need = info["water_need"].lower()
    daily_mm = 6.0 if "very high" in need else 5.0 if "high" in need else 3.5 if "medium-high" in need \
        else 3.0 if "medium" in need else 2.0

    per_session_litres = daily_mm * method_factor * texture_factor * 4047 * area_acres / 100.0  # 1 mm over 1 acre = 4047 L
    interval_days = 2 if daily_mm >= 5 else (3 if daily_mm >= 3 else 5)
    if (soil_texture or "").lower() in ("sand", "loamy sand"):
        interval_days = max(1, interval_days - 1)

    sessions = []
    d0 = date.fromisoformat(start)
    stage_bounds = [(s, d) for s, d in info["stages"]]
    n_sessions = total_days // interval_days
    for i in range(n_sessions):
        day = d0 + timedelta(days=i * interval_days)
        elapsed = (day - d0).days
        stage = stage_bounds[0][0]
        for s, dd in stage_bounds:
            if elapsed >= dd:
                stage = s
        # flowering / grain-fill stages need more water
        peak = any(w in stage.lower() for w in ("flower", "silking", "boll", "panicle", "grain", "bunch", "fruit"))
        litres = per_session_litres * (1.25 if peak else 1.0)
        sessions.append({"date": day.isoformat(), "days_after_sowing": elapsed, "stage": stage,
                         "recommended_litres": round(litres), "duration_minutes": round(litres / 40.0),
                         "preferred_time": "Early morning (5-8 AM)" if not peak else "Early morning + evening split"})
    return {"crop": crop_key, "method": method, "soil_texture": soil_texture,
            "area_acres": area_acres, "daily_water_need_mm": round(daily_mm * method_factor * texture_factor, 1),
            "interval_days": interval_days, "season": season or info["season"],
            "start_date": start, "total_days": total_days, "target_moisture": target,
            "sessions": sessions}


def estimate_water_requirement(crop, area_acres, method="drip", soil_texture=None, days=None):
    """Static estimate: total water requirement for the crop season."""
    info = crop_info(crop)
    if not info:
        return None
    need = info["water_need"].lower()
    seasonal_mm = 1500 if "very high" in need else 1200 if "high" in need else 800 if "medium-high" in need \
        else 600 if "medium" in need else 400
    method_factor = {"drip": 0.85, "sprinkler": 1.0, "flood": 1.8, "rainfed": 0.3}.get(method, 1.0)
    mm = seasonal_mm * method_factor
    litres = mm * 4047 * (area_acres or 1.0) / 100.0
    return {"crop": (crop or "").lower(), "area_acres": area_acres, "method": method,
            "seasonal_requirement_mm": round(mm), "seasonal_requirement_litres": round(litres),
            "daily_average_litres": round(litres / (days or info["duration_days"])),
            "reference": info["water_need"]}


# ------------------------------------------------------------ water analytics
def water_saving_analysis(logs, estimate_litres):
    """Compare logged usage against the optimized seasonal estimate."""
    if not logs:
        return {"total_used_litres": 0, "optimized_estimate_litres": estimate_litres,
                "saving_litres": None, "saving_percent": None, "sessions": 0}
    total_used = sum(float(l.get("litres") or 0) for l in logs)
    est = float(estimate_litres or 0)
    if est <= 0:
        return {"total_used_litres": round(total_used), "optimized_estimate_litres": None,
                "saving_litres": None, "saving_percent": None, "sessions": len(logs)}
    saving = est - total_used
    return {"total_used_litres": round(total_used), "optimized_estimate_litres": round(est),
            "saving_litres": round(saving), "sessions": len(logs),
            "saving_percent": round(saving / est * 100, 1) if est else None,
            "verdict": ("You used more water than the optimized plan - review leakages and irrigation method."
                        if saving < 0 else
                        "Good: your usage is within the optimized estimate." if saving >= 0 else None)}


# ------------------------------------------------------- sowing & harvest info
def sowing_recommendation(crop, month=None):
    info = crop_info(crop)
    if not info:
        return None
    windows = info["sowing_windows"]
    varieties = info.get("varieties") or {}
    return {"crop": (crop or "").lower(), "season": info["season"],
            "sowing_windows": windows, "duration_days": info["duration_days"],
            "harvest": info["harvest"],
            "spacing": info["spacing"], "ideal_ph": list(info["ideal_ph"]),
            "varieties": [{"key": k, "name": v["name"], "duration_days": v["duration_days"],
                           "yield_range_t_ha": v.get("yield_range_t_ha") or info.get("yield_t_ha")}
                          for k, v in varieties.items()],
            "note": "Choose the window matching your monsoon and irrigation availability."}


def harvest_prediction(crop, sowing_date, variety_key=None):
    info = crop_info(crop)
    if not info:
        return None
    try:
        d0 = date.fromisoformat(str(sowing_date)[:10])
    except (TypeError, ValueError):
        return None
    varieties = info.get("varieties") or {}
    variety = varieties.get((variety_key or "").lower()) if variety_key else None
    if variety:
        dur = variety["duration_days"]
        ref = f"Variety {variety['name']} (reference duration {dur} days)"
    else:
        dur = info["duration_days"]
        ref = info["harvest"]
    return {"crop": (crop or "").lower(),
            "variety": variety["name"] if variety else None,
            "variety_key": variety_key,
            "estimate_source": "variety_reference" if variety else "crop_reference",
            "sowing_date": d0.isoformat(),
            "expected_harvest_date": (d0 + timedelta(days=dur)).isoformat(),
            "window": f"{(d0 + timedelta(days=dur - 10)).isoformat()} to {(d0 + timedelta(days=dur + 15)).isoformat()}",
            "duration_days": dur, "reference": ref,
            "yield_range_t_ha": variety.get("yield_range_t_ha") if variety else info.get("yield_t_ha"),
            }


# ------------------------------------------------------------ growth tracking
GROWTH_STAGE_LABELS = {
    "sowing": "Sowing / planting", "germination": "Germination", "vegetative": "Vegetative growth",
    "tillering": "Tillering", "flowering": "Flowering", "fruiting": "Fruiting / grain filling",
    "maturity": "Maturity", "harvest": "Harvest",
}


def current_growth_stage(crop, sowing_date, today=None):
    """Map days-after-sowing to the crop's agronomic stage table."""
    info = crop_info(crop)
    if not info:
        return None
    try:
        d0 = date.fromisoformat(str(sowing_date)[:10])
    except (TypeError, ValueError):
        return None
    today = today or date.today()
    elapsed = (today - d0).days
    stage, stage_day = info["stages"][0]
    for s, dd in info["stages"]:
        if elapsed >= dd:
            stage, stage_day = s, dd
    nxt = next(((s, dd) for s, dd in info["stages"] if dd > elapsed), None)
    progress = _clamp(elapsed / max(1, info["duration_days"]), 0, 1)
    return {"sowing_date": d0.isoformat(), "days_after_sowing": elapsed,
            "stage": stage, "stage_from_day": stage_day,
            "next_stage": nxt[0] if nxt else None, "next_stage_in_days": (nxt[1] - elapsed) if nxt else 0,
            "progress_percent": round(progress * 100, 1),
            "expected_harvest_date": (d0 + timedelta(days=info["duration_days"])).isoformat()}


# ----------------------------------------------------------- crop health score
def crop_health_score(latest_soil, alerts_open, disease_penalty=0.0, growth=None):
    """
    Software-based 0-100 crop health score combining soil nutrition, moisture,
    pH fit, disease pressure and active alerts.
    """
    if not latest_soil:
        return None
    score = 100.0

    n, p, k = latest_soil.get("nitrogen"), latest_soil.get("phosphorus"), latest_soil.get("potassium")
    if n is not None:
        score -= 18 if n < 40 else (0 if n <= 120 else 5)
    if p is not None:
        score -= 12 if p < 28 else (0 if p <= 90 else 4)
    if k is not None:
        score -= 12 if k < 100 else (0 if k <= 200 else 4)

    ph = latest_soil.get("soil_ph")
    if ph is not None:
        score -= 10 if ph < 5.5 else (10 if ph > 8.0 else 0)

    moist = latest_soil.get("soil_moisture")
    if moist is not None:
        if moist < 25:
            score -= 15
        elif moist < 35:
            score -= 7
        elif moist > 90:
            score -= 10
        elif moist > 80:
            score -= 4

    for a in alerts_open or []:
        score -= {"high": 8, "medium": 4, "low": 1}.get((a.get("severity") or "low").lower(), 2)

    score -= min(35.0, float(disease_penalty or 0) * 35.0)   # disease confidence 0..1

    if growth and growth.get("progress_percent") is not None:
        # crops entering reproductive stages are more sensitive to stress
        if growth["progress_percent"] > 60 and score < 80:
            score -= 3

    score = _clamp(score, 0, 100)
    label = "Excellent" if score >= 85 else "Good" if score >= 70 else "Fair" if score >= 55 else \
        "Poor" if score >= 35 else "Critical"
    factors = []
    if n is not None and n < 40:
        factors.append("Nitrogen deficient")
    if p is not None and p < 28:
        factors.append("Phosphorus deficient")
    if k is not None and k < 100:
        factors.append("Potassium deficient")
    if ph is not None and (ph < 5.5 or ph > 8.0):
        factors.append(f"Soil pH out of range ({ph})")
    if moist is not None and moist < 35:
        factors.append(f"Soil moisture low ({moist}%)")
    if disease_penalty and disease_penalty > 0.3:
        factors.append("Disease pressure detected")
    if alerts_open:
        factors.append(f"{len(alerts_open)} active alert(s)")
    return {"score": round(score), "label": label, "factors": factors or ["All measured parameters within healthy ranges"]}
