"""Harvest readiness checklist (PRD NF-13).

Combines the crop calendar, the live forecast, the latest soil reading and open farm tasks
into a short go/no-go list with a readiness score.
"""
from datetime import date, timedelta

from services.advisory import harvest_prediction, current_growth_stage

READY, ATTENTION, PENDING = "ready", "attention", "pending"
STATUS_WEIGHT = {READY: 1.0, ATTENTION: 0.5, PENDING: 0.0}


def _check(key, label, status, detail, action=None):
    return {"key": key, "label": label, "status": status, "detail": detail, "action": action}


def build_harvest_checklist(farm, weather=None, latest_reading=None, open_tasks=None,
                            recent_water_log=None, today=None):
    today = today or date.today()
    weather = weather or {}
    open_tasks = open_tasks or []
    checks = []

    crop = (farm.get("crop") or "").lower()
    sowing_date = farm.get("sowing_date")
    prediction = harvest_prediction(crop, sowing_date) if crop and sowing_date else None

    # 1. Crop calendar
    if prediction:
        checks.append(_check(
            "calendar", "Crop and sowing date recorded", READY,
            f"{crop.title()} sown {prediction['sowing_date']}, reference harvest {prediction['expected_harvest_date']}.",
        ))
    else:
        checks.append(_check(
            "calendar", "Crop and sowing date recorded", PENDING,
            "Set the crop and sowing date so the harvest window can be calculated.",
            action="Record sowing on the Growth page",
        ))

    # 2. Position in the harvest window
    if prediction:
        expected = date.fromisoformat(prediction["expected_harvest_date"])
        delta = (expected - today).days
        if -5 <= delta <= 15:
            status, detail = READY, f"Expected harvest is {abs(delta)} day(s) {'ago' if delta < 0 else 'away'} — inside the harvest window."
        elif delta > 15:
            status, detail = PENDING, f"{delta} days to the reference harvest date; plan labour closer to the date."
        else:
            status, detail = ATTENTION, f"Harvest window opened {abs(delta)} days ago — crop may be over-mature."
        checks.append(_check("window", "Inside the harvest window", status, detail))
    else:
        checks.append(_check("window", "Inside the harvest window", PENDING, "Needs a sowing date."))

    # 3. Growth stage
    growth = current_growth_stage(crop, sowing_date, today) if crop and sowing_date else None
    if growth:
        if growth["stage"] in ("maturity", "harvest"):
            checks.append(_check("stage", "Crop has reached maturity", READY,
                                 f"Stage is {growth['stage']} on day {growth['days_after_sowing']}."))
        else:
            checks.append(_check("stage", "Crop has reached maturity", ATTENTION,
                                 f"Stage is {growth['stage']}; next stage {growth.get('next_stage') or 'harvest'} "
                                 f"in {growth.get('next_stage_in_days')} days."))
    else:
        checks.append(_check("stage", "Crop has reached maturity", PENDING, "No growth data yet."))

    # 4. Dry weather window for harvesting and drying
    forecast = (weather.get("forecast") or [])[:3]
    if forecast:
        wet = [f for f in forecast if (f.get("rain_prob") or 0) >= 50]
        if wet:
            checks.append(_check("weather", "Dry weather window", ATTENTION,
                                 f"{wet[0].get('rain_prob')}% rain chance on {wet[0].get('day', 'an upcoming day')}; "
                                 "wet grain stores badly.", action="Harvest before the rain or arrange covered drying."))
        else:
            checks.append(_check("weather", "Dry weather window", READY,
                                 "No rain probability above 50% in the next three days."))
    else:
        checks.append(_check("weather", "Dry weather window", PENDING,
                             "Weather unavailable — refresh the forecast on the Weather page."))

    # 5. Soil moisture workability
    moisture = (latest_reading or {}).get("soil_moisture")
    if moisture is None:
        checks.append(_check("moisture", "Field trafficable (soil moisture)", PENDING,
                             "No recent soil reading; enter one to judge field conditions."))
    elif moisture >= 85:
        checks.append(_check("moisture", "Field trafficable (soil moisture)", ATTENTION,
                             f"Soil moisture is {moisture}% — machinery will compact wet soil.",
                             action="Wait 2-3 dry days before combining."))
    elif moisture <= 25:
        checks.append(_check("moisture", "Field trafficable (soil moisture)", READY,
                             f"Soil moisture is {moisture}% — dry enough for harvest traffic."))
    else:
        checks.append(_check("moisture", "Field trafficable (soil moisture)", READY,
                             f"Soil moisture is {moisture}% — within a workable range."))

    # 6. Irrigation stopped ahead of harvest
    if recent_water_log:
        checks.append(_check("irrigation", "Irrigation stopped before harvest", ATTENTION,
                             f"Water was logged on {recent_water_log.get('date')}. Stop irrigation 7-10 days "
                             "before harvest to firm the field.", action="Skip the next irrigation cycle."))
    else:
        checks.append(_check("irrigation", "Irrigation stopped before harvest", READY,
                             "No irrigation logged in the last week."))

    # 7. Harvest labour scheduled
    harvest_tasks = [t for t in open_tasks if (t.get("category") or "").lower() == "harvest"]
    if harvest_tasks:
        checks.append(_check("labour", "Harvest labour / machinery scheduled", READY,
                             f"{len(harvest_tasks)} open harvest task(s): "
                             + ", ".join((t.get("title") or "")[:40] for t in harvest_tasks[:3]) + "."))
    else:
        checks.append(_check("labour", "Harvest labour / machinery scheduled", PENDING,
                             "No harvest task is open on the work calendar.",
                             action="Add a harvest task with the crew and machinery details."))

    total = len(checks)
    score = round(sum(STATUS_WEIGHT[c["status"]] for c in checks) / total * 100)
    ready = sum(1 for c in checks if c["status"] == READY)
    if score >= 85:
        verdict = "Ready to harvest — clear the remaining items as they come up."
    elif score >= 55:
        verdict = "Nearly ready — the attention items should be resolved first."
    else:
        verdict = "Not ready yet — work through the pending items before booking labour."

    return {
        "crop": crop or None,
        "score": score,
        "ready_count": ready,
        "total": total,
        "verdict": verdict,
        "harvest": prediction,
        "growth_stage": (growth or {}).get("stage"),
        "checks": checks,
        "generated_at": today.isoformat(),
        "lookback_days": 7,
    }
