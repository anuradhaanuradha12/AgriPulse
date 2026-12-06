"""Advisory broadcasts from the district agriculture office.

Government officers (and admins) publish crop/region advisories; every signed-in
user can read the active board. This is the one-way channel the PRD assigns to
the government role.
"""
from datetime import date
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from db import get_db
from utils import serialize, error, to_oid, now, roles_required
from routes.common import current_user, current_role
from services.audit import record as audit

bp = Blueprint("advisories", __name__, url_prefix="/api/advisories")

SEVERITIES = ("info", "watch", "critical")
PUBLISHERS = ("government", "admin")


@bp.get("")
@jwt_required()
def list_advisories():
    q = {}
    if request.args.get("all") != "1":
        q["active"] = True
    if request.args.get("crop"):
        q["crop"] = {"$in": [request.args["crop"].lower(), "all", ""]}
    if request.args.get("region"):
        q["region"] = {"$in": [request.args["region"], "all", ""]}
    if request.args.get("severity") in SEVERITIES:
        q["severity"] = request.args["severity"]
    rows = list(get_db().advisories.find(q).sort("created_at", -1).limit(100))
    return jsonify({"advisories": serialize(rows)})


@bp.post("")
@roles_required(*PUBLISHERS)
def create_advisory():
    d = request.get_json(silent=True) or {}
    title = (d.get("title") or "").strip()
    body = (d.get("body") or "").strip()
    if len(title) < 3:
        return error("Advisory title must be at least 3 characters")
    if len(body) < 10:
        return error("Advisory body must be at least 10 characters")
    severity = (d.get("severity") or "info").lower()
    if severity not in SEVERITIES:
        return error(f"severity must be one of: {', '.join(SEVERITIES)}")
    expiry = None
    if d.get("expires_on"):
        try:
            expiry = date.fromisoformat(str(d["expires_on"])[:10]).isoformat()
        except ValueError:
            return error("expires_on must be a valid date (YYYY-MM-DD)")
    user = current_user()
    doc = {
        "title": title[:140], "body": body[:3000],
        "crop": (d.get("crop") or "all").strip().lower(), "region": (d.get("region") or "all").strip(),
        "severity": severity, "active": True, "expires_on": expiry,
        "author_id": user["_id"], "author_name": user["name"], "author_role": user["role"],
        "created_at": now(),
    }
    doc["_id"] = get_db().advisories.insert_one(doc).inserted_id
    audit(user, "advisory.publish", "advisory", doc["_id"], {"severity": severity, "crop": doc["crop"]})
    return jsonify({"advisory": serialize(doc)}), 201


@bp.patch("/<advisory_id>")
@roles_required(*PUBLISHERS)
def update_advisory(advisory_id):
    db = get_db()
    doc = db.advisories.find_one({"_id": to_oid(advisory_id)})
    if not doc:
        return error("Advisory not found", 404)
    d = request.get_json(silent=True) or {}
    upd = {}
    if "active" in d:
        upd["active"] = bool(d["active"])
    if "severity" in d:
        if (d.get("severity") or "").lower() not in SEVERITIES:
            return error(f"severity must be one of: {', '.join(SEVERITIES)}")
        upd["severity"] = d["severity"].lower()
    if "body" in d:
        body = (d.get("body") or "").strip()
        if len(body) < 10:
            return error("Advisory body must be at least 10 characters")
        upd["body"] = body[:3000]
    if "expires_on" in d:
        if d["expires_on"]:
            try:
                upd["expires_on"] = date.fromisoformat(str(d["expires_on"])[:10]).isoformat()
            except ValueError:
                return error("expires_on must be a valid date (YYYY-MM-DD)")
        else:
            upd["expires_on"] = None
    if upd:
        db.advisories.update_one({"_id": doc["_id"]}, {"$set": upd})
        doc.update(upd)
        audit(current_user(), "advisory.update", "advisory", doc["_id"], {"fields": sorted(upd)})
    return jsonify({"advisory": serialize(doc)})


@bp.delete("/<advisory_id>")
@roles_required(*PUBLISHERS)
def delete_advisory(advisory_id):
    db = get_db()
    doc = db.advisories.find_one({"_id": to_oid(advisory_id)})
    if not doc:
        return error("Advisory not found", 404)
    if current_role() != "admin" and str(doc.get("author_id")) != get_jwt_identity():
        return error("Only the publishing office or an admin can delete this advisory", 403)
    db.advisories.delete_one({"_id": doc["_id"]})
    audit(current_user(), "advisory.delete", "advisory", doc["_id"], {"title": doc.get("title")})
    return jsonify({"deleted": True})
