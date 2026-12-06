"""Marketplace: farmer produce listings and buyer orders (PRD NF-25/NF-26).

A farmer lists a harvest lot; a buyer places an order against it; the farmer
accepts, rejects or fulfils. Fulfilling an order writes a linked `sales` record so
marketplace income shows up in the farm P&L, and draws down the listing quantity.
"""
from datetime import date
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from db import get_db
from utils import serialize, error, to_oid, now, roles_required
from routes.common import current_user, current_role, own_farm_or_404, default_farm_for_user, farm_for_request
from services.audit import record as audit
from services.advisory import harvest_prediction
from services.market_data import market_analysis, forecast_price, monthly_averages

bp = Blueprint("market", __name__, url_prefix="/api/market")

UNITS = ("kg", "quintal", "tonne", "bag", "piece", "dozen")
QUALITY = ("a", "b", "c", "")
LISTING_STATUSES = ("active", "sold", "withdrawn")
ORDER_STATUSES = ("pending", "accepted", "rejected", "fulfilled", "cancelled")


def _num(value, field, minimum=0.01):
    try:
        n = round(float(value), 2)
    except (TypeError, ValueError):
        return None, error(f"{field} must be a number")
    if n < minimum:
        return None, error(f"{field} must be at least {minimum}")
    return n, None


def _enrich(docs):
    db = get_db()
    farms = {f["_id"]: f for f in db.farms.find({}, {"name": 1, "village": 1})}
    users = {u["_id"]: u["name"] for u in db.users.find({}, {"name": 1})}
    for doc in docs:
        farm = farms.get(doc.get("farm_id")) or {}
        doc["farm_name"] = farm.get("name")
        doc["village"] = doc.get("village") or farm.get("village") or ""
        doc["farmer_name"] = users.get(doc.get("farmer_id"), "")
        if "buyer_id" in doc:
            doc["buyer_name"] = users.get(doc.get("buyer_id"), "")
    return docs


# ------------------------------- price forecast -------------------------------

@bp.get("/price-forecast/<farm_id>")
@jwt_required()
def price_forecast(farm_id):
    """What price the farm's crop is likely to fetch at harvest.

    Built from the trailing one-year price series (current rate + same-season window
    last year + monthly best/worst months) and anchored to the field's own harvest
    date. It is clearly labelled as an estimate, never an observed market price.
    """
    farm = farm_for_request(farm_id)
    if not farm:
        return error("Farm not found", 404)
    crop = (request.args.get("crop") or farm.get("crop") or "").strip().lower()
    if not crop:
        return jsonify({"status": "missing_data",
                        "message": "Set a crop on this field to forecast its price."})
    analysis = market_analysis(crop, market=farm.get("village") or "local")
    if analysis.get("status") == "missing_data":
        return jsonify({**analysis, "crop": crop})
    rows = analysis.get("actual_price_data") or []

    harvest_date = request.args.get("harvest_date")
    harvest_basis = "manual"
    if not harvest_date:
        cycle = get_db().crop_cycles.find_one({"farm_id": farm["_id"], "status": "active"},
                                              sort=[("created_at", -1)])
        if cycle and cycle.get("expected_harvest_date"):
            harvest_date = cycle["expected_harvest_date"]
            harvest_basis = "crop_cycle"
        elif farm.get("sowing_date"):
            hp = harvest_prediction(crop, farm["sowing_date"])
            if hp:
                harvest_date = hp["expected_harvest_date"]
                harvest_basis = "crop_reference"
    forecast = forecast_price(rows, harvest_date)
    if forecast:
        forecast["harvest_basis"] = harvest_basis

    months = monthly_averages(rows)
    ranked = sorted(months, key=lambda m: m["average_price"], reverse=True)
    ml_prediction = None
    try:
        from ml.predictor import predict_market_price
        ml_prediction = predict_market_price(crop, rows)
    except Exception:
        ml_prediction = None

    summary = analysis.get("analysis") or {}
    return jsonify({
        "status": "ok",
        "crop": crop,
        "market": analysis.get("market"),
        "source": summary.get("source"),
        "source_note": ("Built on the one-year sample/reference price series because no live AGMARKNET "
                        "feed is wired yet."),
        "current": {"price": summary.get("latest_price"), "date": summary.get("latest_date"),
                    "unit": "quintal"},
        "year": {"average_price": summary.get("average_price"), "min_price": summary.get("min_price"),
                 "max_price": summary.get("max_price"), "trend": summary.get("trend"),
                 "volatility_percent": summary.get("volatility_percent"),
                 "period_start": summary.get("period_start"), "period_end": summary.get("period_end")},
        "forecast": forecast,
        "monthly": months,
        "best_months": ranked[:2],
        "weakest_month": ranked[-1] if ranked else None,
        "ml_price_prediction": ml_prediction,
    })


