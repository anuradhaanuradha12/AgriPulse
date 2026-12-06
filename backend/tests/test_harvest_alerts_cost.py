"""Coverage for the alert worker, plot boundary sketch, irrigation cost and harvest checklist."""
import os
import unittest
import uuid

os.environ.setdefault("MONGO_URI", "mongomock://")

from app import create_app, seed_admin  # noqa: E402
from db import get_db  # noqa: E402
from utils import to_oid, now  # noqa: E402


def _uid():
    return uuid.uuid4().hex[:10]


class NewFeatureTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config["TESTING"] = True
        seed_admin()

    def setUp(self):
        self.client = self.app.test_client()

    # ----------------------------- helpers -----------------------------

    def _farmer(self):
        email = f"farmer_{_uid()}@example.com"
        r = self.client.post("/api/auth/register", json={
            "name": "Test Farmer", "email": email, "password": "secret1", "village": "Nashik"})
        self.assertEqual(r.status_code, 201, r.get_json())
        body = r.get_json()
        h = {"Authorization": f"Bearer {body['token']}"}
        farm = self.client.post("/api/farms", headers=h, json={
            "name": "Test Field", "crop": "tomato", "area_acres": 2, "village": "Nashik"})
        self.assertEqual(farm.status_code, 201, farm.get_json())
        return h, farm.get_json()["farm"]["id"]

    def _locate(self, farm_id):
        get_db().farms.update_one({"_id": to_oid(farm_id)},
                                  {"$set": {"latitude": 13.43, "longitude": 77.73}})

    # --------------------------- alert worker ---------------------------

    def test_alert_preferences_roundtrip_and_clamping(self):
        h, farm_id = self._farmer()
        defaults = self.client.get(f"/api/alerts/{farm_id}/preferences", headers=h)
        self.assertEqual(defaults.status_code, 200, defaults.get_json())
        prefs = defaults.get_json()["preferences"]
        self.assertTrue(prefs["enabled"])
        self.assertEqual(set(prefs["categories"]), {"weather", "soil", "nutrient", "irrigation"})

        updated = self.client.put(f"/api/alerts/{farm_id}/preferences", headers=h, json={
            "enabled": False,
            "categories": {"weather": False},
            "thresholds": {"max_air_temp": 99, "min_moisture": 10},
        })
        self.assertEqual(updated.status_code, 200, updated.get_json())
        saved = updated.get_json()["preferences"]
        self.assertFalse(saved["enabled"])
        self.assertFalse(saved["categories"]["weather"])
        self.assertEqual(saved["thresholds"]["max_air_temp"], 55.0)  # clamped to the upper bound
        self.assertEqual(saved["thresholds"]["min_moisture"], 10.0)

        again = self.client.get(f"/api/alerts/{farm_id}/preferences", headers=h).get_json()["preferences"]
        self.assertEqual(again["thresholds"]["max_air_temp"], 55.0)

        other_h, _ = self._farmer()
        self.assertEqual(self.client.get(f"/api/alerts/{farm_id}/preferences", headers=other_h).status_code, 404)

    def test_refresh_requires_location_then_raises_weather_alerts(self):
        h, farm_id = self._farmer()
        missing = self.client.post(f"/api/alerts/{farm_id}/refresh", headers=h)
        self.assertEqual(missing.status_code, 400, missing.get_json())

        self._locate(farm_id)
        # Force a couple of thresholds open so the deterministic fallback forecast trips them.
        self.client.put(f"/api/alerts/{farm_id}/preferences", headers=h, json={
            "thresholds": {"max_air_temp": 20, "max_humidity": 40}})

        first = self.client.post(f"/api/alerts/{farm_id}/refresh", headers=h)
        self.assertEqual(first.status_code, 200, first.get_json())
        created = first.get_json()["new_alerts"]
        self.assertGreaterEqual(len(created), 1)
        self.assertTrue(all(a["source"] == "weather_worker" for a in created))

        second = self.client.post(f"/api/alerts/{farm_id}/refresh", headers=h).get_json()
        self.assertEqual(second["count"], 0)  # cooldown suppresses duplicates

        listed = self.client.get(f"/api/alerts/{farm_id}", headers=h).get_json()["alerts"]
        self.assertGreaterEqual(len(listed), 1)

    def test_alert_engine_freshness_handles_naive_timestamps(self):
        from datetime import datetime, timedelta, timezone
        from services.alert_engine import _is_fresh
        aware_now = datetime.now(timezone.utc)
        naive_now = aware_now.replace(tzinfo=None)  # what PyMongo returns without tz_aware
        self.assertTrue(_is_fresh(naive_now))
        self.assertTrue(_is_fresh(aware_now))
        self.assertFalse(_is_fresh(naive_now - timedelta(days=2)))
        self.assertFalse(_is_fresh(None))

    def test_disabled_alerts_skip_the_worker(self):
        h, farm_id = self._farmer()
        self._locate(farm_id)
        self.client.put(f"/api/alerts/{farm_id}/preferences", headers=h, json={
            "enabled": False, "thresholds": {"max_air_temp": 20, "max_humidity": 40}})
        from services.alert_engine import refresh_all_farms
        before = get_db().alerts.count_documents({"farm_id": to_oid(farm_id)})
        refresh_all_farms(get_db())
        after = get_db().alerts.count_documents({"farm_id": to_oid(farm_id)})
        self.assertEqual(before, after)

    # ---------------------------- plot boundary ----------------------------

    def test_plot_boundary_is_stored_with_area_share(self):
        h, farm_id = self._farmer()
        square = [[0, 0], [50, 0], [50, 50], [0, 50]]
        created = self.client.post(f"/api/plots/{farm_id}", headers=h, json={
            "name": "North block", "area_acres": 1.5, "boundary": square})
        self.assertEqual(created.status_code, 201, created.get_json())
        plot = created.get_json()["plot"]
        self.assertEqual(len(plot["boundary"]), 4)
        self.assertEqual(plot["boundary_area_pct"], 25.0)

        patched = self.client.patch(f"/api/plots/{farm_id}/{plot['id']}", headers=h, json={
            "boundary": [[10, 10], [20, 10], [20, 20]]})
        self.assertEqual(patched.status_code, 200, patched.get_json())
        self.assertEqual(patched.get_json()["plot"]["boundary_area_pct"], 0.5)

        too_few = self.client.post(f"/api/plots/{farm_id}", headers=h, json={
            "name": "Bad block", "area_acres": 1, "boundary": [[0, 0], [10, 10]]})
        self.assertEqual(too_few.status_code, 400)
        outside = self.client.post(f"/api/plots/{farm_id}", headers=h, json={
            "name": "Bad block", "area_acres": 1, "boundary": [[0, 0], [10, 10], [120, 10]]})
        self.assertEqual(outside.status_code, 400)
        not_list = self.client.post(f"/api/plots/{farm_id}", headers=h, json={
            "name": "Bad block", "area_acres": 1, "boundary": "polygon"})
        self.assertEqual(not_list.status_code, 400)

        cleared = self.client.patch(f"/api/plots/{farm_id}/{plot['id']}", headers=h, json={"boundary": None})
        self.assertEqual(cleared.status_code, 200)
        self.assertIsNone(cleared.get_json()["plot"]["boundary"])

    # --------------------------- irrigation cost ---------------------------

    def test_irrigation_cost_for_electric_diesel_and_solar(self):
        h, farm_id = self._farmer()
        electric = self.client.post("/api/irrigation/cost", headers=h, json={
            "farm_id": farm_id, "litres": 30000, "hours": 2, "pump_hp": 5,
            "energy_source": "electric", "tariff_per_kwh": 7})
        self.assertEqual(electric.status_code, 200, electric.get_json())
        body = electric.get_json()
        self.assertEqual(body["energy_kwh"], 7.46)
        self.assertEqual(body["total_cost"], 52.22)
        self.assertEqual(body["cost_per_1000_litres"], 1.74)

        diesel = self.client.post("/api/irrigation/cost", headers=h, json={
            "farm_id": farm_id, "litres": 30000, "hours": 2, "pump_hp": 5,
            "energy_source": "diesel", "diesel_price_per_litre": 92}).get_json()
        self.assertEqual(diesel["fuel_litres"], 2.2)
        self.assertEqual(diesel["total_cost"], 202.4)

        solar = self.client.post("/api/irrigation/cost", headers=h, json={
            "farm_id": farm_id, "litres": 30000, "energy_source": "solar"}).get_json()
        self.assertEqual(solar["total_cost"], 0)

        self.assertEqual(self.client.post("/api/irrigation/cost", headers=h,
                                          json={"litres": 0}).status_code, 400)
        self.assertEqual(self.client.post("/api/irrigation/cost", headers=h,
                                          json={"litres": 100, "energy_source": "coal"}).status_code, 400)
        other_h, other_farm = self._farmer()
        self.assertEqual(self.client.post("/api/irrigation/cost", headers=other_h,
                                          json={"farm_id": farm_id, "litres": 100}).status_code, 404)

    # --------------------------- harvest checklist ---------------------------

    def test_harvest_checklist_scores_a_mature_crop(self):
        h, farm_id = self._farmer()
        self._locate(farm_id)
        get_db().farms.update_one({"_id": to_oid(farm_id)}, {"$set": {
            "sowing_date": "2026-08-01", "latitude": 13.43, "longitude": 77.73}})
        get_db().soil_entries.insert_one({
            "farm_id": to_oid(farm_id), "soil_moisture": 55.0, "soil_ph": 6.8,
            "timestamp": now()})

        r = self.client.get(f"/api/growth/harvest-checklist/{farm_id}", headers=h)
        self.assertEqual(r.status_code, 200, r.get_json())
        body = r.get_json()
        self.assertEqual(body["total"], 7)
        self.assertEqual(len(body["checks"]), 7)
        self.assertGreaterEqual(body["score"], 0)
        self.assertLessEqual(body["score"], 100)
        self.assertTrue(0 <= body["ready_count"] <= body["total"])
        self.assertIn("verdict", body)
        keys = {c["key"] for c in body["checks"]}
        self.assertEqual(keys, {"calendar", "window", "stage", "weather", "moisture",
                                "irrigation", "labour"})
        self.assertTrue(all(c["status"] in ("ready", "attention", "pending") for c in body["checks"]))

    def test_harvest_checklist_without_sowing_is_blocked(self):
        h, farm_id = self._farmer()
        body = self.client.get(f"/api/growth/harvest-checklist/{farm_id}", headers=h).get_json()
        calendar = next(c for c in body["checks"] if c["key"] == "calendar")
        self.assertEqual(calendar["status"], "pending")
        self.assertLess(body["score"], 100)

        other_h, _ = self._farmer()
        self.assertEqual(self.client.get(f"/api/growth/harvest-checklist/{farm_id}",
                                         headers=other_h).status_code, 404)


if __name__ == "__main__":
    unittest.main()
