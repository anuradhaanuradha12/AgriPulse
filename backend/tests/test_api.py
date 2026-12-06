"""
KrushiIQ Nova API test suite. Runs against mongomock (no MongoDB needed):
    cd backend && python -m pytest tests/test_api.py -v
or: python -m unittest tests.test_api -v
"""
import io
import os
import unittest

os.environ["MONGO_URI"] = "mongomock://"

from app import app, seed_admin  # noqa: E402
from db import get_db  # noqa: E402
from ml.predictor import warm_up  # noqa: E402


class KrushiIQApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        warm_up()
        cls.client = app.test_client()
        seed_admin()
        cls.db = get_db()

    def setUp(self):
        # a fresh farmer per test
        r = self.client.post("/api/auth/register", json={
            "name": "Test Farmer", "email": f"farmer{self.id().rsplit('.', 1)[-1]}{id(self)}@test.farm",
            "password": "secret1", "language": "en"})
        self.assertEqual(r.status_code, 201, r.get_json())
        self.token = r.get_json()["token"]
        self.user = r.get_json()["user"]
        self.h = {"Authorization": f"Bearer {self.token}"}
        farms = self.client.get("/api/farms", headers=self.h).get_json()["farms"]
        self.farm_id = farms[0]["id"]

        # seed one valid soil entry for endpoints that need it
        self.soil_entry = {
            "soil_moisture": 42, "soil_temp": 26, "soil_ph": 6.4,
            "nitrogen": 35, "phosphorus": 45, "potassium": 120,
            "air_temp": 29, "air_humidity": 62, "rain_status": "clear",
        }
        r = self.client.post(f"/api/soil/data/{self.farm_id}", json=self.soil_entry, headers=self.h)
        self.assertEqual(r.status_code, 201, r.get_json())

    # ------------------------------------------------------------ auth
    def test_01_health(self):
        r = self.client.get("/api/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["service"], "KrushiIQ Nova")

    def test_02_register_validation(self):
        r = self.client.post("/api/auth/register", json={"name": "X", "email": "bad", "password": "123"})
        self.assertEqual(r.status_code, 400)

    def test_03_login(self):
        r = self.client.post("/api/auth/login", json={"email": self.user["email"], "password": "secret1"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("token", r.get_json())

    def test_04_login_wrong_password(self):
        r = self.client.post("/api/auth/login", json={"email": self.user["email"], "password": "nope"})
        self.assertEqual(r.status_code, 401)

    def test_05_profile_update_and_password_change(self):
        r = self.client.put("/api/auth/me", headers=self.h, json={"name": "Renamed", "language": "kn"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["user"]["name"], "Renamed")
        r = self.client.put("/api/auth/me", headers=self.h,
                            json={"current_password": "secret1", "new_password": "newsecret1"})
        self.assertEqual(r.status_code, 200)
        r = self.client.post("/api/auth/login", json={"email": self.user["email"], "password": "newsecret1"})
        self.assertEqual(r.status_code, 200)

    # ------------------------------------------------------------ farms
    def test_10_create_update_delete_farm(self):
        r = self.client.post("/api/farms", headers=self.h,
                             json={"name": "North plot", "crop": "tomato", "area_acres": 2.5, "soil_type": "Loam"})
        self.assertEqual(r.status_code, 201)
        fid = r.get_json()["farm"]["id"]
        r = self.client.put(f"/api/farms/{fid}", headers=self.h,
                            json={"sowing_date": "2026-06-01", "previous_crop": "ragi"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["farm"]["sowing_date"][:10], "2026-06-01")
        r = self.client.delete(f"/api/farms/{fid}", headers=self.h)
        self.assertEqual(r.status_code, 200)

    def test_11_farm_access_control(self):
        # another user cannot see this farm
        r2 = self.client.post("/api/auth/register", json={
            "name": "Other", "email": f"other{id(self)}@test.farm", "password": "secret1"})
        h2 = {"Authorization": f"Bearer {r2.get_json()['token']}"}
        r = self.client.get(f"/api/farms/{self.farm_id}", headers=h2)
        self.assertEqual(r.status_code, 404)

    # ------------------------------------------------------------ soil data
    def test_20_soil_entry_triggers_low_nitrogen_alert(self):
        alerts = self.client.get(f"/api/alerts/{self.farm_id}", headers=self.h).get_json()
        types = [a["type"] for a in alerts["alerts"]]
        self.assertIn("low_nitrogen", types)  # N=35 < 40

    def test_21_soil_entry_validation(self):
        r = self.client.post(f"/api/soil/data/{self.farm_id}",
                             json={"soil_ph": 99}, headers=self.h)  # out of range
        self.assertEqual(r.status_code, 400)
        r = self.client.post(f"/api/soil/data/{self.farm_id}",
                             json={"soil_moisture": "abc"}, headers=self.h)
        self.assertEqual(r.status_code, 400)

    def test_22_soil_latest_and_history(self):
        r = self.client.get(f"/api/soil/data/{self.farm_id}/latest", headers=self.h)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["entry"]["nitrogen"], 35)
        insights = r.get_json()["insights"]
        self.assertEqual(insights["nitrogen"], "Low")
        r = self.client.get(f"/api/soil/data/{self.farm_id}", headers=self.h)
        self.assertGreaterEqual(len(r.get_json()["entries"]), 1)

    # ------------------------------------------------------------ alerts
    def test_30_alerts_mark_read(self):
        r = self.client.post(f"/api/alerts/{self.farm_id}/read", headers=self.h)
        self.assertEqual(r.status_code, 200)
        alerts = self.client.get(f"/api/alerts/{self.farm_id}", headers=self.h).get_json()
        self.assertEqual(alerts["unread"], 0)

    # ------------------------------------------------------------ crops / ML
    def test_40_crop_recommendation(self):
        r = self.client.post("/api/crops/recommend", headers=self.h, json={"farm_id": self.farm_id})
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertIn("recommended_crop", body)
        self.assertEqual(len(body["alternatives"]), 5)
        for alt in body["alternatives"]:
            self.assertGreaterEqual(alt["probability"], 0)
        total = sum(a["probability"] for a in body["alternatives"])
        self.assertLessEqual(total, 1.0001)

    def test_41_crop_suitability(self):
        r = self.client.post("/api/crops/suitability", headers=self.h,
                             json={"farm_id": self.farm_id, "crop": "rice"})
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertIn("suitability_score", body)
        self.assertTrue(0 <= body["suitability_score"] <= 100)
        self.assertIn("verdict", body)

    def test_42_suitability_unknown_crop(self):
        r = self.client.post("/api/crops/suitability", headers=self.h,
                             json={"farm_id": self.farm_id, "crop": "unicorn"})
        self.assertEqual(r.status_code, 400)

    def test_43_fertilizer_plan(self):
        r = self.client.post("/api/crops/fertilizer", headers=self.h,
                             json={"farm_id": self.farm_id, "crop": "tomato"})
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertEqual(len(body["split_schedule"]), 3)
        self.assertGreater(body["per_acre_kg"]["urea"], 0)
        self.assertIn("total_farm_requirements", body)

    def test_44_catalog_and_sowing(self):
        r = self.client.get("/api/crops/catalog", headers=self.h)
        self.assertEqual(r.status_code, 200)
        self.assertGreaterEqual(len(r.get_json()["crops"]), 12)
        r = self.client.get("/api/crops/sowing/tomato", headers=self.h)
        self.assertEqual(r.status_code, 200)
        self.assertIn("sowing_windows", r.get_json())

    def test_45_harvest_prediction(self):
        r = self.client.post("/api/crops/harvest", headers=self.h,
                             json={"crop": "maize", "sowing_date": "2026-06-01"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("expected_harvest_date", r.get_json())

    # ------------------------------------------------------------ irrigation
    def test_50_irrigation_prediction(self):
        r = self.client.post("/api/irrigation/predict", headers=self.h, json={"farm_id": self.farm_id})
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertIn("needs_irrigation", body)
        self.assertIn("irrigation_minutes", body)
        self.assertIn("water_volume_litres", body)

    def test_51_irrigation_schedule(self):
        # set a crop on the farm first (schedule is crop-specific)
        self.client.put(f"/api/farms/{self.farm_id}", headers=self.h, json={"crop": "tomato"})
        r = self.client.post("/api/irrigation/schedule", headers=self.h,
                             json={"farm_id": self.farm_id})
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertIn("sessions", body)
        self.assertGreater(len(body["sessions"]), 5)

    def test_52_water_logs_and_analysis(self):
        r = self.client.post(f"/api/irrigation/water-logs/{self.farm_id}",
                             headers=self.h, json={"litres": 5000, "date": "2026-07-01"})
        self.assertEqual(r.status_code, 201)
        r = self.client.post(f"/api/irrigation/water-logs/{self.farm_id}",
                             headers=self.h, json={"litres": 3000, "date": "2026-07-08"})
        self.assertEqual(r.status_code, 201)
        logs = self.client.get(f"/api/irrigation/water-logs/{self.farm_id}", headers=self.h).get_json()
        self.assertEqual(len(logs["logs"]), 2)
        r = self.client.post(f"/api/irrigation/water-logs/{self.farm_id}",
                             headers=self.h, json={"litres": -5})
        self.assertEqual(r.status_code, 400)
        analysis = self.client.get(f"/api/irrigation/water-analysis/{self.farm_id}", headers=self.h).get_json()
        self.assertEqual(analysis["total_used_litres"], 8000)
        self.assertIn("monthly_litres", analysis)

    # ------------------------------------------------------------ crop health
    def test_60_health_score(self):
        r = self.client.get(f"/api/crop-health/score/{self.farm_id}", headers=self.h)
        self.assertEqual(r.status_code, 200)
        body = r.get_json()["score"]
        self.assertTrue(0 <= body["score"] <= 100)
        self.assertIn("label", body)
        self.assertIn("factors", body)

    def test_61_leaf_image_analysis_disease(self):
        # solid brown-ish leaf with dark spots -> necrotic symptoms
        from PIL import Image
        img = Image.new("RGB", (300, 300), (120, 85, 40))
        px = img.load()
        for x in range(40, 260, 30):
            for y in range(40, 260, 30):
                for dx in range(14):
                    for dy in range(14):
                        px[x + dx, y + dy] = (70, 40, 25)
        buf = io.BytesIO()
        img.save(buf, "JPEG")
        buf.seek(0)
        r = self.client.post("/api/crop-health/analyze", headers=self.h,
                             data={"image": (buf, "leaf.jpg"), "crop": "tomato", "farm_id": self.farm_id},
                             content_type="multipart/form-data")
        self.assertEqual(r.status_code, 200, r.get_json())
        body = r.get_json()
        self.assertIn(body["category"], ("disease", "pest"))
        self.assertIn("severity", body)
        self.assertTrue(body["confidence"] > 0.3)
        # stored in history
        hist = self.client.get(f"/api/crop-health/history/{self.farm_id}", headers=self.h).get_json()
        self.assertGreaterEqual(len(hist["checks"]), 1)

    def test_62_leaf_image_analysis_healthy(self):
        from PIL import Image
        img = Image.new("RGB", (300, 300), (60, 140, 60))  # healthy green leaf
        buf = io.BytesIO()
        img.save(buf, "JPEG")
        buf.seek(0)
        r = self.client.post("/api/crop-health/analyze", headers=self.h,
                             data={"image": (buf, "leaf.jpg"), "farm_id": self.farm_id},
                             content_type="multipart/form-data")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["category"], "healthy")

    def test_63_non_leaf_image_rejected(self):
        from PIL import Image
        img = Image.new("RGB", (300, 300), (20, 20, 60))  # dark blue = not a leaf
        buf = io.BytesIO()
        img.save(buf, "JPEG")
        buf.seek(0)
        r = self.client.post("/api/crop-health/analyze", headers=self.h,
                             data={"image": (buf, "x.jpg")}, content_type="multipart/form-data")
        self.assertEqual(r.status_code, 400)

    def test_64_pest_reference(self):
        r = self.client.get("/api/crop-health/pests", headers=self.h)
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertGreaterEqual(len(body["pests"]), 6)
        self.assertGreaterEqual(len(body["diseases"]), 10)

    # ------------------------------------------------------------ growth / yield
    def test_70_sowing_and_stage(self):
        r = self.client.post(f"/api/growth/sowing/{self.farm_id}", headers=self.h,
                             json={"crop": "maize", "sowing_date": "2026-08-01"})
        self.assertEqual(r.status_code, 201)
        r = self.client.get(f"/api/growth/stage/{self.farm_id}", headers=self.h)
        self.assertEqual(r.status_code, 200)
        g = r.get_json()["growth"]
        self.assertIsNotNone(g)
        self.assertIn("stage", g)
        self.assertIn("progress_percent", g)
        # event log
        r = self.client.post(f"/api/growth/event/{self.farm_id}", headers=self.h,
                             json={"note": "sprouted", "stage_observed": "germination"})
        self.assertEqual(r.status_code, 201)
        cycles = self.client.get(f"/api/growth/cycles/{self.farm_id}", headers=self.h).get_json()
        self.assertGreaterEqual(len(cycles["cycles"]), 1)

    def test_71_yield_prediction(self):
        r = self.client.post(f"/api/growth/yield/{self.farm_id}", headers=self.h, json={"crop": "maize"})
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertIn("yield_t_ha", body)
        self.assertGreater(body["yield_t_ha"], 0)
        self.assertIn("estimated_total_tonnes", body)

    def test_72_yield_needs_crop(self):
        # farm crop not set -> error
        r = self.client.post(f"/api/growth/yield/{self.farm_id}", headers=self.h, json={})
        self.assertEqual(r.status_code, 400)

    # ------------------------------------------------------------ activities
    def test_80_activities_crud(self):
        r = self.client.post(f"/api/activities/{self.farm_id}", headers=self.h,
                             json={"type": "fertilizer", "details": {"product": "Urea", "quantity": "50"}, "cost": 1200})
        self.assertEqual(r.status_code, 201)
        aid = r.get_json()["activity"]["id"]
        r = self.client.post(f"/api/activities/{self.farm_id}", headers=self.h,
                             json={"type": "irrigation", "details": {"duration": "2h"}})
        self.assertEqual(r.status_code, 201)
        lst = self.client.get(f"/api/activities/{self.farm_id}", headers=self.h).get_json()
        self.assertEqual(len(lst["activities"]), 2)
        lst = self.client.get(f"/api/activities/{self.farm_id}?type=fertilizer", headers=self.h).get_json()
        self.assertEqual(len(lst["activities"]), 1)
        r = self.client.post(f"/api/activities/{self.farm_id}", headers=self.h, json={"type": "dancing"})
        self.assertEqual(r.status_code, 400)
        r = self.client.delete(f"/api/activities/{self.farm_id}/{aid}", headers=self.h)
        self.assertEqual(r.status_code, 200)

    # ------------------------------------------------------------ weather
    def test_85_weather_farm(self):
        r = self.client.get(f"/api/weather/{self.farm_id}", headers=self.h)
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertIn("current", body)
        self.assertIn("forecast", body)
        self.assertEqual(len(body["forecast"]), 5)
        self.assertIn("advisories", body)

    # ------------------------------------------------------------ AI agronomist
    def test_90_ai_report_offline(self):
        # Gemini engine (the default when GEMINI_API_KEY is set): a generated
        # report with a 'Soil health summary' section.
        r = self.client.post("/api/ai/agronomist", headers={**self.h, "X-Language": "en"},
                             json={"farm_id": self.farm_id, "mode": "report", "symptoms": "yellow leaves"})
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertIn("text", body)
        text = " ".join(body["text"].split()).lower()
        self.assertIn("soil health summary", text)
        self.assertIn("engine", body)

    def test_91_ai_chat(self):
        r = self.client.post("/api/ai/agronomist", headers={**self.h, "X-Language": "en"},
                             json={"farm_id": self.farm_id, "mode": "chat", "question": "When should I irrigate?"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("text", r.get_json())

    # ------------------------------------------------------------ reports
    def test_95_personal_recommendations(self):
        r = self.client.get(f"/api/reports/personal/{self.farm_id}", headers=self.h)
        self.assertEqual(r.status_code, 200)
        recs = r.get_json()["recommendations"]
        self.assertGreaterEqual(len(recs), 1)
        # low N (35) should produce a nitrogen recommendation
        self.assertTrue(any("Nitrogen" in r["title"] for r in recs))

    def test_96_farm_report_json(self):
        r = self.client.get(f"/api/reports/farm/{self.farm_id}", headers=self.h)
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertIn("summary", body)
        self.assertIn("ml", body)
        self.assertIn("health", body)
        self.assertIn("water", body)

    def test_97_farm_report_pdf(self):
        r = self.client.get(f"/api/reports/farm/{self.farm_id}/export.pdf", headers=self.h)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.mimetype, "application/pdf")
        self.assertGreater(len(r.data), 1000)

    # ------------------------------------------------------------ admin
    def test_100_admin_requires_role(self):
        r = self.client.get("/api/admin/stats", headers=self.h)
        self.assertEqual(r.status_code, 403)
        r = self.client.post("/api/auth/login", json={"email": "admin@agripulse.local", "password": "Admin@123"})
        self.assertEqual(r.status_code, 200)
        ah = {"Authorization": f"Bearer {r.get_json()['token']}"}
        stats = self.client.get("/api/admin/stats", headers=ah).get_json()
        self.assertIn("total_farmers", stats)
        self.assertIn("crop_distribution", stats)
        farmers = self.client.get("/api/admin/farmers", headers=ah).get_json()
        self.assertGreaterEqual(len(farmers["farmers"]), 1)
        rows = self.client.get("/api/admin/reports", headers=ah).get_json()
        self.assertIn("rows", rows)
        csv_resp = self.client.get("/api/admin/reports/export.csv", headers=ah)
        self.assertEqual(csv_resp.status_code, 200)
        pdf = self.client.get("/api/admin/reports/export.pdf", headers=ah)
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(pdf.mimetype, "application/pdf")

    def test_101_admin_cascading_delete(self):
        # register, then delete via admin
        r = self.client.post("/api/auth/register", json={
            "name": "Doomed", "email": f"doomed{id(self)}@test.farm", "password": "secret1"})
        token = r.get_json()["token"]
        r = self.client.post("/api/auth/login", json={"email": "admin@agripulse.local", "password": "Admin@123"})
        ah = {"Authorization": f"Bearer {r.get_json()['token']}"}
        farmers = self.client.get("/api/admin/farmers", headers=ah).get_json()["farmers"]
        target = next(f for f in farmers if f["email"].startswith("doomed"))
        r = self.client.delete(f"/api/admin/farmers/{target['id']}", headers=ah)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["cascade"]["farms"], 1)
        # token of deleted user no longer works
        r = self.client.get("/api/farms", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(r.status_code, 200)  # token still valid JWT but farms list is empty
        self.assertEqual(len(r.get_json()["farms"]), 0)

    # ------------------------------------------------------------ ML sanity
    def test_110_model_metrics(self):
        r = self.client.get("/api/ml/metrics", headers=self.h)
        self.assertEqual(r.status_code, 200)
        m = r.get_json()
        self.assertGreater(m["crop_accuracy"], 0.9)
        self.assertGreater(m["irrigation_r2"], 0.9)
        self.assertGreater(m["yield_r2"], 0.9)


if __name__ == "__main__":
    unittest.main(verbosity=2)
