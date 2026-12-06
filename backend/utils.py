from datetime import datetime, timezone
from bson import ObjectId
from flask import jsonify
from flask_jwt_extended import get_jwt, verify_jwt_in_request
from functools import wraps


def now():
    return datetime.now(timezone.utc)


def to_oid(value):
    try:
        return ObjectId(str(value))
    except Exception:
        return None


def serialize(doc):
    """Recursively convert Mongo docs (ObjectId, datetime) into JSON-safe values."""
    if isinstance(doc, list):
        return [serialize(d) for d in doc]
    if isinstance(doc, dict):
        out = {}
        for k, v in doc.items():
            if k == "password_hash":
                continue
            key = "id" if k == "_id" else k
            out[key] = serialize(v)
        return out
    if isinstance(doc, ObjectId):
        return str(doc)
    if isinstance(doc, datetime):
        if doc.tzinfo is None:
            doc = doc.replace(tzinfo=timezone.utc)
        return doc.isoformat()
    return doc


def error(message, status=400):
    return jsonify({"error": message}), status


def roles_required(*roles):
    """Allow only the given roles (use after verifying the JWT)."""
    allowed = set(roles)

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            verify_jwt_in_request()
            if get_jwt().get("role") not in allowed:
                return error("You do not have access to this resource", 403)
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        verify_jwt_in_request()
        if get_jwt().get("role") != "admin":
            return error("Administrator access required", 403)
        return fn(*args, **kwargs)
    return wrapper


def as_utc(dt):
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt
