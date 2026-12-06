"""MongoDB connection pool (PyMongo). Supports 'mongomock://' for demo runs.

mongomock keeps everything in memory, so a server restart used to wipe every farm and
soil reading (which is what produced "Farm not found" after a restart). When
MONGO_PERSIST=1 the demo database is snapshotted to a local file and reloaded on start.
"""
import atexit
import os
import pickle
import threading
import time

from pymongo import MongoClient, ASCENDING, DESCENDING
from config import Config

_client = None
_db = None

SNAPSHOT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".demo_db_snapshot.pkl")
SNAPSHOT_INTERVAL = 5.0
_snapshot_started = False


def get_db():
    global _client, _db
    if _db is not None:
        return _db
    if Config.MONGO_URI.startswith("mongomock"):
        import mongomock
        _client = mongomock.MongoClient()
        _db = _client[Config.MONGO_DB]
        _ensure_indexes(_db)
        if os.getenv("MONGO_PERSIST") == "1":
            restored = _restore_snapshot(_db)
            _start_snapshot_worker(_db)
            print(f"[DB] Using file-backed mongomock database (restored {restored} collection(s) from snapshot)")
        else:
            print("[DB] Using in-memory mongomock database (data is NOT persisted)")
        return _db
    else:
        _client = MongoClient(Config.MONGO_URI, maxPoolSize=50, serverSelectionTimeoutMS=5000)
        _client.admin.command("ping")  # fail fast if MongoDB is not running
        print(f"[DB] Connected to MongoDB at {Config.MONGO_URI}")
    _db = _client[Config.MONGO_DB]
    _ensure_indexes(_db)
    return _db


def _restore_snapshot(db):
    """Load the last saved demo database, if any. Returns how many collections were restored."""
    if not os.path.exists(SNAPSHOT_PATH):
        return 0
    try:
        with open(SNAPSHOT_PATH, "rb") as fh:
            data = pickle.load(fh)
    except Exception as exc:
        print(f"[DB] Could not read snapshot ({exc}); starting empty")
        return 0
    restored = 0
    for name, docs in (data or {}).items():
        if not docs:
            continue
        if db[name].count_documents({}) > 0:
            continue
        try:
            db[name].insert_many(docs)
            restored += 1
        except Exception as exc:
            print(f"[DB] Skipped snapshot collection {name}: {exc}")
    return restored


def _save_snapshot(db):
    try:
        data = {name: list(db[name].find()) for name in db.list_collection_names()}
        tmp = SNAPSHOT_PATH + ".tmp"
        with open(tmp, "wb") as fh:
            pickle.dump(data, fh)
        os.replace(tmp, SNAPSHOT_PATH)
    except Exception as exc:
        print(f"[DB] Snapshot failed: {exc}")


def _start_snapshot_worker(db):
    """Periodically write the in-memory database to disk so a restart keeps the data."""
    global _snapshot_started
    if _snapshot_started:
        return
    _snapshot_started = True

    def loop():
        while True:
            time.sleep(SNAPSHOT_INTERVAL)
            _save_snapshot(db)

    threading.Thread(target=loop, daemon=True, name="db-snapshot").start()
    atexit.register(lambda: _save_snapshot(db))


def _ensure_indexes(db):
    db.users.create_index([("email", ASCENDING)], unique=True)
    db.farms.create_index([("farmer_id", ASCENDING)])
    db.soil_entries.create_index([("farm_id", ASCENDING), ("created_at", DESCENDING)])
    db.alerts.create_index([("farm_id", ASCENDING), ("created_at", DESCENDING)])
    db.recommendations.create_index([("farm_id", ASCENDING), ("created_at", DESCENDING)])
    db.activities.create_index([("farm_id", ASCENDING), ("date", DESCENDING)])
    db.crop_events.create_index([("farm_id", ASCENDING), ("date", ASCENDING)])
    db.crop_cycles.create_index([("farm_id", ASCENDING), ("sowing_date", DESCENDING)])
    db.water_logs.create_index([("farm_id", ASCENDING), ("date", DESCENDING)])
    db.irrigation_plans.create_index([("farm_id", ASCENDING), ("created_at", DESCENDING)])
    db.health_checks.create_index([("farm_id", ASCENDING), ("created_at", DESCENDING)])
    db.reports.create_index([("farm_id", ASCENDING), ("created_at", DESCENDING)])
    db.plots.create_index([("farm_id", ASCENDING), ("farmer_id", ASCENDING)])
    db.tasks.create_index([("farm_id", ASCENDING), ("due_date", ASCENDING), ("status", ASCENDING)])
    db.expenses.create_index([("farm_id", ASCENDING), ("date", DESCENDING)])
    db.inventory.create_index([("farm_id", ASCENDING), ("name", ASCENDING)])
    db.harvest_records.create_index([("farm_id", ASCENDING), ("date", DESCENDING)])
    db.sales.create_index([("farm_id", ASCENDING), ("date", DESCENDING)])
    db.consultations.create_index([("farmer_id", ASCENDING), ("created_at", DESCENDING)])
    db.consultations.create_index([("status", ASCENDING), ("created_at", DESCENDING)])
    db.listings.create_index([("status", ASCENDING), ("crop", ASCENDING), ("created_at", DESCENDING)])
    db.listings.create_index([("farmer_id", ASCENDING)])
    db.market_orders.create_index([("buyer_id", ASCENDING), ("created_at", DESCENDING)])
    db.market_orders.create_index([("listing_id", ASCENDING), ("created_at", DESCENDING)])
    db.advisories.create_index([("active", ASCENDING), ("created_at", DESCENDING)])
    db.audit_logs.create_index([("created_at", DESCENDING)])
    db.audit_logs.create_index([("entity", ASCENDING), ("entity_id", ASCENDING)])
