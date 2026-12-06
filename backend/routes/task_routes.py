"""Task calendar (PRD FR-18): scheduled farm work with status and due dates."""
from datetime import date
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from db import get_db
from utils import serialize, error, to_oid, now
from routes.common import farm_for_request

bp = Blueprint("tasks", __name__, url_prefix="/api/tasks")

CATEGORIES = ("sowing", "irrigation", "fertilizer", "scouting", "pruning", "harvest", "other")
STATUSES = ("open", "done", "skipped")


def _parse_date(value):
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


@bp.get("/<farm_id>")
@jwt_required()
def list_tasks(farm_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    q = {"farm_id": farm["_id"]}
    if request.args.get("status") in STATUSES:
        q["status"] = request.args["status"]
    tasks = list(get_db().tasks.find(q).sort("due_date", 1))
    return jsonify({"tasks": serialize(tasks)})


@bp.post("/<farm_id>")
@jwt_required()
def create_task(farm_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    d = request.get_json(silent=True) or {}
    title = (d.get("title") or "").strip()
    if len(title) < 2:
        return error("Task title must be at least 2 characters")
    category = (d.get("category") or "other").lower()
    if category not in CATEGORIES:
        return error(f"category must be one of: {', '.join(CATEGORIES)}")
    due = _parse_date(d.get("due_date"))
    if not due:
        return error("A valid due date (YYYY-MM-DD) is required")
    plot_id = to_oid(d.get("plot_id")) if d.get("plot_id") else None
    if plot_id and not get_db().plots.find_one({"_id": plot_id, "farm_id": farm["_id"]}):
        return error("Plot not found on this farm", 404)
    task = {
        "farm_id": farm["_id"], "farmer_id": to_oid(get_jwt_identity()),
        "plot_id": plot_id, "title": title[:160], "category": category,
        "due_date": due.isoformat(), "status": "open",
        "notes": str(d.get("notes") or "")[:500], "completed_at": None, "created_at": now(),
    }
    task["_id"] = get_db().tasks.insert_one(task).inserted_id
    return jsonify({"task": serialize(task)}), 201


@bp.patch("/<farm_id>/<task_id>")
@jwt_required()
def update_task(farm_id, task_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    task = get_db().tasks.find_one({"_id": to_oid(task_id), "farm_id": farm["_id"]})
    if not task:
        return error("Task not found", 404)
    d = request.get_json(silent=True) or {}
    upd = {}
    if "title" in d:
        title = (d.get("title") or "").strip()
        if len(title) < 2:
            return error("Task title must be at least 2 characters")
        upd["title"] = title[:160]
    if "category" in d:
        category = (d.get("category") or "").lower()
        if category not in CATEGORIES:
            return error(f"category must be one of: {', '.join(CATEGORIES)}")
        upd["category"] = category
    if "due_date" in d:
        due = _parse_date(d.get("due_date"))
        if not due:
            return error("A valid due date (YYYY-MM-DD) is required")
        upd["due_date"] = due.isoformat()
    if "status" in d:
        status = (d.get("status") or "").lower()
        if status not in STATUSES:
            return error(f"status must be one of: {', '.join(STATUSES)}")
        upd["status"] = status
        upd["completed_at"] = now() if status == "done" else None
    if "notes" in d:
        upd["notes"] = str(d.get("notes") or "")[:500]
    if upd:
        get_db().tasks.update_one({"_id": task["_id"]}, {"$set": upd})
        task.update(upd)
    return jsonify({"task": serialize(task)})


@bp.delete("/<farm_id>/<task_id>")
@jwt_required()
def delete_task(farm_id, task_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    res = get_db().tasks.delete_one({"_id": to_oid(task_id), "farm_id": farm["_id"]})
    if not res.deleted_count:
        return error("Task not found", 404)
    return jsonify({"deleted": True})