# ---------------------------------- listings ----------------------------------

@bp.post("/listings")
@roles_required("farmer")
def create_listing():
    d = request.get_json(silent=True) or {}
    farm = own_farm_or_404(d.get("farm_id")) if d.get("farm_id") else default_farm_for_user()
    if not farm:
        return error("Add a farm before listing produce", 404)
    crop = (d.get("crop") or farm.get("crop") or "").strip().lower()
    if len(crop) < 2:
        return error("Select the crop you are selling")
    quantity, err = _num(d.get("quantity"), "quantity")
    if err:
        return err
    price, err = _num(d.get("price_per_unit"), "price_per_unit")
    if err:
        return err
    unit = (d.get("unit") or "kg").lower()
    if unit not in UNITS:
        return error(f"unit must be one of: {', '.join(UNITS)}")
    quality = (d.get("quality_grade") or "").lower()
    if quality not in QUALITY:
        return error("quality_grade must be a, b or c")
    user = current_user()
    doc = {
        "farm_id": farm["_id"], "farmer_id": user["_id"], "crop": crop,
        "quantity": quantity, "unit": unit, "price_per_unit": price,
        "quality_grade": quality, "village": (d.get("village") or farm.get("village") or "").strip(),
        "description": (d.get("description") or "").strip()[:1000],
        "available_from": (d.get("available_from") or date.today().isoformat())[:10],
        "status": "active", "created_at": now(), "updated_at": now(),
    }
    doc["_id"] = get_db().listings.insert_one(doc).inserted_id
    audit(user, "listing.create", "listing", doc["_id"], {"crop": crop, "quantity": quantity, "unit": unit})
    return jsonify({"listing": serialize(_enrich([doc])[0])}), 201


@bp.get("/listings")
@jwt_required()
def list_listings():
    q = {}
    role = current_role()
    if request.args.get("mine") == "1":
        if role != "farmer":
            return error("Only farmers have listings", 403)
        q["farmer_id"] = to_oid(get_jwt_identity())
    status = request.args.get("status")
    if status in LISTING_STATUSES:
        q["status"] = status
    elif role == "buyer":
        q["status"] = "active"
    elif request.args.get("mine") != "1":
        q["status"] = "active"
    if request.args.get("crop"):
        q["crop"] = request.args["crop"].strip().lower()
    if request.args.get("village"):
        q["village"] = request.args["village"].strip()
    if request.args.get("max_price"):
        try:
            q["price_per_unit"] = {"$lte": float(request.args["max_price"])}
        except ValueError:
            return error("max_price must be a number")
    rows = list(get_db().listings.find(q).sort("created_at", -1).limit(200))
    return jsonify({"listings": serialize(_enrich(rows))})


@bp.get("/listings/<listing_id>")
@jwt_required()
def get_listing(listing_id):
    doc = get_db().listings.find_one({"_id": to_oid(listing_id)})
    if not doc:
        return error("Listing not found", 404)
    return jsonify({"listing": serialize(_enrich([doc])[0])})


