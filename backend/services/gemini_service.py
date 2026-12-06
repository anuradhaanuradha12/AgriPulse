"""
Generative AI Agronomist using Google Gemini via the v1beta REST API.
If no GEMINI_API_KEY is configured, a rule-based offline agronomist is used so the
feature still works during demos.
"""
import requests
from config import Config

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

SUPPORTED_LANGUAGES = {
    "en": "English", "kn": "Kannada", "te": "Telugu", "hi": "Hindi", "mr": "Marathi",
    "ta": "Tamil", "pa": "Punjabi", "es": "Spanish",
}


def language_name(code_or_name):
    if not code_or_name:
        return "English"
    v = str(code_or_name).strip()
    if v.lower() in SUPPORTED_LANGUAGES:
        return SUPPORTED_LANGUAGES[v.lower()]
    for name in SUPPORTED_LANGUAGES.values():
        if name.lower() == v.lower():
            return name
    return "English"


def build_prompt(context, question, language, mode="report"):
    farm = context.get("farm", {})
    soil = context.get("soil") or {}
    reading = context.get("latest_reading") or {}
    crop_pred = context.get("crop_prediction") or {}
    irr = context.get("irrigation") or {}
    health = context.get("health") or {}
    growth = context.get("growth") or {}
    yld = context.get("yield") or {}
    weather = context.get("weather") or {}

    lines = [
        "You are KrushiIQ Nova, an expert agronomist advising a small cooperative farmer in plain, practical language.",
        "Use metric units. Be specific (quantities, timing, product types) and avoid unnecessary jargon.",
        "",
        "## Farm context",
        f"- Location: {farm.get('address') or 'unknown'}",
        f"- Target / current crop: {context.get('crop') or farm.get('crop') or 'not specified'}",
        f"- Irrigation method: {context.get('irrigation_method') or farm.get('irrigation_method') or 'not specified'}",
        f"- Area: {farm.get('area_acres') or '?'} acres",
        f"- Observed symptoms: {context.get('symptoms') or 'none reported'}",
    ]
    if growth:
        lines.append(f"- Crop stage: {growth.get('stage')} (day {growth.get('days_after_sowing')} after sowing, "
                     f"{growth.get('progress_percent')}% of season complete)")
    if soil:
        lines += [
            "## Soil profile (ISRIC SoilGrids, 0-5 cm)",
            f"- Texture: {soil.get('texture')} (clay {soil.get('clay')}%, sand {soil.get('sand')}%, silt {soil.get('silt')}%)",
            f"- pH: {soil.get('ph')}, organic carbon: {soil.get('organic_carbon')} g/kg, "
            f"bulk density: {soil.get('bulk_density')} g/cm3, total nitrogen: {soil.get('nitrogen')} g/kg",
        ]
    if reading:
        lines += [
            "## Latest soil entry (farmer-reported)",
            f"- Soil moisture {reading.get('soil_moisture')}%, soil temp {reading.get('soil_temp')} C, soil pH {reading.get('soil_ph')}",
            f"- N {reading.get('nitrogen')} / P {reading.get('phosphorus')} / K {reading.get('potassium')} mg/kg",
            f"- Air {reading.get('air_temp')} C, humidity {reading.get('air_humidity')}%, rain: {reading.get('rain_status')}",
        ]
    if weather.get("current"):
        c = weather["current"]
        lines.append(f"- Weather now: {c.get('description')}, {c.get('temperature')} C, humidity {c.get('humidity')}%")
    if crop_pred:
        lines.append(f"- ML crop suitability model suggests: {crop_pred.get('recommended_crop')} "
                     f"(confidence {round(100 * crop_pred.get('confidence', 0))}%)")
    if irr:
        lines.append(f"- ML irrigation model: {irr.get('irrigation_minutes')} minutes needed to reach "
                     f"{irr.get('target_moisture')}% moisture")
    if yld:
        lines.append(f"- ML yield estimate: {yld.get('yield_t_ha')} t/ha")
    if health:
        lines.append(f"- Crop health score: {health.get('score')}/100 ({health.get('label')}); factors: "
                     + "; ".join(health.get("factors", [])[:4]))

    lines.append("")
    if mode == "chat" and question:
        lines += ["## Farmer's question", question, "",
                  "Answer the question directly in 4-8 short sentences using the context above."]
    else:
        lines += [
            "## Task",
            "Write a concise agronomy report with these sections:",
            "1. Soil health summary",
            "2. Crop suitability (is the target crop a good fit? name 2 alternatives)",
            "3. Fertilizer schedule (basal + top dressing, with kg/acre)",
            "4. Irrigation advice (mention rain if forecast)",
            "5. Growth stage guidance and expected harvest timing",
            "6. Yield expectation and how to improve it",
            "7. Diagnosis of the reported symptoms and remedies (if any)",
        ]
        if question:
            lines += ["", f"Also answer this farmer question: {question}"]
    if language != "English":
        lines += ["", f"IMPORTANT: You MUST write your entire response in {language} using its native script."]
    return "\n".join(lines)


