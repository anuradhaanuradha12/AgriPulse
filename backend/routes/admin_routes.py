import csv
import io
from datetime import datetime
from flask import Blueprint, request, jsonify, Response
from db import get_db
from utils import serialize, error, to_oid, now, admin_required
from routes.common import current_user
from services.audit import record as audit

bp = Blueprint("admin", __name__, url_prefix="/api/admin")


@bp.get("/stats")
@admin_required
def stats():
    db = get_db()
    farms = list(db.farms.find({}))
    users = {u["_id"]: u["name"] for u in db.users.find({"role": "farmer"}, {"name": 1})}
    soil_entries = db.soil_entries.estimated_document_count()

    # Health distribution across farms
    scores = []
    for f in farms:
        latest = db.soil_entries.find_one({"farm_id": f["_id"]}, sort=[("timestamp", -1)])
        if latest:
            ins = {}
            for k in ("nitrogen", "phosphorus", "potassium"):
                v = latest.get(k)
                ins[k] = None if v is None else ("low" if v < {"nitrogen": 40, "phosphorus": 28, "potassium": 100}[k] else "ok")
            scores.append(ins)
    low_nutrient_farms = sum(1 for s in scores if any(v == "low" for v in s.values()))

    points = []
    for f in farms:
        if f.get("latitude") is not None:
            points.append({"farm_id": str(f["_id"]), "farm_name": f.get("name"),
                           "farmer": users.get(f["farmer_id"], "?"),
                           "latitude": f["latitude"], "longitude": f["longitude"], "address": f.get("address"),
                           "texture": ((f.get("soil_profile") or {}).get("soil") or {}).get("texture"),
                           "soil_type": f.get("soil_type")})
    crops = {}
    for f in farms:
        if f.get("crop"):
            crops[f["crop"]] = crops.get(f["crop"], 0) + 1

    return jsonify({
        "total_farmers": len(users),
        "total_farms": len(farms),
        "soil_entries": soil_entries,
        "farms_with_location": len(points),
        "farms_with_low_nutrients": low_nutrient_farms,
        "unread_alerts": db.alerts.count_documents({"read": False}),
        "activities_logged": db.activities.estimated_document_count(),
        "health_checks": db.health_checks.estimated_document_count(),
        "water_logs": db.water_logs.estimated_document_count(),
        "crop_distribution": crops,
        "farm_locations": points,
    })


@bp.get("/farmers")
@admin_required
def farmers():
    db = get_db()
    out = []
    for u in db.users.find({"role": "farmer"}).sort("created_at", -1):
        farms = list(db.farms.find({"farmer_id": u["_id"]}))
        farm_ids = [f["_id"] for f in farms]
        u["farm_count"] = len(farms)
        u["soil_entries"] = db.soil_entries.count_documents({"farm_id": {"$in": farm_ids}})
        u["farms"] = [{"id": str(f["_id"]), "name": f["name"], "address": f.get("address"),
                       "crop": f.get("crop"),
                       "texture": ((f.get("soil_profile") or {}).get("soil") or {}).get("texture")} for f in farms]
        out.append(u)
    return jsonify({"farmers": serialize(out)})


@bp.delete("/farmers/<user_id>")
@admin_required
def delete_farmer(user_id):
    """Cascading delete: farmer -> farms -> all related data."""
    db = get_db()
    user = db.users.find_one({"_id": to_oid(user_id), "role": "farmer"})
    if not user:
        return error("Farmer not found", 404)
    farm_ids = [f["_id"] for f in db.farms.find({"farmer_id": user["_id"]}, {"_id": 1})]
    counts = {}
    for coll in ("soil_entries", "alerts", "recommendations", "activities", "crop_events",
                 "crop_cycles", "water_logs", "irrigation_plans", "health_checks", "reports",
                 "plots", "tasks", "expenses", "inventory", "harvest_records", "sales",
                 "consultations", "listings"):
        counts[coll] = db[coll].delete_many({"farm_id": {"$in": farm_ids}}).deleted_count
    counts["farms"] = db.farms.delete_many({"_id": {"$in": farm_ids}}).deleted_count
    db.users.delete_one({"_id": user["_id"]})
    audit(current_user(), "farmer.delete", "user", user["_id"], {"email": user.get("email"), "cascade": counts})
    return jsonify({"deleted": True, "cascade": counts})


