"""
KrushiIQ Nova API server (Flask + Flask-SocketIO) - software-only edition.
Run:  python app.py
"""
from flask import Flask, jsonify, request
from flask_cors import CORS
from flask_jwt_extended import decode_token
from flask_socketio import join_room, emit

from config import Config
from db import get_db
from extensions import bcrypt, jwt, socketio
from utils import to_oid
from ml.predictor import warm_up
from routes import (auth_routes, farm_routes, soil_routes, crop_routes, irrigation_routes,
                    crop_health_routes, growth_routes, activity_routes, report_routes,
                    alert_routes, ai_routes, admin_routes, weather_routes, ml_routes,
                    seed_routes, plot_routes, task_routes, farm_ops_routes,
                    consultation_routes, market_routes, advisory_routes, government_routes,
                    farming_routes)


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    app.config["MAX_CONTENT_LENGTH"] = Config.MAX_UPLOAD_BYTES
    CORS(app, resources={r"/api/*": {"origins": Config.CORS_ORIGINS + ["*"]}},
         expose_headers=["Content-Disposition"])
    bcrypt.init_app(app)
    jwt.init_app(app)
    socketio.init_app(app, cors_allowed_origins="*", async_mode="threading")

    for bp in (auth_routes.bp, farm_routes.bp, soil_routes.bp, crop_routes.bp, irrigation_routes.bp,
               crop_health_routes.bp, growth_routes.bp, activity_routes.bp, report_routes.bp,
               alert_routes.bp, ai_routes.bp, admin_routes.bp, weather_routes.bp, ml_routes.bp,
        seed_routes.bp, plot_routes.bp, task_routes.bp, farm_ops_routes.bp,
               consultation_routes.bp, market_routes.bp, advisory_routes.bp, government_routes.bp,
               farming_routes.bp):
        app.register_blueprint(bp)

    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok", "service": "KrushiIQ Nova", "version": "3.0",
                        "mode": "software-only", "gemini": bool(Config.GEMINI_API_KEY)})

    @jwt.unauthorized_loader
    def _missing(reason):
        return jsonify({"error": "Please sign in to continue"}), 401

    @jwt.expired_token_loader
    def _expired(h, p):
        return jsonify({"error": "Your session expired. Sign in again."}), 401

    @jwt.invalid_token_loader
    def _invalid(reason):
        return jsonify({"error": "Invalid session token"}), 401

    @app.errorhandler(404)
    def _404(e):
        return jsonify({"error": f"Not found: {request.path}"}), 404

    @app.errorhandler(413)
    def _413(e):
        return jsonify({"error": "Upload too large (max 8 MB)"}), 413

    @app.errorhandler(500)
    def _500(e):
        return jsonify({"error": "Internal server error"}), 500

    register_socket_handlers()
    return app


def _claims_from(token):
    try:
        return decode_token(token)
    except Exception:
        return None


def register_socket_handlers():
    @socketio.on("subscribe")
    def on_subscribe(data):
        """Client joins its farm room so it receives soil_{farm_id} and alerts_{farm_id} events."""
        claims = _claims_from((data or {}).get("token"))
        if not claims:
            emit("subscribe_error", {"error": "Invalid token"})
            return
        if claims.get("role") == "admin":
            join_room("admins")
        farm_id = (data or {}).get("farm_id")
        if farm_id:
            farm = get_db().farms.find_one({"_id": to_oid(farm_id)})
            if farm and (claims.get("role") == "admin" or str(farm["farmer_id"]) == claims["sub"]):
                join_room(farm_room(farm_id))
                emit("subscribed", {"farm_id": farm_id})
                return
            emit("subscribe_error", {"error": "Farm access denied"})

    @socketio.on("soil_entry")
    def on_soil_entry(data):
        """Real-time manual soil entry pushed from another device/session."""
        claims = _claims_from((data or {}).get("token"))
        if not claims:
            emit("soil_error", {"error": "Invalid token"})
            return
        farm_id = (data or {}).get("farm_id")
        farm = get_db().farms.find_one({"_id": to_oid(farm_id)}) if farm_id else None
        if not farm or (claims.get("role") != "admin" and str(farm["farmer_id"]) != claims["sub"]):
            emit("soil_error", {"error": "Farm access denied"})
            return
        from services.soil_analysis import clean_entry, process_soil_entry
        rec, errors = clean_entry(data)
        if errors:
            emit("soil_error", {"error": "; ".join(errors)})
            return
        process_soil_entry(get_db(), farm, rec)


def farm_room(farm_id):
    return f"farm_{farm_id}"


DEMO_STAFF = (
    ("Dr. Asha Rao", "agronomist@agripulse.local", "agronomist"),
    ("Ravi Trader", "buyer@agripulse.local", "buyer"),
    ("District Agriculture Office", "government@agripulse.local", "government"),
)


def seed_admin():
    db = get_db()
    if not db.users.find_one({"role": "admin"}):
        from routes.auth_routes import create_user_with_farm
        create_user_with_farm(db, Config.ADMIN_NAME, Config.ADMIN_EMAIL.lower(), Config.ADMIN_PASSWORD, role="admin")
        print(f"[SEED] Admin created -> {Config.ADMIN_EMAIL} / {Config.ADMIN_PASSWORD}")
    seed_staff()


def seed_staff():
    """Idempotently create one demo account per new role."""
    from routes.auth_routes import create_user_with_farm
    db = get_db()
    for name, email, role in DEMO_STAFF:
        if not db.users.find_one({"email": email}):
            create_user_with_farm(db, name, email, "Staff@123", role=role)
            print(f"[SEED] {role.title()} created -> {email} / Staff@123")


app = create_app()

if __name__ == "__main__":
    import os
    from config import Config
    from dotenv import load_dotenv as _load_dotenv
    _load_dotenv()
    # Keep the demo database across restarts so farms and soil readings survive a reboot.
    os.environ.setdefault("MONGO_PERSIST", "1")
    get_db()
    seed_admin()
    warm_up()
    from services.alert_engine import start_worker
    start_worker()
    print(f"[KrushiIQ Nova] API server on http://localhost:{Config.PORT}")
    socketio.run(app, host="0.0.0.0", port=Config.PORT, debug=False, allow_unsafe_werkzeug=True)
