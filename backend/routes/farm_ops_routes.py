"""Farm operations: expenses, inventory, harvest, sales and crop-cycle margin.

Implements PRD FR-19 (expense ledger), FR-20 (harvest record) and the related
additions NF-22/23/24 (application log, inventory, stock/expiry alerts) and
NF-28/29 (sales and profit summary). Every record is scoped to an owned farm and
all money/quantity values are validated as non-negative.
"""
from datetime import date, timedelta
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from db import get_db
from utils import serialize, error, to_oid, now
from routes.common import farm_for_request

bp = Blueprint("farmops", __name__, url_prefix="/api")

EXPENSE_CATEGORIES = ("seed", "fertilizer", "labour", "transport", "water", "equipment",
                      "pesticide", "other")
INVENTORY_CATEGORIES = ("seed", "fertilizer", "pesticide", "equipment", "other")
PAYMENT_STATUSES = ("pending", "partial", "paid")


def _positive_number(value, field, allow_zero=True):
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None, f"{field} must be a number"
    if num < 0 or (num == 0 and not allow_zero):
        return None, f"{field} must be greater than 0"
    return round(num, 2), None


def _iso_date(value, field, required=True):
    if not value:
        return None, (f"{field} is required" if required else None)
    try:
        return date.fromisoformat(str(value)[:10]).isoformat(), None
    except (TypeError, ValueError):
        return None, f"{field} must be a valid date (YYYY-MM-DD)"