def call_gemini(prompt):
    url = GEMINI_URL.format(model=Config.GEMINI_MODEL)
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.5, "maxOutputTokens": 2048}}
    r = requests.post(url, params={"key": Config.GEMINI_API_KEY}, json=body, timeout=60)
    if r.status_code != 200:
        raise RuntimeError(f"Gemini API error {r.status_code}: {r.text[:300]}")
    data = r.json()
    candidates = data.get("candidates") or []
    if not candidates:
        raise RuntimeError(f"Gemini returned no candidates: {data.get('promptFeedback')}")
    parts = candidates[0].get("content", {}).get("parts", [])
    text = "".join(p.get("text", "") for p in parts).strip()
    if not text:
        raise RuntimeError("Gemini returned an empty response")
    return text


def offline_agronomist(context, question):
    """Deterministic rule-based fallback so the feature works without an API key."""
    soil = context.get("soil") or {}
    r = context.get("latest_reading") or {}
    crop = context.get("crop") or (context.get("crop_prediction") or {}).get("recommended_crop") or "your crop"
    out = ["## Soil health summary"]
    ph = r.get("soil_ph") or soil.get("ph")
    if soil:
        out.append(f"Your soil is {soil.get('texture')} with {soil.get('organic_carbon')} g/kg organic carbon.")
    if ph:
        if ph < 5.5:
            out.append(f"pH {ph} is acidic: apply agricultural lime at 200-400 kg/acre before sowing.")
        elif ph > 7.8:
            out.append(f"pH {ph} is alkaline: apply gypsum 200 kg/acre and add organic manure.")
        else:
            out.append(f"pH {ph} is in a good range for most crops.")
    out.append("\n## Fertilizer schedule")
    n, p, k = r.get("nitrogen"), r.get("phosphorus"), r.get("potassium")
    if n is not None:
        out.append(f"- Nitrogen {n} mg/kg: " + ("LOW - apply urea 25 kg/acre in two split doses." if n < 40 else "adequate - maintain with 10 kg/acre urea top dressing."))
    if p is not None:
        out.append(f"- Phosphorus {p} mg/kg: " + ("LOW - apply DAP 50 kg/acre as basal dose." if p < 28 else "adequate."))
    if k is not None:
        out.append(f"- Potassium {k} mg/kg: " + ("LOW - apply MOP 30 kg/acre." if k < 100 else "adequate."))
    out.append("- Add 2-4 tonnes/acre of well-decomposed farmyard manure before planting.")
    irr = context.get("irrigation") or {}
    out.append("\n## Irrigation advice")
    if irr:
        if irr.get("skipped_due_to_rain"):
            out.append("Rain is expected/reported, so irrigation can be postponed.")
        elif irr.get("needs_irrigation"):
            out.append(f"Irrigate for about {irr.get('irrigation_minutes')} minutes to bring moisture to "
                       f"{irr.get('target_moisture')}%. Water early morning or evening to reduce evaporation.")
        else:
            out.append("Soil moisture is adequate; no irrigation needed right now.")
    growth = context.get("growth")
    if growth:
        out.append(f"\n## Crop stage\nYour crop is at the **{growth.get('stage')}** stage "
                   f"(day {growth.get('days_after_sowing')}, {growth.get('progress_percent')}% of the season). "
                   f"Expected harvest around {growth.get('expected_harvest_date')}.")
    cp = context.get("crop_prediction") or {}
    if cp:
        alts = ", ".join(a["crop"] for a in cp.get("alternatives", [])[1:3])
        out.append(f"\n## Crop suitability\nCurrent conditions suit **{cp.get('recommended_crop')}** best. Alternatives: {alts}.")
    yld = context.get("yield")
    if yld:
        out.append(f"\n## Yield outlook\nEstimated yield is about **{yld.get('yield_t_ha')} t/ha**.")
    if context.get("symptoms"):
        out.append(f"\n## Symptoms\nFor '{context['symptoms']}' on {crop}: yellowing of older leaves usually means nitrogen "
                   "deficiency; leaf spots or wilting may indicate fungal disease - remove affected leaves and consult "
                   "your local Krishi Vigyan Kendra for a correct fungicide.")
    if question:
        out.append(f"\n## Your question\n{question}\nPlease configure a Gemini API key for detailed conversational answers.")
    out.append("\nNote: offline agronomist mode. Add GEMINI_API_KEY in backend/.env for AI reports in your language.")
    return "\n".join(out)


def generate_agronomy_response(context, question=None, language="English", mode="report"):
    lang = language_name(language)
    prompt = build_prompt(context, question, lang, mode)
    if Config.GEMINI_API_KEY:
        try:
            return {"text": call_gemini(prompt), "engine": Config.GEMINI_MODEL, "language": lang}
        except Exception as exc:
            print(f"[AI] Gemini failed, falling back to offline agronomist: {exc}")
            return {"text": offline_agronomist(context, question), "engine": "offline-fallback",
                    "language": "English", "warning": str(exc)}
    return {"text": offline_agronomist(context, question), "engine": "offline", "language": "English"}
