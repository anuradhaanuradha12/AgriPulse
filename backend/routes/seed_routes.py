from flask import Blueprint, jsonify

from db import get_db
from utils import admin_required
from seed_demo import seed_demo_data

bp = Blueprint("seed", __name__, url_prefix="/api/admin")


@bp.post("/seed-demo")
@admin_required
def seed_demo():
    """Seed demo farmers/farms/soil entries into the CURRENT database.

    Works with the in-memory mongomock DB too, since it runs inside the live server process.
    Idempotent: already-seeded demo users are skipped.
    """
    created = seed_demo_data(get_db())
    return jsonify({"seeded": created, "message": f"Seeded {len(created)} demo farmer(s)."}), 201

