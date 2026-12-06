"""Optional demo data: farmers, farms, soil, plots, tasks, activities, expenses,
inventory, harvest, sales, marketplace listings/orders, consultations, advisories.

Run directly with the server STOPPED:  python seed_demo.py
Or POST to /api/admin/seed-demo while the server is running (works with in-memory
mongomock too, because it runs inside the live server process). Idempotent per farmer.
"""
import random
from datetime import date, datetime, timedelta


def _ts(days_ago, hour=9):
    return datetime.combine(date.today() - timedelta(days=days_ago), datetime.min.time()) + timedelta(hours=hour)


def _iso(days_ago):
    return (date.today() - timedelta(days=days_ago)).isoformat()


DEMO = [
    ("Ramesh Gowda", "ramesh@demo.farm", "kn", 13.4355, 77.7315, "Chikkaballapur, Karnataka, India",
     "Clay Loam", "ragi", 45),
    ("Lakshmi Reddy", "lakshmi@demo.farm", "te", 14.4426, 79.9865, "Nellore, Andhra Pradesh, India",
     "Sandy Clay Loam", "rice", 60),
    ("Suresh Patil", "suresh@demo.farm", "mr", 18.5204, 73.8567, "Pune, Maharashtra, India",
     "Clay", "sugarcane", 100),
]

PRICES = {"ragi": 32, "rice": 24, "sugarcane": 3.4}
YIELD = {"ragi": 1800, "rice": 2400, "sugarcane": 9000}


def _seed_ops(db, user, farm, crop, texture, rng, days_ago):
    fid, uid, now = farm["_id"], user["_id"], datetime.utcnow()
    village = (farm.get("village") or farm.get("address", "").split(",")[0])
    plots = []
    for name, area, pts in (
        ("North block", 2.5, [[8, 12], [72, 8], [80, 60], [14, 68]]),
        ("Borewell block", 1.6, [[20, 20], [65, 25], [60, 75], [25, 70]]),
        ("Hill slope", 0.9, [[30, 10], [70, 18], [66, 55], [34, 48]]),
    ):
        pct = round(abs(sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
                            for i in range(len(pts)))) / 200, 1)
        plot = {"farm_id": fid, "farmer_id": uid, "name": name, "area_acres": area,
                "soil_type": texture, "current_crop": crop, "previous_crop": "maize" if crop != "maize" else "ragi",
                "notes": "Demo plot", "boundary": pts, "boundary_area_pct": pct, "created_at": now}
        plot["_id"] = db.plots.insert_one(plot).inserted_id
        plots.append(plot)

    db.tasks.insert_many([
        {"farm_id": fid, "farmer_id": uid, "plot_id": plots[0]["_id"], "title": f"Sow {crop} in north block",
         "category": "sowing", "due_date": _iso(days_ago), "status": "done",
         "notes": "Seed rate as per package of practice", "completed_at": now, "created_at": now},
        {"farm_id": fid, "farmer_id": uid, "plot_id": plots[0]["_id"], "title": "Top dress urea (25 kg/acre)",
         "category": "fertilizer", "due_date": _iso(-2), "status": "open", "notes": "", "completed_at": None, "created_at": now},
        {"farm_id": fid, "farmer_id": uid, "plot_id": plots[1]["_id"], "title": "Scout for stem borer damage",
         "category": "scouting", "due_date": _iso(-1), "status": "open", "notes": "Check 10 random plants", "completed_at": None, "created_at": now},
        {"farm_id": fid, "farmer_id": uid, "plot_id": plots[1]["_id"], "title": "Irrigate borewell block",
         "category": "irrigation", "due_date": _iso(-3), "status": "open", "notes": "2 hours, alternate furrow", "completed_at": None, "created_at": now},
        {"farm_id": fid, "farmer_id": uid, "plot_id": None, "title": "Book harvest labour",
         "category": "harvest", "due_date": _iso(-12), "status": "open", "notes": "8 workers", "completed_at": None, "created_at": now},
    ])

    acts = [("sowing", 0, {"crop": crop, "method": "line sowing"}, 1200),
            ("irrigation", 2, {"hours": 2, "source": "borewell"}, 380),
            ("fertilizer", 6, {"product": "urea", "dose": "25 kg/acre"}, 900),
            ("pesticide", 10, {"product": "neem oil", "dose": "3 ml/litre"}, 620),
            ("irrigation", 14, {"hours": 3, "source": "canal"}, 450),
            ("other", 18, {"note": "Weeding with 4 labourers"}, 800)]
    for atype, back, details, cost in acts:
        db.activities.insert_one({"farm_id": fid, "type": atype, "date": _iso(back), "details": details,
                                  "cost": cost, "notes": "Demo activity", "created_at": _ts(back)})

    for cat, amount, back, note in (("seed", 2400, days_ago, "Certified seed - 20 kg"),
                                    ("fertilizer", 3100, 8, "DAP + urea"),
                                    ("labour", 4200, 4, "Sowing and weeding"),
                                    ("water", 900, 2, "Borewell electricity"),
                                    ("equipment", 1500, 20, "Sprayer repair"),
                                    ("transport", 700, 1, "Produce to mandi")):
        db.expenses.insert_one({"farm_id": fid, "farmer_id": uid, "category": cat, "amount": amount,
                                "currency": "INR", "date": _iso(back), "notes": note, "created_at": _ts(back, 11)})

    for name, cat, qty, unit, reorder, exp, supplier in (
            ("Urea", "fertilizer", 18, "kg", 50, None, "KRIBHCO"),
            ("DAP", "fertilizer", 75, "kg", 40, None, "IFFCO"),
            ("Neem oil", "pesticide", 4, "litre", 2, _iso(-120), "Green Care"),
            ("Knapsack sprayer", "equipment", 1, "piece", 1, None, "Local dealer")):
        db.inventory.insert_one({"farm_id": fid, "farmer_id": uid, "name": name, "category": cat,
                                 "quantity": qty, "unit": unit, "reorder_level": reorder,
                                 "expiry_date": exp, "supplier": supplier, "created_at": now})

    qty = YIELD[crop]
    db.harvest_records.insert_one({"farm_id": fid, "farmer_id": uid, "plot_id": plots[0]["_id"], "crop": crop,
                                   "date": _iso(6), "quantity": qty, "unit": "kg", "grade": "A",
                                   "losses": 60, "notes": "Demo harvest", "created_at": _ts(6)})
    db.sales.insert_one({"farm_id": fid, "farmer_id": uid, "buyer": "Sri Balaji Traders", "crop": crop,
                         "date": _iso(4), "quantity": qty * 0.6, "unit": "kg", "unit_price": PRICES[crop],
                         "total_amount": round(qty * 0.6 * PRICES[crop], 2), "transport_cost": 700,
                         "currency": "INR", "payment_status": "paid", "notes": "Demo sale", "created_at": _ts(4)})
    db.sales.insert_one({"farm_id": fid, "farmer_id": uid, "buyer": "Namma Mandi Cooperative", "crop": crop,
                         "date": _iso(1), "quantity": qty * 0.25, "unit": "kg", "unit_price": PRICES[crop] + 2,
                         "total_amount": round(qty * 0.25 * (PRICES[crop] + 2), 2), "transport_cost": 0,
                         "currency": "INR", "payment_status": "pending", "notes": "Payment due in 7 days",
                         "created_at": _ts(1)})

    listing = {"farm_id": fid, "farmer_id": uid, "crop": crop, "quantity": round(qty * 0.15), "unit": "kg",
               "price_per_unit": PRICES[crop], "quality_grade": "a", "village": village,
               "description": "Freshly harvested, cleaned and graded. Pickup from farm.",
               "available_from": _iso(0), "status": "active", "created_at": now, "updated_at": now}
    listing["_id"] = db.listings.insert_one(listing).inserted_id
    return listing


