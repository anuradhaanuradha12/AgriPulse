"""Expert consultation queue (PRD consultations collection).

A farmer raises a question against one of their farms; an agronomist claims it,
replies with advice and resolves it. Admins and government officers can read and
moderate every thread. Replies are embedded so a thread is always one document.
"""
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from db import get_db
from utils import serialize, error, to_oid, now, roles_required
from routes.common import current_user, current_role, own_farm_or_404
from services.audit import record as audit
from services.advisory import current_growth_stage
from services.gemini_service import generate_agronomy_response
from services.symptom_match import match_problems
from services.weather_service import get_farm_weather

bp = Blueprint("consultations", __name__, url_prefix="/api/consultations")

URGENCIES = ("low", "normal", "high")
STATUSES = ("open", "in_review", "answered", "resolved")
STAFF_READERS = ("agronomist", "admin", "government")
AI_AUTHOR = {"author_id": None, "author_name": "AgriPulse AI", "author_role": "ai"}


def _ai_analysis(farm, question):
    """
    First-pass analysis of a farmer's question using the same agronomy engine the
    AI advisor page uses (Gemini when a key is configured, otherwise the local
    rule-based engine). Returns a reply dict, or None if it could not be produced.
    """
    if not farm:
        return None
    try:
        db = get_db()
        reading = db.soil_entries.find_one({"farm_id": farm["_id"]}, sort=[("timestamp", -1)])
        soil = (farm.get("soil_profile") or {}).get("soil")
        crop = (farm.get("crop") or "").strip()
        growth = current_growth_stage(crop, farm.get("sowing_date")) if farm.get("sowing_date") else None
        weather = get_farm_weather(farm, reading) or {}
        context = {
            "farm": farm, "soil": soil, "latest_reading": reading, "crop": crop,
            "symptoms": question, "irrigation_method": farm.get("irrigation_method"),
            "growth": growth, "weather": {"current": weather.get("current")},
        }
        result = generate_agronomy_response(context, question, "en", "chat") or {}
        engine_text = (result.get("text") or "").strip()

        # Lead with the symptom match so the answer is about the reported problem,
        # then append the farm-data check from the agronomy engine.
        parts = []
        matches = match_problems(question)
        if matches:
            top = matches[0]
            header = f"## Likely problem\n**{top['name']}**"
            if top.get("pathogen"):
                header += f" ({top['pathogen']})"
            header += " — the symptoms you describe line up with this."
            parts.append(header)
            if top.get("symptoms"):
                parts.append(f"**Typical signs:** {top['symptoms']}")
            if top.get("conditions"):
                parts.append(f"**Spreads when:** {top['conditions']}")
            if top.get("management"):
                parts.append("**What to do now:**\n" + "\n".join(f"- {x}" for x in top["management"][:4]))
            if len(matches) > 1:
                parts.append("**Also possible:** " + ", ".join(m["name"] for m in matches[1:]))
            parts.append("*First pass from matching your description to the crop disease "
                         "knowledge base — confirm with a leaf scan or an agronomist before spraying.*")
        if engine_text:
            parts.append("## Check against your farm data\n" + engine_text)
        text = "\n\n".join(parts)
        if len(text.strip()) < 20:
            return None
        reply = dict(AI_AUTHOR)
        reply["body"] = text.strip()[:4000]
        reply["engine"] = (result or {}).get("engine")
        reply["ai"] = True
        reply["created_at"] = now()
        return reply
    except Exception as exc:  # never block a farmer's question on the AI step
        print(f"[CONSULT-AI] analysis skipped: {exc}")
        return None


def _enrich(rows):
    db = get_db()
    farms = {f["_id"]: f for f in db.farms.find({}, {"name": 1, "village": 1})}
    users = {u["_id"]: u["name"] for u in db.users.find({}, {"name": 1})}
    for row in rows:
        farm = farms.get(row.get("farm_id")) or {}
        row["farm_name"] = farm.get("name")
        row["village"] = farm.get("village") or ""
        row["farmer_name"] = users.get(row.get("farmer_id"), "")
    return rows


def _visible(doc, user):
    if not doc:
        return False
    role = current_role()
    if role in ("admin", "government"):
        return True
    if role == "agronomist":
        return True
    return str(doc.get("farmer_id")) == get_jwt_identity()


