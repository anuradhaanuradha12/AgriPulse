"""District oversight for the government / cooperative role.

Read-only aggregates across every farm, plus the audit trail written by privileged
actions. Admin sees the same data (admin is the cooperative superuser).
"""
from flask import Blueprint, request, jsonify
from db import get_db
from utils import serialize, roles_required

bp = Blueprint("government", __name__, url_prefix="/api/gov")

OVERSIGHT = ("government", "admin")


def _sum(docs, field):
    return round(sum(float(d.get(field) or 0) for d in docs), 2)


@bp.get("/overview")
@roles_required(*OVERSIGHT)
def overview():
    db = get_db()
    farms = list(db.farms.find())
    harvests = list(db.harvest_records.find())
    sales = list(db.sales.find())
    expenses = list(db.expenses.find())
    alerts = list(db.alerts.find())
    health = list(db.health_checks.find())

    crops, by_crop = {}, {}
    for farm in farms:
        crop = (farm.get("crop") or "unspecified").lower()
        entry = crops.setdefault(crop, {"crop": crop, "farms": 0, "acres": 0.0})
        entry["farms"] += 1
        entry["acres"] = round(entry["acres"] + float(farm.get("area_acres") or 0), 2)
        prod = by_crop.setdefault(crop, {"crop": crop, "harvested": 0.0, "losses": 0.0, "revenue": 0.0})
        prod["harvested"] = round(prod["harvested"] + sum(
            float(h.get("quantity") or 0) for h in harvests if h.get("farm_id") == farm["_id"]), 2)
        prod["losses"] = round(prod["losses"] + sum(
            float(h.get("losses") or 0) for h in harvests if h.get("farm_id") == farm["_id"]), 2)
        prod["revenue"] = round(prod["revenue"] + sum(
            float(s.get("total_amount") or 0) for s in sales if s.get("farm_id") == farm["_id"]), 2)

    revenue = _sum(sales, "total_amount")
    spend = _sum(expenses, "amount")
    consulted = {
        "open": db.consultations.count_documents({"status": "open"}),
        "in_review": db.consultations.count_documents({"status": "in_review"}),
        "unresolved": db.consultations.count_documents({"status": {"$ne": "resolved"}}),
        "resolved": db.consultations.count_documents({"status": "resolved"}),
    }
    return jsonify({"overview": {
        "users": {
            "farmers": db.users.count_documents({"role": "farmer"}),
            "agronomists": db.users.count_documents({"role": "agronomist"}),
            "buyers": db.users.count_documents({"role": "buyer"}),
            "government": db.users.count_documents({"role": "government"}),
        },
        "farms": len(farms), "plots": db.plots.count_documents({}),
        "area_acres": round(sum(float(f.get("area_acres") or 0) for f in farms), 2),
        "villages": len({f.get("village") for f in farms if f.get("village")}),
        "crop_distribution": sorted(crops.values(), key=lambda c: -c["acres"]),
        "crop_performance": sorted(by_crop.values(), key=lambda c: -c["revenue"]),
        "production": {
            "harvested": _sum(harvests, "quantity"),
            "losses": _sum(harvests, "losses"),
            "records": len(harvests),
        },
        "finance": {
            "revenue": revenue, "expenses": spend, "margin": round(revenue - spend, 2),
            "margin_pct": round((revenue - spend) / revenue * 100, 1) if revenue else 0,
            "sales_records": len(sales), "expense_records": len(expenses),
        },
        "alerts": {
            "total": len(alerts),
            "unread": sum(1 for a in alerts if not a.get("read")),
            "high": sum(1 for a in alerts if a.get("severity") == "high"),
        },
        "crop_health": {
            "checks": len(health),
            "disease": sum(1 for h in health if (h.get("result") or {}).get("category") == "disease"),
            "pest": sum(1 for h in health if (h.get("result") or {}).get("category") == "pest"),
            "healthy": sum(1 for h in health if (h.get("result") or {}).get("category") == "healthy"),
        },
        "consultations": consulted,
        "marketplace": {
            "active_listings": db.listings.count_documents({"status": "active"}),
            "pending_orders": db.market_orders.count_documents({"status": "pending"}),
            "fulfilled_orders": db.market_orders.count_documents({"status": "fulfilled"}),
            "gmv": round(sum(float(o.get("total_amount") or 0) for o in
                             db.market_orders.find({"status": "fulfilled"})), 2),
        },
        "advisories": db.advisories.count_documents({"active": True}),
    }})


@bp.get("/regions")
@roles_required(*OVERSIGHT)
def regions():
    db = get_db()
    farms = list(db.farms.find())
    users = {u["_id"]: u for u in db.users.find({}, {"name": 1, "village": 1})}
    harvests = list(db.harvest_records.find())
    sales = list(db.sales.find())
    expenses = list(db.expenses.find())
    buckets = {}
    for farm in farms:
        key = (farm.get("village") or "Unassigned").strip() or "Unassigned"
        b = buckets.setdefault(key, {
            "village": key, "farms": 0, "farmers": set(), "acreage": 0.0,
            "harvested": 0.0, "revenue": 0.0, "expenses": 0.0,
        })
        b["farms"] += 1
        if farm.get("farmer_id"):
            b["farmers"].add(farm["farmer_id"])
        b["acreage"] = round(b["acreage"] + float(farm.get("area_acres") or 0), 2)
        b["harvested"] = round(b["harvested"] + sum(
            float(h.get("quantity") or 0) for h in harvests if h.get("farm_id") == farm["_id"]), 2)
        b["revenue"] = round(b["revenue"] + sum(
            float(s.get("total_amount") or 0) for s in sales if s.get("farm_id") == farm["_id"]), 2)
        b["expenses"] = round(b["expenses"] + sum(
            float(e.get("amount") or 0) for e in expenses if e.get("farm_id") == farm["_id"]), 2)
    rows = []
    for b in buckets.values():
        rows.append({
            "village": b["village"], "farms": b["farms"], "farmers": len(b["farmers"]),
            "acreage": b["acreage"], "harvested": b["harvested"],
            "revenue": b["revenue"], "expenses": b["expenses"],
            "margin": round(b["revenue"] - b["expenses"], 2),
        })
    return jsonify({"regions": sorted(rows, key=lambda r: -r["acreage"])})


@bp.get("/audit")
@roles_required(*OVERSIGHT)
def audit_trail():
    try:
        limit = min(int(request.args.get("limit", 100)), 500)
    except ValueError:
        limit = 100
    q = {}
    if request.args.get("entity"):
        q["entity"] = request.args["entity"]
    if request.args.get("action"):
        q["action"] = request.args["action"]
    docs = list(get_db().audit_logs.find(q).sort("created_at", -1).limit(limit))
    return jsonify({"entries": serialize(docs)})