def _seed_threads(db, user, farm, crop, agronomist):
    fid, uid, now = farm["_id"], user["_id"], datetime.utcnow()
    answered = {"farm_id": fid, "farmer_id": uid, "crop": crop,
                "subject": "Yellowing leaves in patches after last rain",
                "description": "Lower leaves of my crop are turning yellow in patches. Soil looks wet. Should I spray anything?",
                "urgency": "normal", "status": "answered", "replies": [], "created_at": _ts(3),
                "updated_at": _ts(2), "resolved_at": None}
    if agronomist:
        answered["assigned_to"] = agronomist["_id"]
        answered["assigned_name"] = agronomist["name"]
        answered["replies"] = [{"author_id": agronomist["_id"], "author_name": agronomist["name"],
                                "author_role": "agronomist", "created_at": _ts(2),
                                "body": "Likely nitrogen leaching after the rain. Wait for the field to drain, then top dress 25 kg urea per acre. Avoid spraying until leaves dry."}]
    db.consultations.insert_one(answered)
    db.consultations.insert_one({"farm_id": fid, "farmer_id": uid, "crop": crop,
                                 "subject": "Best time to start harvest?",
                                 "description": "The crop is 85 days old and grains are hardening. When should I start harvesting to avoid shattering?",
                                 "urgency": "high", "status": "open", "assigned_to": None, "assigned_name": None,
                                 "replies": [], "created_at": _ts(1), "updated_at": _ts(1), "resolved_at": None})