@bp.patch("/listings/<listing_id>")
@roles_required("farmer")
def update_listing(listing_id):
    db = get_db()
    doc = db.listings.find_one({"_id": to_oid(listing_id), "farmer_id": to_oid(get_jwt_identity())})
    if not doc:
        return error("Listing not found", 404)
    d = request.get_json(silent=True) or {}
    upd = {"updated_at": now()}
    if "quantity" in d:
        q, err = _num(d.get("quantity"), "quantity", minimum=0)
        if err:
            return err
        upd["quantity"] = q
    if "price_per_unit" in d:
        p, err = _num(d.get("price_per_unit"), "price_per_unit")
        if err:
            return err
        upd["price_per_unit"] = p
    if "status" in d:
        status = (d.get("status") or "").lower()
        if status not in LISTING_STATUSES:
            return error(f"status must be one of: {', '.join(LISTING_STATUSES)}")
        upd["status"] = status
    if "description" in d:
        upd["description"] = (d.get("description") or "").strip()[:1000]
    db.listings.update_one({"_id": doc["_id"]}, {"$set": upd})
    doc.update(upd)
    return jsonify({"listing": serialize(_enrich([doc])[0])})


@bp.delete("/listings/<listing_id>")
@roles_required("farmer")
def delete_listing(listing_id):
    db = get_db()
    doc = db.listings.find_one({"_id": to_oid(listing_id), "farmer_id": to_oid(get_jwt_identity())})
    if not doc:
        return error("Listing not found", 404)
    if db.market_orders.count_documents({"listing_id": doc["_id"], "status": {"$in": ["pending", "accepted"]}}):
        return error("This listing has open orders; reject or fulfil them first", 409)
    db.listings.delete_one({"_id": doc["_id"]})
    audit(current_user(), "listing.delete", "listing", doc["_id"], {"crop": doc.get("crop")})
    return jsonify({"deleted": True})


# ----------------------------------- orders -----------------------------------

@bp.post("/listings/<listing_id>/orders")
@roles_required("buyer")
def create_order(listing_id):
    db = get_db()
    listing = db.listings.find_one({"_id": to_oid(listing_id)})
    if not listing:
        return error("Listing not found", 404)
    if listing.get("status") != "active" or listing.get("quantity", 0) <= 0:
        return error("This listing is no longer available", 409)
    d = request.get_json(silent=True) or {}
    quantity, err = _num(d.get("quantity"), "quantity")
    if err:
        return err
    if quantity > listing["quantity"]:
        return error(f"Only {listing['quantity']} {listing['unit']} available")
    user = current_user()
    if db.market_orders.find_one({"listing_id": listing["_id"], "buyer_id": user["_id"],
                                  "status": "pending"}):
        return error("You already have a pending order on this listing", 409)
    doc = {
        "listing_id": listing["_id"], "buyer_id": user["_id"], "farmer_id": listing["farmer_id"],
        "farm_id": listing["farm_id"], "crop": listing["crop"], "quantity": quantity,
        "unit": listing["unit"], "price_per_unit": listing["price_per_unit"],
        "total_amount": round(quantity * listing["price_per_unit"], 2),
        "message": (d.get("message") or "").strip()[:500],
        "status": "pending", "sale_id": None, "created_at": now(), "updated_at": now(),
    }
    doc["_id"] = db.market_orders.insert_one(doc).inserted_id
    audit(user, "order.create", "market_order", doc["_id"],
          {"listing": str(listing["_id"]), "total": doc["total_amount"]})
    return jsonify({"order": serialize(_enrich([doc])[0])}), 201


@bp.get("/orders")
@jwt_required()
def list_orders():
    q = {}
    role = current_role()
    if role == "buyer":
        q["buyer_id"] = to_oid(get_jwt_identity())
    elif role == "farmer":
        q["farmer_id"] = to_oid(get_jwt_identity())
    if request.args.get("status") in ORDER_STATUSES:
        q["status"] = request.args["status"]
    rows = list(get_db().market_orders.find(q).sort("created_at", -1).limit(200))
    return jsonify({"orders": serialize(_enrich(rows))})