# ---------------- Staff accounts (agronomist, buyer, government) ----------------
STAFF_ROLES = ("agronomist", "buyer", "government", "admin")


@bp.get("/users")
@admin_required
def list_staff():
    q = {"role": {"$in": STAFF_ROLES}}
    if request.args.get("role") in STAFF_ROLES:
        q["role"] = request.args["role"]
    users = list(get_db().users.find(q).sort("created_at", 1))
    return jsonify({"users": serialize(users)})


@bp.post("/users")
@admin_required
def create_staff():
    """Create an agronomist, buyer or government officer account."""
    from routes.auth_routes import create_user_with_farm
    from pymongo.errors import DuplicateKeyError

    d = request.get_json(silent=True) or {}
    name, email = (d.get("name") or "").strip(), (d.get("email") or "").strip().lower()
    password, role = d.get("password") or "", (d.get("role") or "").lower()
    if len(name) < 2:
        return error("Enter the person's full name")
    if "@" not in email or "." not in email.split("@")[-1]:
        return error("Enter a valid email address")
    if len(password) < 6:
        return error("Password must be at least 6 characters")
    if role not in STAFF_ROLES:
        return error(f"role must be one of: {', '.join(STAFF_ROLES)}")
    try:
        user = create_user_with_farm(get_db(), name, email, password, role,
                                     (d.get("language") or "en"),
                                     (d.get("phone") or "").strip(), (d.get("village") or "").strip())
    except DuplicateKeyError:
        return error("An account with this email already exists", 409)
    audit(current_user(), "staff.create", "user", user["_id"], {"email": email, "role": role})
    return jsonify({"user": serialize(user)}), 201


@bp.patch("/users/<user_id>")
@admin_required
def update_staff(user_id):
    db = get_db()
    user = db.users.find_one({"_id": to_oid(user_id), "role": {"$in": STAFF_ROLES}})
    if not user:
        return error("Staff account not found", 404)
    me = current_user()
    d = request.get_json(silent=True) or {}
    upd = {}
    if "name" in d:
        name = (d.get("name") or "").strip()
        if len(name) < 2:
            return error("Enter the person's full name")
        upd["name"] = name
    if "role" in d:
        role = (d.get("role") or "").lower()
        if role not in STAFF_ROLES:
            return error(f"role must be one of: {', '.join(STAFF_ROLES)}")
        if me and me["_id"] == user["_id"] and role != user["role"]:
            return error("You cannot change your own role", 403)
        upd["role"] = role
    if "active" in d:
        active = bool(d["active"])
        if me and me["_id"] == user["_id"] and not active:
            return error("You cannot disable your own account", 403)
        upd["active"] = active
    if upd:
        db.users.update_one({"_id": user["_id"]}, {"$set": upd})
        user.update(upd)
        audit(me, "staff.update", "user", user["_id"], {"fields": sorted(upd), "role": user["role"]})
    return jsonify({"user": serialize(user)})


@bp.delete("/users/<user_id>")
@admin_required
def delete_staff(user_id):
    db = get_db()
    user = db.users.find_one({"_id": to_oid(user_id), "role": {"$in": STAFF_ROLES}})
    if not user:
        return error("Staff account not found", 404)
    me = current_user()
    if me and me["_id"] == user["_id"]:
        return error("You cannot delete your own account", 403)
    db.users.delete_one({"_id": user["_id"]})
    audit(me, "staff.delete", "user", user["_id"], {"email": user.get("email"), "role": user.get("role")})
    return jsonify({"deleted": True})


# ---------------- Soil-entry history reports ----------------
def _report_query():
    q = {}
    if request.args.get("farm_id"):
        q["farm_id"] = to_oid(request.args["farm_id"])
    rng = {}
    for arg, op in (("from", "$gte"), ("to", "$lte")):
        if request.args.get(arg):
            try:
                rng[op] = datetime.fromisoformat(request.args[arg].replace("Z", "+00:00"))
            except ValueError:
                pass
    if rng:
        q["timestamp"] = rng
    return q