# ------------------------------------------------------------------ expenses
@bp.get("/expenses/<farm_id>")
@jwt_required()
def list_expenses(farm_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    q = {"farm_id": farm["_id"]}
    if request.args.get("category") in EXPENSE_CATEGORIES:
        q["category"] = request.args["category"]
    docs = list(get_db().expenses.find(q).sort("date", -1))
    total = round(sum(float(d.get("amount") or 0) for d in docs), 2)
    return jsonify({"expenses": serialize(docs), "total": total})


@bp.post("/expenses/<farm_id>")
@jwt_required()
def add_expense(farm_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    d = request.get_json(silent=True) or {}
    category = (d.get("category") or "other").lower()
    if category not in EXPENSE_CATEGORIES:
        return error(f"category must be one of: {', '.join(EXPENSE_CATEGORIES)}")
    amount, msg = _positive_number(d.get("amount"), "Amount", allow_zero=False)
    if msg:
        return error(msg)
    when, msg = _iso_date(d.get("date") or date.today().isoformat(), "Date")
    if msg:
        return error(msg)
    expense = {
        "farm_id": farm["_id"], "farmer_id": to_oid(get_jwt_identity()),
        "category": category, "amount": amount, "currency": "INR", "date": when,
        "notes": str(d.get("notes") or "")[:500], "created_at": now(),
    }
    expense["_id"] = get_db().expenses.insert_one(expense).inserted_id
    return jsonify({"expense": serialize(expense)}), 201


@bp.delete("/expenses/<farm_id>/<expense_id>")
@jwt_required()
def delete_expense(farm_id, expense_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    res = get_db().expenses.delete_one({"_id": to_oid(expense_id), "farm_id": farm["_id"]})
    if not res.deleted_count:
        return error("Expense not found", 404)
    return jsonify({"deleted": True})


# ----------------------------------------------------------------- inventory
def _decorate_inventory(item):
    today = date.today()
    qty = float(item.get("quantity") or 0)
    reorder = float(item.get("reorder_level") or 0)
    item["low_stock"] = reorder > 0 and qty <= reorder
    expiry = item.get("expiry_date")
    if expiry:
        try:
            days = (date.fromisoformat(expiry) - today).days
            item["expiring_soon"] = days <= 30
            item["days_to_expiry"] = days
        except ValueError:
            item["expiring_soon"] = False
    else:
        item["expiring_soon"] = False
    return item


@bp.get("/inventory/<farm_id>")
@jwt_required()
def list_inventory(farm_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    items = [_decorate_inventory(i) for i in
             get_db().inventory.find({"farm_id": farm["_id"]}).sort("name", 1)]
    return jsonify({
        "items": serialize(items),
        "low_stock": sum(1 for i in items if i["low_stock"]),
        "expiring_soon": sum(1 for i in items if i["expiring_soon"]),
    })


@bp.post("/inventory/<farm_id>")
@jwt_required()
def add_inventory_item(farm_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    d = request.get_json(silent=True) or {}
    name = (d.get("name") or "").strip()
    if len(name) < 2:
        return error("Item name must be at least 2 characters")
    category = (d.get("category") or "other").lower()
    if category not in INVENTORY_CATEGORIES:
        return error(f"category must be one of: {', '.join(INVENTORY_CATEGORIES)}")
    quantity, msg = _positive_number(d.get("quantity"), "Quantity")
    if msg:
        return error(msg)
    reorder, msg = _positive_number(d.get("reorder_level") or 0, "Reorder level")
    if msg:
        return error(msg)
    expiry, msg = _iso_date(d.get("expiry_date"), "Expiry date", required=False)
    if msg:
        return error(msg)
    item = {
        "farm_id": farm["_id"], "farmer_id": to_oid(get_jwt_identity()),
        "name": name[:100], "category": category, "quantity": quantity,
        "unit": str(d.get("unit") or "kg")[:20], "reorder_level": reorder,
        "expiry_date": expiry, "supplier": str(d.get("supplier") or "")[:120],
        "created_at": now(),
    }
    item["_id"] = get_db().inventory.insert_one(item).inserted_id
    return jsonify({"item": serialize(_decorate_inventory(item))}), 201


@bp.patch("/inventory/<farm_id>/<item_id>")
@jwt_required()
def update_inventory_item(farm_id, item_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    item = get_db().inventory.find_one({"_id": to_oid(item_id), "farm_id": farm["_id"]})
    if not item:
        return error("Item not found", 404)
    d = request.get_json(silent=True) or {}
    upd = {}
    if "name" in d:
        name = (d.get("name") or "").strip()
        if len(name) < 2:
            return error("Item name must be at least 2 characters")
        upd["name"] = name[:100]
    if "category" in d:
        if (d.get("category") or "").lower() not in INVENTORY_CATEGORIES:
            return error(f"category must be one of: {', '.join(INVENTORY_CATEGORIES)}")
        upd["category"] = d["category"].lower()
    for field, label in (("quantity", "Quantity"), ("reorder_level", "Reorder level")):
        if field in d:
            value, msg = _positive_number(d.get(field), label)
            if msg:
                return error(msg)
            upd[field] = value
    if "unit" in d:
        upd["unit"] = str(d.get("unit") or "kg")[:20]
    if "expiry_date" in d:
        expiry, msg = _iso_date(d.get("expiry_date"), "Expiry date", required=False)
        if msg:
            return error(msg)
        upd["expiry_date"] = expiry
    if "supplier" in d:
        upd["supplier"] = str(d.get("supplier") or "")[:120]
    if upd:
        get_db().inventory.update_one({"_id": item["_id"]}, {"$set": upd})
        item.update(upd)
    return jsonify({"item": serialize(_decorate_inventory(item))})


@bp.delete("/inventory/<farm_id>/<item_id>")
@jwt_required()
def delete_inventory_item(farm_id, item_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    res = get_db().inventory.delete_one({"_id": to_oid(item_id), "farm_id": farm["_id"]})
    if not res.deleted_count:
        return error("Item not found", 404)
    return jsonify({"deleted": True})


# ------------------------------------------------------------------ harvest
@bp.get("/harvest/<farm_id>")
@jwt_required()
def list_harvest(farm_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    docs = list(get_db().harvest_records.find({"farm_id": farm["_id"]}).sort("date", -1))
    return jsonify({"harvests": serialize(docs)})


@bp.post("/harvest/<farm_id>")
@jwt_required()
def add_harvest(farm_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    d = request.get_json(silent=True) or {}
    crop = (d.get("crop") or farm.get("crop") or "").strip().lower()
    if len(crop) < 2:
        return error("Crop is required")
    quantity, msg = _positive_number(d.get("quantity"), "Harvest quantity", allow_zero=False)
    if msg:
        return error(msg)
    losses, msg = _positive_number(d.get("losses") or 0, "Losses")
    if msg:
        return error(msg)
    when, msg = _iso_date(d.get("date") or date.today().isoformat(), "Date")
    if msg:
        return error(msg)
    record = {
        "farm_id": farm["_id"], "farmer_id": to_oid(get_jwt_identity()),
        "plot_id": to_oid(d.get("plot_id")) if d.get("plot_id") else None,
        "crop": crop, "date": when, "quantity": quantity,
        "unit": str(d.get("unit") or "kg")[:20], "grade": str(d.get("grade") or "")[:40],
        "losses": losses, "notes": str(d.get("notes") or "")[:500], "created_at": now(),
    }
    record["_id"] = get_db().harvest_records.insert_one(record).inserted_id
    return jsonify({"harvest": serialize(record)}), 201


@bp.delete("/harvest/<farm_id>/<record_id>")
@jwt_required()
def delete_harvest(farm_id, record_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    res = get_db().harvest_records.delete_one({"_id": to_oid(record_id), "farm_id": farm["_id"]})
    if not res.deleted_count:
        return error("Harvest record not found", 404)
    return jsonify({"deleted": True})


# -------------------------------------------------------------------- sales
@bp.get("/sales/<farm_id>")
@jwt_required()
def list_sales(farm_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    docs = list(get_db().sales.find({"farm_id": farm["_id"]}).sort("date", -1))
    revenue = round(sum(float(d.get("total_amount") or 0) for d in docs), 2)
    return jsonify({"sales": serialize(docs), "revenue": revenue})


@bp.post("/sales/<farm_id>")
@jwt_required()
def add_sale(farm_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    d = request.get_json(silent=True) or {}
    buyer = (d.get("buyer") or "").strip()
    if len(buyer) < 2:
        return error("Buyer name must be at least 2 characters")
    crop = (d.get("crop") or farm.get("crop") or "").strip().lower()
    if len(crop) < 2:
        return error("Crop is required")
    quantity, msg = _positive_number(d.get("quantity"), "Sale quantity", allow_zero=False)
    if msg:
        return error(msg)
    unit_price, msg = _positive_number(d.get("unit_price"), "Unit price", allow_zero=False)
    if msg:
        return error(msg)
    transport, msg = _positive_number(d.get("transport_cost") or 0, "Transport cost")
    if msg:
        return error(msg)
    payment = (d.get("payment_status") or "pending").lower()
    if payment not in PAYMENT_STATUSES:
        return error(f"payment_status must be one of: {', '.join(PAYMENT_STATUSES)}")
    when, msg = _iso_date(d.get("date") or date.today().isoformat(), "Date")
    if msg:
        return error(msg)
    total = round(quantity * unit_price, 2)
    sale = {
        "farm_id": farm["_id"], "farmer_id": to_oid(get_jwt_identity()),
        "buyer": buyer[:120], "crop": crop, "date": when, "quantity": quantity,
        "unit": str(d.get("unit") or "kg")[:20], "unit_price": unit_price,
        "total_amount": total, "transport_cost": transport, "currency": "INR",
        "payment_status": payment, "notes": str(d.get("notes") or "")[:500],
        "created_at": now(),
    }
    sale["_id"] = get_db().sales.insert_one(sale).inserted_id
    return jsonify({"sale": serialize(sale)}), 201


@bp.delete("/sales/<farm_id>/<sale_id>")
@jwt_required()
def delete_sale(farm_id, sale_id):
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    res = get_db().sales.delete_one({"_id": to_oid(sale_id), "farm_id": farm["_id"]})
    if not res.deleted_count:
        return error("Sale not found", 404)
    return jsonify({"deleted": True})


# ------------------------------------------------------------------ summary
@bp.get("/ops/summary/<farm_id>")
@jwt_required()
def ops_summary(farm_id):
    """Revenue, recorded costs and estimated margin for the farm's crop cycle."""
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    db = get_db()
    fid = farm["_id"]
    expenses = list(db.expenses.find({"farm_id": fid}))
    sales = list(db.sales.find({"farm_id": fid}))
    expense_total = round(sum(float(e.get("amount") or 0) for e in expenses), 2)
    sale_total = round(sum(float(s.get("total_amount") or 0) for s in sales), 2)
    transport_total = round(sum(float(s.get("transport_cost") or 0) for s in sales), 2)
    by_category = {}
    for e in expenses:
        by_category[e.get("category", "other")] = round(
            by_category.get(e.get("category", "other"), 0) + float(e.get("amount") or 0), 2)
    by_crop = {}
    for s in sales:
        crop = s.get("crop") or "unknown"
        by_crop[crop] = round(by_crop.get(crop, 0) + float(s.get("total_amount") or 0), 2)
    harvested = round(sum(float(h.get("quantity") or 0) for h in
                          db.harvest_records.find({"farm_id": fid})), 2)
    open_tasks = db.tasks.count_documents({"farm_id": fid, "status": "open"})
    today = date.today().isoformat()
    upcoming = db.tasks.count_documents({"farm_id": fid, "status": "open",
                                         "due_date": {"$lte": (date.today() + timedelta(days=7)).isoformat(),
                                                      "$gte": today}})
    return jsonify({
        "summary": {
            "expense_total": expense_total,
            "revenue": sale_total,
            "transport_total": transport_total,
            "estimated_margin": round(sale_total - expense_total - transport_total, 2),
            "harvested_quantity": harvested,
            "open_tasks": open_tasks,
            "due_within_7_days": upcoming,
            "plots": db.plots.count_documents({"farm_id": fid}),
            "expenses_by_category": by_category,
            "revenue_by_crop": by_crop,
            "currency": "INR",
        }
    })