@bp.patch("/orders/<order_id>")
@jwt_required()
def update_order(order_id):
    db = get_db()
    order = db.market_orders.find_one({"_id": to_oid(order_id)})
    if not order:
        return error("Order not found", 404)
    me = get_jwt_identity()
    role = current_role()
    is_farmer = str(order["farmer_id"]) == me
    is_buyer = str(order["buyer_id"]) == me
    if not (is_farmer or is_buyer or role == "admin"):
        return error("You cannot change this order", 403)
    status = (request.get_json(silent=True) or {}).get("status", "").lower()
    allowed = {"farmer": ("accepted", "rejected", "fulfilled"), "buyer": ("cancelled",)}
    if role != "admin" and status not in allowed["farmer" if is_farmer else "buyer"]:
        return error("That status change is not allowed", 403)
    if status not in ORDER_STATUSES:
        return error(f"status must be one of: {', '.join(ORDER_STATUSES)}")
    if order["status"] in ("fulfilled", "rejected", "cancelled"):
        return error(f"Order is already {order['status']}", 409)
    if status == "accepted" and order["status"] != "pending":
        return error("Only pending orders can be accepted", 409)
    if status == "fulfilled" and order["status"] not in ("pending", "accepted"):
        return error("Only pending or accepted orders can be fulfilled", 409)
    listing = db.listings.find_one({"_id": order["listing_id"]})
    if status in ("accepted", "fulfilled") and listing and order["quantity"] > listing.get("quantity", 0):
        return error("The listing no longer has enough quantity for this order; reject it and ask the buyer to re-order", 409)

    upd = {"status": status, "updated_at": now()}
    if status == "fulfilled":
        sale = {
            "farm_id": order["farm_id"], "farmer_id": order["farmer_id"],
            "crop": order["crop"], "quantity": order["quantity"],
            "unit": order["unit"], "unit_price": order["price_per_unit"],
            "total_amount": order["total_amount"], "transport_cost": 0,
            "buyer": (get_db().users.find_one(
                {"_id": order["buyer_id"]}) or {}).get("name", "Marketplace buyer"),
            "channel": "marketplace", "payment_status": "pending", "currency": "INR",
            "date": date.today().isoformat(), "created_at": now(),
        }
        sale["_id"] = db.sales.insert_one(sale).inserted_id
        upd["sale_id"] = sale["_id"]
        if listing:
            remaining = round(max(0.0, listing.get("quantity", 0) - order["quantity"]), 2)
            db.listings.update_one({"_id": listing["_id"]}, {"$set": {
                "quantity": remaining, "status": "sold" if remaining <= 0 else listing.get("status", "active"),
                "updated_at": now(),
            }})
        order["sale_id"] = sale["_id"]
    db.market_orders.update_one({"_id": order["_id"]}, {"$set": upd})
    order.update(upd)
    if status in ("accepted", "rejected", "fulfilled", "cancelled"):
        audit(current_user(), f"order.{status}", "market_order", order["_id"],
              {"total": order.get("total_amount")})
    return jsonify({"order": serialize(_enrich([order])[0])})


@bp.get("/summary")
@jwt_required()
def market_summary():
    db = get_db()
    role = current_role()
    if role == "buyer":
        me = to_oid(get_jwt_identity())
        pipeline = [{"$match": {"buyer_id": me, "status": {"$in": ["pending", "accepted", "fulfilled"]}}},
                    {"$group": {"_id": None, "value": {"$sum": "$total_amount"}, "count": {"$sum": 1}}}]
        agg = list(db.market_orders.aggregate(pipeline))
        return jsonify({"summary": {
            "active_orders": db.market_orders.count_documents({"buyer_id": me, "status": {"$in": ["pending", "accepted"]}}),
            "committed_value": round(agg[0]["value"], 2) if agg else 0,
            "orders": agg[0]["count"] if agg else 0,
            "listings_available": db.listings.count_documents({"status": "active"}),
        }})
    if role == "farmer":
        me = to_oid(get_jwt_identity())
        pending = list(db.market_orders.find({"farmer_id": me, "status": "pending"}))
        return jsonify({"summary": {
            "active_listings": db.listings.count_documents({"farmer_id": me, "status": "active"}),
            "pending_orders": len(pending),
            "pending_value": round(sum(o.get("total_amount", 0) for o in pending), 2),
            "fulfilled_orders": db.market_orders.count_documents({"farmer_id": me, "status": "fulfilled"}),
        }})
    return jsonify({"summary": {
        "active_listings": db.listings.count_documents({"status": "active"}),
        "pending_orders": db.market_orders.count_documents({"status": "pending"}),
        "gmv": round(sum(o.get("total_amount", 0) for o in db.market_orders.find({"status": "fulfilled"})), 2),
    }})
