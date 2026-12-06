"""Minimal audit trail for privileged and marketplace actions.

Records are append-only documents in `audit_logs`; they never contain secrets,
only who did what to which entity. Readable by admin and government roles.
"""
from db import get_db
from utils import now


def record(actor, action, entity, entity_id=None, detail=None):
    """Write one audit entry. Never raises: auditing must not break a request."""
    try:
        get_db().audit_logs.insert_one({
            "actor_id": actor.get("_id") if isinstance(actor, dict) else None,
            "actor_name": actor.get("name") if isinstance(actor, dict) else "system",
            "actor_role": actor.get("role") if isinstance(actor, dict) else "system",
            "action": action,
            "entity": entity,
            "entity_id": str(entity_id) if entity_id else None,
            "detail": detail or {},
            "created_at": now(),
        })
    except Exception:  # pragma: no cover - auditing is best effort
        pass