def _seed_advisories(db, govt, rng):
    if db.advisories.count_documents({}) > 0 or not govt:
        return
    db.advisories.insert_many([
        {"title": "Ragi blast advisory - Chikkaballapur",
         "body": "Recent humid nights favour blast. Scout fields this week and apply tricyclazole 75 WP at 0.6 g/litre if lesions appear on 5% of leaves.",
         "crop": "ragi", "region": "Chikkaballapur", "severity": "watch", "active": True,
         "expires_on": _iso(-12), "author_id": govt["_id"], "author_name": govt["name"],
         "author_role": govt["role"], "created_at": _ts(2)},
        {"title": "Limited canal water rotation this fortnight",
         "body": "Canal rotation will be reduced to one turn per week for the next two weeks. Plan irrigation for the borewell blocks accordingly.",
         "crop": "all", "region": "all", "severity": "info", "active": True,
         "expires_on": _iso(-14), "author_id": govt["_id"], "author_name": govt["name"],
         "author_role": govt["role"], "created_at": _ts(5)},
    ])


def seed_demo_data(db):
    """Idempotently create demo farmers with data in every section."""
    from routes.auth_routes import create_user_with_farm

    staff = {u.get("role"): u for u in db.users.find({"role": {"$in": ["agronomist", "buyer", "government", "admin"]}})}
    agronomist = staff.get("agronomist") or staff.get("admin")
    govt = staff.get("government") or staff.get("admin")
    buyer = staff.get("buyer")

    created = []
    for name, email, lang, lat, lon, addr, texture, crop, days_ago in DEMO:
        if db.users.find_one({"email": email}):
            continue
        user = create_user_with_farm(db, name, email, "farmer123", "farmer", lang, "", addr.split(",")[0])
        created.append(email)
        farm = db.farms.find_one({"farmer_id": user["_id"]})
        sowing = date.today() - timedelta(days=days_ago)
        db.farms.update_one({"_id": farm["_id"]}, {"$set": {
            "latitude": lat, "longitude": lon, "address": addr, "crop": crop,
            "sowing_date": sowing.isoformat(),
            "soil_profile": {"latitude": lat, "longitude": lon, "location": {"display_name": addr},
                             "soil": {"texture": texture, "clay": 30, "sand": 40, "silt": 30, "ph": 6.5,
                                      "organic_carbon": 10, "bulk_density": 1.4, "nitrogen": 1.0,
                                      "source": "demo seed", "fallback": True}}}})
        rng = random.Random(42)
        for i in range(days_ago // 5 + 1):
            ts = _ts(days_ago - i * 5)
            db.soil_entries.insert_one({
                "farm_id": farm["_id"], "crop": crop,
                "soil_moisture": round(rng.uniform(38, 68), 1), "soil_temp": round(rng.uniform(22, 29), 1),
                "soil_ph": round(rng.uniform(6.0, 7.0), 2),
                "nitrogen": round(rng.uniform(35, 80), 0), "phosphorus": round(rng.uniform(25, 55), 0),
                "potassium": round(rng.uniform(95, 160), 0),
                "air_temp": round(rng.uniform(24, 33), 1), "air_humidity": round(rng.uniform(45, 80), 0),
                "rain_status": "clear", "notes": "", "timestamp": ts})
        # a poor latest reading so the Alerts page has soil warnings to show
        db.soil_entries.insert_one({
            "farm_id": farm["_id"], "crop": crop, "soil_moisture": 22.0, "soil_temp": 27.5,
            "soil_ph": 5.1, "nitrogen": 28, "phosphorus": 9, "potassium": 45,
            "air_temp": 31.0, "air_humidity": 72, "rain_status": "clear", "notes": "demo stress reading",
            "timestamp": _ts(1, 18)})
        db.crop_cycles.insert_one({"farm_id": farm["_id"], "crop": crop, "sowing_date": sowing.isoformat(),
                                   "status": "active", "created_at": _ts(days_ago)})
        for w in range(4):
            db.water_logs.insert_one({"farm_id": farm["_id"], "date": _iso(7 * w),
                                      "litres": round(rng.uniform(3000, 8000), 0), "source": "borewell",
                                      "notes": "weekly irrigation", "created_at": _ts(7 * w)})
        listing = _seed_ops(db, user, farm, crop, texture, rng, days_ago)
        _seed_threads(db, user, farm, crop, agronomist)
        if buyer:
            db.market_orders.insert_one({
                "listing_id": listing["_id"], "buyer_id": buyer["_id"], "farmer_id": user["_id"],
                "farm_id": farm["_id"], "crop": crop, "quantity": 100, "unit": "kg",
                "price_per_unit": PRICES[crop],
                "total_amount": round(100 * PRICES[crop], 2),
                "message": "Need delivery to Bengaluru mandi next week.",
                "status": "pending", "sale_id": None,
                "created_at": _ts(1, 12), "updated_at": _ts(1, 12)})
        print(f"Created {email} / farmer123")

    _seed_advisories(db, govt, random.Random(7))
    try:
        from services.alert_engine import refresh_all_farms
        refresh_all_farms(db)
    except Exception as exc:  # demo data is still useful without alerts
        print(f"Alert refresh skipped: {exc}")
    print("Demo data ready.")
    return created


if __name__ == "__main__":
    from db import get_db
    from app import seed_admin
    seed_admin()
    seed_demo_data(get_db())
