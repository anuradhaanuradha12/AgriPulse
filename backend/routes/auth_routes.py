import re
import secrets
from flask import Blueprint, request, jsonify
from flask_jwt_extended import create_access_token, jwt_required, get_jwt_identity
from pymongo.errors import DuplicateKeyError
from db import get_db
from extensions import bcrypt
from utils import now, serialize, error, to_oid
from services.gemini_service import SUPPORTED_LANGUAGES

bp = Blueprint("auth", __name__, url_prefix="/api/auth")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _token_for(user):
    return create_access_token(identity=str(user["_id"]),
                               additional_claims={"role": user["role"], "name": user["name"]})


def create_user_with_farm(db, name, email, password, role="farmer", language="en", phone="", village=""):
    user = {"name": name, "email": email, "password_hash": bcrypt.generate_password_hash(password).decode(),
            "role": role, "language": language, "phone": phone, "active": True, "created_at": now()}
    user["_id"] = db.users.insert_one(user).inserted_id
    if role == "farmer":
        farm = {"farmer_id": user["_id"], "name": f"{name.split()[0]}'s Farm", "village": village,
                "latitude": None, "longitude": None, "address": village, "crop": "", "irrigation_method": "drip",
                "soil_type": "", "previous_crop": "", "sowing_date": None,
                "area_acres": 1.0, "soil_profile": None, "created_at": now()}
        farm["_id"] = db.farms.insert_one(farm).inserted_id
    return user


@bp.post("/register")
def register():
    d = request.get_json(silent=True) or {}
    name, email, password = (d.get("name") or "").strip(), (d.get("email") or "").strip().lower(), d.get("password") or ""
    if len(name) < 2:
        return error("Enter your full name")
    if not EMAIL_RE.match(email):
        return error("Enter a valid email address")
    if len(password) < 6:
        return error("Password must be at least 6 characters")
    lang = d.get("language", "en") if d.get("language", "en") in SUPPORTED_LANGUAGES else "en"
    try:
        user = create_user_with_farm(get_db(), name, email, password, "farmer", lang,
                                     (d.get("phone") or "").strip(), (d.get("village") or "").strip())
    except DuplicateKeyError:
        return error("An account with this email already exists", 409)
    return jsonify({"token": _token_for(user), "user": serialize(user)}), 201


@bp.post("/login")
def login():
    d = request.get_json(silent=True) or {}
    email = (d.get("email") or "").strip().lower()
    user = get_db().users.find_one({"email": email})
    if not user or not bcrypt.check_password_hash(user["password_hash"], d.get("password") or ""):
        return error("Incorrect email or password", 401)
    if user.get("active") is False:
        return error("This account has been disabled. Contact your cooperative administrator.", 403)
    return jsonify({"token": _token_for(user), "user": serialize(user)})


@bp.get("/me")
@jwt_required()
def me():
    user = get_db().users.find_one({"_id": to_oid(get_jwt_identity())})
    if not user:
        return error("User not found", 404)
    return jsonify({"user": serialize(user)})


@bp.put("/me")
@jwt_required()
def update_me():
    d = request.get_json(silent=True) or {}
    upd = {}
    if d.get("language") in SUPPORTED_LANGUAGES:
        upd["language"] = d["language"]
    for f in ("name", "phone"):
        if isinstance(d.get(f), str) and d[f].strip():
            upd[f] = d[f].strip()
    # Optional password change: {current_password, new_password}
    if d.get("new_password"):
        if len(d["new_password"]) < 6:
            return error("New password must be at least 6 characters")
        user = get_db().users.find_one({"_id": to_oid(get_jwt_identity())})
        if not user or not bcrypt.check_password_hash(user["password_hash"], d.get("current_password") or ""):
            return error("Current password is incorrect", 403)
        upd["password_hash"] = bcrypt.generate_password_hash(d["new_password"]).decode()
    if upd:
        get_db().users.update_one({"_id": to_oid(get_jwt_identity())}, {"$set": upd})
    return me()