REPORT_COLUMNS = ["timestamp", "soil_moisture", "soil_temp", "soil_ph", "nitrogen", "phosphorus",
                  "potassium", "air_temp", "air_humidity", "rain_status", "notes"]


def _report_rows(limit):
    db = get_db()
    farms = {f["_id"]: f["name"] for f in db.farms.find({}, {"name": 1})}
    rows = list(db.soil_entries.find(_report_query()).sort("timestamp", -1).limit(limit))
    for r in rows:
        r["farm_name"] = farms.get(r.get("farm_id"), "-")
    return rows


@bp.get("/reports")
@admin_required
def reports():
    limit = min(int(request.args.get("limit", 200)), 5000)
    rows = _report_rows(limit)
    return jsonify({"rows": serialize(rows), "count": len(rows)})


@bp.get("/reports/export.csv")
@admin_required
def export_csv():
    rows = serialize(_report_rows(min(int(request.args.get("limit", 5000)), 50000)))
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=REPORT_COLUMNS, extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)
    return Response("\ufeff" + buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=krushiiq_soil_entries.csv"})


@bp.get("/reports/export.pdf")
@admin_required
def export_pdf():
    """Publication-grade PDF report of all soil entries."""
    from reportlab.lib.pagesizes import letter, landscape
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors

    rows = serialize(_report_rows(min(int(request.args.get("limit", 200)), 500)))
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(letter),
                            leftMargin=24, rightMargin=24, topMargin=24, bottomMargin=24)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle('TitleStyle', parent=styles['Heading1'], fontSize=16, leading=20,
                                 textColor=colors.HexColor('#1b4332'))
    subtitle_style = ParagraphStyle('SubStyle', parent=styles['Normal'], fontSize=9, leading=12,
                                    textColor=colors.HexColor('#555555'))
    cell_style = ParagraphStyle('CellStyle', parent=styles['Normal'], fontSize=7.5, leading=9)
    header_cell_style = ParagraphStyle('HeaderCellStyle', parent=styles['Normal'], fontSize=8, leading=10,
                                       textColor=colors.white, fontName='Helvetica-Bold')

    elements = [
        Paragraph("KRUSHIIQ NOVA — SOIL DATA REPORT", title_style),
        Paragraph(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S UTC')} | "
                  f"Total Entries: {len(rows)} | Cooperative Management System", subtitle_style),
        Spacer(1, 12),
    ]

    headers = ["Time", "Farm", "Moist %", "Soil °C", "pH", "N", "P", "K", "Air °C", "Hum %", "Rain", "Notes"]
    table_data = [[Paragraph(h, header_cell_style) for h in headers]]
    for r in rows:
        ts = str(r.get("timestamp", ""))
        if "T" in ts:
            ts = ts.replace("T", " ")[:19]
        row_vals = [ts, str(r.get("farm_name", "-"))[:18], f"{r.get('soil_moisture', '-')}",
                    f"{r.get('soil_temp', '-')}", f"{r.get('soil_ph', '-')}", f"{r.get('nitrogen', '-')}",
                    f"{r.get('phosphorus', '-')}", f"{r.get('potassium', '-')}", f"{r.get('air_temp', '-')}",
                    f"{r.get('air_humidity', '-')}", str(r.get("rain_status", "-")),
                    str(r.get("notes", ""))[:30]]
        table_data.append([Paragraph(str(v), cell_style) for v in row_vals])

    t = Table(table_data, colWidths=[85, 90, 45, 45, 35, 35, 35, 35, 45, 45, 45, 130], repeatRows=1)
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2d6a4f')),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.HexColor('#ffffff'), colors.HexColor('#f8f9fa')]),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#dee2e6')),
    ]))
    elements.append(t)
    doc.build(elements)
    buf.seek(0)
    return Response(buf.getvalue(), mimetype="application/pdf",
                    headers={"Content-Disposition": "attachment; filename=krushiiq_soil_report.pdf"})