@bp.post("")
@roles_required("farmer")
def create_consultation():
    d = request.get_json(silent=True) or {}
    farm = own_farm_or_404(d.get("farm_id"))
    if not farm:
        return error("Farm not found", 404)
    subject = (d.get("subject") or "").strip()
    description = (d.get("description") or "").strip()
    if len(subject) < 3:
        return error("Give your question a short subject (at least 3 characters)")
    if len(description) < 10:
        return error("Describe the problem in at least 10 characters")
    urgency = (d.get("urgency") or "normal").lower()
    if urgency not in URGENCIES:
        return error(f"urgency must be one of: {', '.join(URGENCIES)}")
    user = current_user()
    doc = {
        "farm_id": farm["_id"], "farmer_id": user["_id"], "crop": (d.get("crop") or farm.get("crop") or "").strip().lower(),
        "subject": subject[:140], "description": description[:2000], "urgency": urgency,
        "status": "open", "assigned_to": None, "assigned_name": None, "replies": [],
        "created_at": now(), "updated_at": now(), "resolved_at": None,
    }
    doc["_id"] = get_db().consultations.insert_one(doc).inserted_id
    audit(user, "consultation.create", "consultation", doc["_id"], {"crop": doc["crop"], "urgency": urgency})

    # Answer straight away: an AI first pass lands in the thread within seconds, and an
    # agronomist can still claim the thread and add their own advice.
    ai_reply = _ai_analysis(farm, f"{subject}. {description}")
    if ai_reply:
        # The thread stays `open` on purpose: the farmer already has an answer, but the
        # question still shows in the agronomist queue for a human review.
        get_db().consultations.update_one({"_id": doc["_id"]}, {
            "$push": {"replies": ai_reply},
            "$set": {"updated_at": now(), "ai_replied_at": now()},
        })
        doc = get_db().consultations.find_one({"_id": doc["_id"]})
    return jsonify({"consultation": serialize(_enrich([doc])[0])}), 201


@bp.post("/<consultation_id>/ai-reply")
@jwt_required()
def ai_reply(consultation_id):
    """Ask the AI engine to analyse the thread again (e.g. after new symptoms are added)."""
    db = get_db()
    doc = db.consultations.find_one({"_id": to_oid(consultation_id)})
    if not _visible(doc, current_user()):
        return error("Consultation not found", 404)
    if doc.get("status") == "resolved":
        return error("This consultation is resolved; open a new question instead", 409)
    farm = db.farms.find_one({"_id": doc["farm_id"]})
    followup = " ".join(r.get("body", "") for r in doc.get("replies", []) if r.get("author_role") != "ai")
    question = f"{doc.get('subject', '')}. {doc.get('description', '')} {followup}".strip()
    reply = _ai_analysis(farm, question)
    if not reply:
        return error("The AI engine could not produce an analysis for this question right now")
    db.consultations.update_one({"_id": doc["_id"]}, {
        "$push": {"replies": reply},
        "$set": {"updated_at": now(), "ai_replied_at": now()},
    })
    doc = db.consultations.find_one({"_id": doc["_id"]})
    return jsonify({"consultation": serialize(_enrich([doc])[0])}), 201


@bp.get("")
@jwt_required()
def list_consultations():
    q = {}
    role = current_role()
    if role == "buyer":
        return error("Consultations are for farmers and farm advisors", 403)
    if role == "farmer":
        q["farmer_id"] = to_oid(get_jwt_identity())
    elif role == "agronomist" and request.args.get("mine") == "1":
        q["assigned_to"] = to_oid(get_jwt_identity())
    status = request.args.get("status")
    if status in STATUSES:
        q["status"] = status
    if request.args.get("urgency") in URGENCIES:
        q["urgency"] = request.args["urgency"]
    rows = list(get_db().consultations.find(q).sort("created_at", -1).limit(200))
    return jsonify({"consultations": serialize(_enrich(rows))})


@bp.get("/summary")
@roles_required(*STAFF_READERS)
def summary():
    db = get_db()
    return jsonify({"summary": {
        "open": db.consultations.count_documents({"status": "open"}),
        "in_review": db.consultations.count_documents({"status": "in_review"}),
        "answered": db.consultations.count_documents({"status": "answered"}),
        "resolved": db.consultations.count_documents({"status": "resolved"}),
        "high_urgency_open": db.consultations.count_documents(
            {"status": {"$in": ["open", "in_review"]}, "urgency": "high"}),
        "mine": db.consultations.count_documents(
            {"assigned_to": to_oid(get_jwt_identity()), "status": {"$in": ["open", "in_review"]}}),
    }})


