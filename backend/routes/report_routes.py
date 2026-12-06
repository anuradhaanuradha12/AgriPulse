"""Farm reports (PDF/JSON), personalized recommendations and recommendation history."""
import io
from datetime import datetime, timezone, timedelta
from flask import Blueprint, request, jsonify, Response
from flask_jwt_extended import jwt_required
from db import get_db
from utils import serialize, error, now
from routes.common import farm_for_request
from ml.predictor import predict_crop, predict_irrigation, predict_yield
from services.advisory import (crop_health_score, current_growth_stage, estimate_water_requirement,
                               water_saving_analysis)
from services.soil_analysis import evaluate_soil
from services.weather_service import get_farm_weather
from config import Config

bp = Blueprint("reports", __name__, url_prefix="/api/reports")


@bp.get("/history/<farm_id>")
@jwt_required()
def rec_history(farm_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    docs = list(get_db().recommendations.find({"farm_id": farm["_id"]}).sort("created_at", -1).limit(30))
    return jsonify({"recommendations": serialize(docs)})


@bp.get("/personal/<farm_id>")
@jwt_required()
def personal_recommendations(farm_id):
    """
    Personalized farm recommendations (feature 28): combine the farmer's crop, latest
    soil entry, growth stage, weather forecast, water logs and health score into a
    prioritized advice list.
    """
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    db = get_db()
    latest = db.soil_entries.find_one({"farm_id": farm["_id"]}, sort=[("timestamp", -1)])
    growth = current_growth_stage(farm.get("crop"), farm.get("sowing_date")) if farm.get("sowing_date") else None
    weather = get_farm_weather(farm, latest)
    recs = []

    moist = latest.get("soil_moisture") if latest else None
    irr = None
    if latest:
        ins = evaluate_soil(serialize(latest))
        crop = (farm.get("crop") or "your crop")
        for nutrient, label in (("nitrogen", "Nitrogen"), ("phosphorus", "Phosphorus"), ("potassium", "Potassium")):
            if ins.get(nutrient) == "Low":
                recs.append({"priority": "high", "icon": "🧪",
                             "title": f"{label} is low",
                             "message": f"{label} is below optimal. Open the Fertilizer page for a split-dose plan for {crop}."})
        if ins.get("ph_class") in ("Acidic", "Alkaline"):
            recs.append({"priority": "medium", "icon": "⚖️", "title": f"Soil is {ins['ph_class'].lower()}",
                         "message": "Apply lime (acidic) or gypsum + compost (alkaline) before the next season."})
        irr = predict_irrigation(latest, crop=farm.get("crop"),
                                 bulk_density=((farm.get("soil_profile") or {}).get("soil") or {}).get("bulk_density", 1.35),
                                 rain_status=latest.get("rain_status"))
        rain_soon = any(f.get("rain_prob", 0) >= 60 for f in weather.get("forecast", []))
        if irr["skipped_due_to_rain"] or rain_soon:
            recs.append({"priority": "info", "icon": "🌧️", "title": "Rain expected - irrigation can wait",
                         "message": "Rainfall is forecast in the next few days; postpone irrigation and spraying."})
        elif irr["needs_irrigation"]:
            recs.append({"priority": "high", "icon": "💧", "title": "Irrigation needed",
                         "message": f"Run irrigation for about {irr['irrigation_minutes']} minutes "
                                    f"(~{irr['water_volume_litres']} L) to reach {irr['target_moisture']}% moisture."})
        else:
            pass

    if not latest:
        recs.append({"priority": "high", "icon": "🧪",
                     "title": "Enter your first soil reading",
                     "message": "Add N, P, K, pH, soil moisture and weather on the Soil page to unlock AI advice."})

    if moist is not None:
        if moist >= Config.WEATHER_ALERT_THRESHOLDS["max_moisture"]:
            recs.append({"priority": "high", "icon": "💧", "title": "Soil moisture very high",
                          "message": f"Soil moisture is {moist}% - watch for waterlogging and postpone irrigation."})
        elif moist <= Config.WEATHER_ALERT_THRESHOLDS["min_moisture"]:
            recs.append({"priority": "high", "icon": "💧", "title": "Soil moisture very low",
                          "message": f"Soil moisture is {moist}% - well below target ({irr['target_moisture']}%). Irrigate soon."})
        elif moist <= 35:
            recs.append({"priority": "medium", "icon": "💧", "title": "Soil moisture low",
                          "message": f"Soil moisture is {moist}% - approaching the dry zone; schedule irrigation."})
        else:
            recs.append({"priority": "info", "icon": "💧", "title": "Soil moisture adequate",
                          "message": f"No irrigation needed now (target {irr['target_moisture']}%)."})
        if growth:
            recs.append({"priority": "info", "icon": "🌱", "title": f"Crop stage: {growth['stage']}",
                         "message": f"Day {growth['days_after_sowing']} of the season ({growth['progress_percent']}% complete). "
                                    f"Expected harvest {growth['expected_harvest_date']}."})
        if crop == "tomato" and (weather.get("current") or {}).get("humidity", 0) >= 80:
            recs.append({"priority": "medium", "icon": "🍄", "title": "Blight risk elevated",
                         "message": "Humidity is high. Scout for leaf spots and consider a preventive copper spray."})

    open_alerts = db.alerts.count_documents({"farm_id": farm["_id"], "read": False})
    if open_alerts:
        recs.insert(0, {"priority": "high", "icon": "🔔", "title": f"{open_alerts} unread alert(s)",
                        "message": "Check the Alerts page for nutrient and weather warnings."})

    order = {"high": 0, "medium": 1, "info": 2}
    recs.sort(key=lambda r: order.get(r["priority"], 3))
    return jsonify({"farm_id": str(farm["_id"]), "crop": farm.get("crop"), "recommendations": recs[:8]})


@bp.get("/farm/<farm_id>")
@jwt_required()
def farm_report(farm_id):
    """Full JSON farm report (feature 30) - everything in one payload."""
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    db = get_db()
    latest = db.soil_entries.find_one({"farm_id": farm["_id"]}, sort=[("timestamp", -1)])
    entries = list(db.soil_entries.find({"farm_id": farm["_id"]}).sort("timestamp", -1).limit(60))
    alerts = list(db.alerts.find({"farm_id": farm["_id"]}).sort("created_at", -1).limit(20))
    logs = list(db.water_logs.find({"farm_id": farm["_id"]}).sort("date", 1).limit(365))
    growth = current_growth_stage(farm.get("crop"), farm.get("sowing_date")) if farm.get("sowing_date") else None

    irr = predict_irrigation(latest, crop=farm.get("crop")) if latest else None
    crop_pred = predict_crop(latest) if latest else None
    yld = None
    if latest and farm.get("crop") in ("rice", "maize", "tomato", "cotton", "sugarcane", "ragi", "chickpea",
                                       "groundnut", "banana", "coffee", "mango", "pigeonpea"):
        yld = predict_yield(farm["crop"],
                            {k: latest.get(k) for k in ("nitrogen", "phosphorus", "potassium", "soil_ph")},
                            {"rainfall_mm": 800, "air_temp": latest.get("air_temp") or 27},
                            irrigation_adequacy=0.8)
    health = crop_health_score(serialize(latest) if latest else None,
                               serialize(list(db.alerts.find({"farm_id": farm["_id"], "read": False}).limit(10))),
                               growth=growth)

    est = estimate_water_requirement((farm.get("crop") or "").lower() or None,
                                     float(farm.get("area_acres") or 1.0),
                                     method=farm.get("irrigation_method") or "drip")
    water = water_saving_analysis(serialize(logs), (est or {}).get("seasonal_requirement_litres"))

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "farm": serialize(farm),
        "weather": get_farm_weather(farm, latest),
        "soil": {"latest": serialize(latest), "insights": evaluate_soil(serialize(latest)) if latest else None,
                 "entries_count": len(entries)},
        "growth": growth,
        "ml": {"crop": crop_pred, "irrigation": irr, "yield": yld},
        "health": health,
        "water": {"estimate": est, "usage": water},
        "alerts": serialize(alerts),
        "activities_count": db.activities.count_documents({"farm_id": farm["_id"]}),
        "summary": {
            "crop": farm.get("crop") or "not set",
            "stage": growth.get("stage") if growth else None,
            "health_score": (health or {}).get("score"),
            "irrigation_needed": irr.get("needs_irrigation") if irr else None,
            "yield_t_ha": (yld or {}).get("yield_t_ha"),
            "water_saving_percent": (water or {}).get("saving_percent"),
        },
    }
    db.reports.insert_one({"farm_id": farm["_id"], "summary": report["summary"], "created_at": now()})
    return jsonify(report)


