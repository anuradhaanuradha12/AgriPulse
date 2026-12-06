"""Farm plot management (PRD FR-06 / collection `plots`).

A farm can be divided into plots, each with its own area, soil type and current
crop. Plots are owned through their parent farm, so every handler checks farm
ownership before touching plot data.
"""
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from db import get_db
from utils import serialize, error, to_oid, now
from routes.common import farm_for_request

bp = Blueprint("plots", __name__, url_prefix="/api/plots")


MAX_BOUNDARY_POINTS = 200


def _clean_boundary(raw):
    """Validate a sketched plot outline given as [x, y] or {x, y} points on a 0-100 grid."""
    if raw in (None, ""):
        return None, None
    if not isinstance(raw, list):
        return None, "Boundary must be a list of points"
    if len(raw) > MAX_BOUNDARY_POINTS:
        return None, f"A boundary can have at most {MAX_BOUNDARY_POINTS} points"
    points = []
    for point in raw:
        try:
            if isinstance(point, dict):
                x, y = float(point.get("x")), float(point.get("y"))
            else:
                x, y = float(point[0]), float(point[1])
        except (TypeError, ValueError, IndexError, KeyError):
            return None, "Each boundary point needs numeric x and y values"
        if not (0 <= x <= 100 and 0 <= y <= 100):
            return None, "Boundary points must sit inside the 0-100 sketch grid"
        points.append([round(x, 2), round(y, 2)])
    if points and len(points) < 3:
        return None, "Draw at least 3 points to close a boundary"
    return points or None, None


def _boundary_area_pct(points):
    """Shoelace area of the sketch as a share of the whole 0-100 grid."""
    if not points or len(points) < 3:
        return None
    total = 0.0
    for i in range(len(points)):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % len(points)]
        total += x1 * y2 - x2 * y1
    return round(abs(total) / 2 / 100, 1)


def _clean_plot(d, existing=None):
    """Validate/allowlist plot fields. Returns (fields, error_message)."""
    out = {}
    if existing is None or "name" in d:
        name = (d.get("name") or "").strip()
        if len(name) < 2:
            return None, "Plot name must be at least 2 characters"
        out["name"] = name[:80]
    if "area_acres" in d or existing is None:
        try:
            area = float(d.get("area_acres") or 0)
        except (TypeError, ValueError):
            return None, "Plot area must be a number"
        if area <= 0:
            return None, "Plot area must be greater than 0"
        out["area_acres"] = round(area, 2)
    for field in ("soil_type", "current_crop", "previous_crop", "notes"):
        if field in d:
            out[field] = str(d.get(field) or "").strip()[:200]
    if "boundary" in d:
        points, msg = _clean_boundary(d.get("boundary"))
        if msg:
            return None, msg
        out["boundary"] = points
        out["boundary_area_pct"] = _boundary_area_pct(points)
    return out, None


@bp.get("/<farm_id>")
@jwt_required()
def list_plots(farm_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    plots = list(get_db().plots.find({"farm_id": farm["_id"]}).sort("created_at", 1))
    return jsonify({"plots": serialize(plots)})


@bp.post("/<farm_id>")
@jwt_required()
def create_plot(farm_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    fields, msg = _clean_plot(request.get_json(silent=True) or {})
    if msg:
        return error(msg)
    plot = {"farm_id": farm["_id"], "farmer_id": to_oid(get_jwt_identity()), **fields,
            "created_at": now()}
    plot["_id"] = get_db().plots.insert_one(plot).inserted_id
    return jsonify({"plot": serialize(plot)}), 201


@bp.patch("/<farm_id>/<plot_id>")
@jwt_required()
def update_plot(farm_id, plot_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    plot = get_db().plots.find_one({"_id": to_oid(plot_id), "farm_id": farm["_id"]})
    if not plot:
        return error("Plot not found", 404)
    fields, msg = _clean_plot(request.get_json(silent=True) or {}, existing=plot)
    if msg:
        return error(msg)
    if fields:
        get_db().plots.update_one({"_id": plot["_id"]}, {"$set": fields})
        plot.update(fields)
    return jsonify({"plot": serialize(plot)})


@bp.delete("/<farm_id>/<plot_id>")
@jwt_required()
def delete_plot(farm_id, plot_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    pid = to_oid(plot_id)
    res = get_db().plots.delete_one({"_id": pid, "farm_id": farm["_id"]})
    if not res.deleted_count:
        return error("Plot not found", 404)
    # Detach dependent records instead of deleting their history.
    db = get_db()
    for coll in ("tasks", "harvest_records"):
        db[coll].update_many({"plot_id": pid, "farm_id": farm["_id"]}, {"$set": {"plot_id": None}})
    return jsonify({"deleted": True})