@bp.get("/<consultation_id>")
@jwt_required()
def get_consultation(consultation_id):
    doc = get_db().consultations.find_one({"_id": to_oid(consultation_id)})
    if not _visible(doc, current_user()):
        return error("Consultation not found", 404)
    return jsonify({"consultation": serialize(_enrich([doc])[0])})


@bp.post("/<consultation_id>/claim")
@roles_required("agronomist", "admin")
def claim(consultation_id):
    db = get_db()
    doc = db.consultations.find_one({"_id": to_oid(consultation_id)})
    if not doc:
        return error("Consultation not found", 404)
    if doc.get("status") == "resolved":
        return error("This consultation is already resolved", 409)
    if doc.get("assigned_to") and str(doc["assigned_to"]) != get_jwt_identity():
        return error("Another agronomist has already claimed this consultation", 409)
    user = current_user()
    db.consultations.update_one({"_id": doc["_id"]}, {"$set": {
        "assigned_to": user["_id"], "assigned_name": user["name"],
        "status": "in_review", "updated_at": now(),
    }})
    audit(user, "consultation.claim", "consultation", doc["_id"])
    doc = db.consultations.find_one({"_id": doc["_id"]})
    return jsonify({"consultation": serialize(_enrich([doc])[0])})


@bp.post("/<consultation_id>/replies")
@jwt_required()
def reply(consultation_id):
    db = get_db()
    doc = db.consultations.find_one({"_id": to_oid(consultation_id)})
    if not _visible(doc, current_user()):
        return error("Consultation not found", 404)
    if doc.get("status") == "resolved":
        return error("This consultation is resolved; open a new question instead", 409)
    body = (request.get_json(silent=True) or {}).get("body") or ""
    body = body.strip()
    if len(body) < 2:
        return error("Write a reply before sending")
    user = current_user()
    role = user["role"]
    message = {"author_id": user["_id"], "author_name": user["name"],
               "author_role": role, "body": body[:4000], "created_at": now()}
    upd = {"$push": {"replies": message}, "$set": {"updated_at": now()}}
    if role in ("agronomist", "admin"):
        upd["$set"].update({"assigned_to": user["_id"], "assigned_name": user["name"],
                            "status": "answered"})
    elif doc.get("status") == "answered":
        upd["$set"]["status"] = "in_review"
    db.consultations.update_one({"_id": doc["_id"]}, upd)
    if role in ("agronomist", "admin"):
        audit(user, "consultation.reply", "consultation", doc["_id"], {"role": role})

    # A farmer adding detail gets an instant AI follow-up instead of waiting silently.
    if role == "farmer" and doc.get("status") != "resolved":
        farm = get_db().farms.find_one({"_id": doc["farm_id"]})
        question = f"{doc.get('subject', '')}. {doc.get('description', '')} {body}".strip()
        ai = _ai_analysis(farm, question)
        if ai:
            get_db().consultations.update_one({"_id": doc["_id"]}, {
                "$push": {"replies": ai},
                "$set": {"updated_at": now(), "ai_replied_at": now()},
            })

    doc = get_db().consultations.find_one({"_id": doc["_id"]})
    return jsonify({"consultation": serialize(_enrich([doc])[0])}), 201


@bp.patch("/<consultation_id>")
@jwt_required()
def update_consultation(consultation_id):
    db = get_db()
    doc = db.consultations.find_one({"_id": to_oid(consultation_id)})
    if not _visible(doc, current_user()):
        return error("Consultation not found", 404)
    d = request.get_json(silent=True) or {}
    status = (d.get("status") or "").lower()
    if status not in STATUSES:
        return error(f"status must be one of: {', '.join(STATUSES)}")
    role = current_role()
    is_owner = str(doc.get("farmer_id")) == get_jwt_identity()
    is_assigned = doc.get("assigned_to") and str(doc["assigned_to"]) == get_jwt_identity()
    if not (is_owner or is_assigned or role in ("admin", "government")):
        return error("Only the farmer or the assigned agronomist can change this", 403)
    if status == "answered" and not doc.get("replies"):
        return error("Reply to the farmer before marking it answered")
    upd = {"status": status, "updated_at": now(),
           "resolved_at": now() if status == "resolved" else None}
    db.consultations.update_one({"_id": doc["_id"]}, {"$set": upd})
    audit(current_user(), "consultation.status", "consultation", doc["_id"], {"status": status})
    doc = db.consultations.find_one({"_id": doc["_id"]})
    return jsonify({"consultation": serialize(_enrich([doc])[0])})