@bp.get("/farm/<farm_id>/export.pdf")
@jwt_required()
def export_pdf(farm_id):
    """Downloadable AI-based farm report PDF (feature 30)."""
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    db = get_db()
    latest = db.soil_entries.find_one({"farm_id": farm["_id"]}, sort=[("timestamp", -1)])
    growth = current_growth_stage(farm.get("crop"), farm.get("sowing_date")) if farm.get("sowing_date") else None
    health = crop_health_score(serialize(latest) if latest else None,
                               serialize(list(db.alerts.find({"farm_id": farm["_id"], "read": False}).limit(10))),
                               growth=growth)
    irr = predict_irrigation(latest, crop=farm.get("crop")) if latest else None
    crop_pred = predict_crop(latest) if latest else None

    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    title = ParagraphStyle("t", parent=styles["Heading1"], fontSize=18, textColor=colors.HexColor("#1b4332"))
    sub = ParagraphStyle("s", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#555555"))
    h = ParagraphStyle("h", parent=styles["Heading2"], fontSize=12, textColor=colors.HexColor("#2d6a4f"))

    story = [
        Paragraph("KrushiIQ Nova - Farm Performance Report", title),
        Paragraph(f"Farm: {farm.get('name')} | Crop: {farm.get('crop') or 'not set'} | "
                  f"Area: {farm.get('area_acres')} acres | Generated {datetime.now().strftime('%Y-%m-%d %H:%M')}", sub),
        Spacer(1, 10),
    ]
    if growth:
        story += [Paragraph("Crop growth", h),
                  Paragraph(f"Stage: {growth['stage']} (day {growth['days_after_sowing']}, "
                            f"{growth['progress_percent']}% of season). Expected harvest "
                            f"{growth['expected_harvest_date']}.", styles["Normal"]), Spacer(1, 8)]
    if latest:
        moist = latest.get('soil_moisture')
        moist_status = (moist is not None and (moist < 30 and "Dry" or moist < 75 and "Adequate" or moist < 90 and "Moist" or "Waterlogged")) or "-"
        rows = [["Parameter", "Value"],
                ["Soil moisture", f"{moist} %"],
                ["Moisture status", moist_status],
                ["Soil pH", f"{latest.get('soil_ph')}"],
                ["Nitrogen (N)", f"{latest.get('nitrogen')} mg/kg"],
                ["Phosphorus (P)", f"{latest.get('phosphorus')} mg/kg"],
                ["Potassium (K)", f"{latest.get('potassium')} mg/kg"],
                ["Air temp / humidity", f"{latest.get('air_temp')} °C / {latest.get('air_humidity')} %"]]
        t = Table(rows, colWidths=[180, 200])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2d6a4f")),
                               ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                               ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#dee2e6")),
                               ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f6f8f6")])]))
        story += [Paragraph("Latest soil entry", h), t, Spacer(1, 8)]
    if crop_pred:
        alts = ", ".join(f"{a['crop']} ({round(a['probability']*100)}%)" for a in crop_pred["alternatives"][:3])
        story += [Paragraph("ML crop suitability", h),
                  Paragraph(f"Recommended: {crop_pred['recommended_crop']} "
                            f"({round(crop_pred['confidence']*100)}% confidence). Top matches: {alts}.", styles["Normal"]),
                  Spacer(1, 8)]
    if latest and irr:
        story += [Paragraph("Irrigation", h),
                  Paragraph(("Irrigation needed: about {} minutes (~{} L) to reach {}% moisture (current reading {}%)."
                             if irr["needs_irrigation"] else
                             "No irrigation needed now (target moisture {}%, current reading {}%).")
                            .format(irr["irrigation_minutes"], irr["water_volume_litres"], irr["target_moisture"],
                                    latest.get('soil_moisture') if latest.get('soil_moisture') is not None else "-"),
                            styles["Normal"]), Spacer(1, 8)]
    if health:
        story += [Paragraph("Crop health score", h),
                  Paragraph(f"{health['score']}/100 - {health['label']}. Factors: "
                            + "; ".join(health["factors"]), styles["Normal"]), Spacer(1, 8)]
    alerts = list(db.alerts.find({"farm_id": farm["_id"]}).sort("created_at", -1).limit(8))
    if alerts:
        story += [Paragraph("Recent alerts", h)]
        for a in alerts:
            story.append(Paragraph(f"- [{a.get('severity','').upper()}] {a.get('title')}: {a.get('message')}",
                                   styles["Normal"]))
    story += [Spacer(1, 12),
              Paragraph("Generated by KrushiIQ Nova - AI-powered farm decision support.", sub)]
    doc.build(story)
    buf.seek(0)
    return Response(buf.getvalue(), mimetype="application/pdf",
                    headers={"Content-Disposition": f"attachment; filename=krushiiq_farm_report_{farm_id}.pdf"})
