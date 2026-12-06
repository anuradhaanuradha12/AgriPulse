"""Tests for the farm-operations slice of the AgriPulse PRD:
plots (FR-06), tasks (FR-18), expenses (FR-19), inventory (NF-23/24),
harvest (FR-20), sales (NF-28) and the margin summary (NF-29)."""

import os
import unittest
from datetime import date, timedelta

os.environ["MONGO_URI"] = "mongomock://"

from app import app  # noqa: E402


class FarmOpsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = app.test_client()

    def setUp(self):
        self.email = f"ops{id(self)}@test.farm"
        r = self.client.post("/api/auth/register", json={
            "name": "Ops Farmer", "email": self.email,
            "password": "secret1", "language": "en"})
        self.assertEqual(r.status_code, 201, r.get_json())
        self.h = {"Authorization": f"Bearer {r.get_json()['token']}"}
        self.farm_id = self.client.get("/api/farms", headers=self.h).get_json()["farms"][0]["id"]

    # ------------------------------------------------------------- plots
    def test_plot_crud(self):
        r = self.client.post(f"/api/plots/{self.farm_id}", headers=self.h,
                             json={"name": "North plot", "area_acres": 2.5, "soil_type": "red"})
        self.assertEqual(r.status_code, 201, r.get_json())
        plot = r.get_json()["plot"]
        self.assertEqual(plot["name"], "North plot")

        r = self.client.get(f"/api/plots/{self.farm_id}", headers=self.h)
        self.assertEqual(len(r.get_json()["plots"]), 1)

        r = self.client.patch(f"/api/plots/{self.farm_id}/{plot['id']}", headers=self.h,
                              json={"current_crop": "tomato"})
        self.assertEqual(r.get_json()["plot"]["current_crop"], "tomato")

        r = self.client.delete(f"/api/plots/{self.farm_id}/{plot['id']}", headers=self.h)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(self.client.get(f"/api/plots/{self.farm_id}", headers=self.h)
                             .get_json()["plots"]), 0)

    def test_plot_validation(self):
        r = self.client.post(f"/api/plots/{self.farm_id}", headers=self.h, json={"name": "X"})
        self.assertEqual(r.status_code, 400)
        r = self.client.post(f"/api/plots/{self.farm_id}", headers=self.h,
                             json={"name": "Valid", "area_acres": -3})
        self.assertEqual(r.status_code, 400)

    def test_plot_ownership_enforced(self):
        other = self.client.post("/api/auth/register", json={
            "name": "Other Farmer", "email": f"other{id(self)}@test.farm",
            "password": "secret1"}).get_json()
        other_h = {"Authorization": f"Bearer {other['token']}"}
        r = self.client.get(f"/api/plots/{self.farm_id}", headers=other_h)
        self.assertEqual(r.status_code, 404)

    # ------------------------------------------------------------- tasks
    def test_task_lifecycle(self):
        due = (date.today() + timedelta(days=2)).isoformat()
        r = self.client.post(f"/api/tasks/{self.farm_id}", headers=self.h,
                             json={"title": "Apply DAP", "category": "fertilizer", "due_date": due})
        self.assertEqual(r.status_code, 201, r.get_json())
        task = r.get_json()["task"]
        self.assertEqual(task["status"], "open")

        r = self.client.patch(f"/api/tasks/{self.farm_id}/{task['id']}", headers=self.h,
                              json={"status": "done"})
        self.assertEqual(r.get_json()["task"]["status"], "done")
        self.assertIsNotNone(r.get_json()["task"]["completed_at"])

        r = self.client.get(f"/api/tasks/{self.farm_id}?status=done", headers=self.h)
        self.assertEqual(len(r.get_json()["tasks"]), 1)

    def test_task_requires_valid_date_and_category(self):
        r = self.client.post(f"/api/tasks/{self.farm_id}", headers=self.h,
                             json={"title": "Scout", "category": "scouting"})
        self.assertEqual(r.status_code, 400)
        r = self.client.post(f"/api/tasks/{self.farm_id}", headers=self.h,
                             json={"title": "Scout", "category": "nonsense",
                                   "due_date": date.today().isoformat()})
        self.assertEqual(r.status_code, 400)

    def test_task_rejects_plot_from_another_farm(self):
        other = self.client.post("/api/auth/register", json={
            "name": "Plot Owner", "email": f"plot{id(self)}@test.farm",
            "password": "secret1"}).get_json()
        oh = {"Authorization": f"Bearer {other['token']}"}
        ofarm = self.client.get("/api/farms", headers=oh).get_json()["farms"][0]["id"]
        plot = self.client.post(f"/api/plots/{ofarm}", headers=oh,
                                json={"name": "Foreign", "area_acres": 1}).get_json()["plot"]
        r = self.client.post(f"/api/tasks/{self.farm_id}", headers=self.h,
                             json={"title": "Weed", "due_date": date.today().isoformat(),
                                   "plot_id": plot["id"]})
        self.assertEqual(r.status_code, 404)

    # ---------------------------------------------------------- expenses
    def test_expense_ledger_and_validation(self):
        r = self.client.post(f"/api/expenses/{self.farm_id}", headers=self.h,
                             json={"category": "seed", "amount": 1200,
                                   "date": date.today().isoformat()})
        self.assertEqual(r.status_code, 201, r.get_json())
        r = self.client.post(f"/api/expenses/{self.farm_id}", headers=self.h,
                             json={"category": "labour", "amount": -5})
        self.assertEqual(r.status_code, 400)
        r = self.client.post(f"/api/expenses/{self.farm_id}", headers=self.h,
                             json={"category": "unknown", "amount": 10})
        self.assertEqual(r.status_code, 400)
        body = self.client.get(f"/api/expenses/{self.farm_id}", headers=self.h).get_json()
        self.assertEqual(body["total"], 1200.0)

    # --------------------------------------------------------- inventory
    def test_inventory_stock_and_expiry_flags(self):
        soon = (date.today() + timedelta(days=5)).isoformat()
        r = self.client.post(f"/api/inventory/{self.farm_id}", headers=self.h,
                             json={"name": "Urea", "category": "fertilizer", "quantity": 2,
                                   "unit": "kg", "reorder_level": 5, "expiry_date": soon})
        self.assertEqual(r.status_code, 201, r.get_json())
        item = r.get_json()["item"]
        self.assertTrue(item["low_stock"])
        self.assertTrue(item["expiring_soon"])

        r = self.client.patch(f"/api/inventory/{self.farm_id}/{item['id']}", headers=self.h,
                              json={"quantity": 20, "expiry_date": None})
        item = r.get_json()["item"]
        self.assertFalse(item["low_stock"])
        self.assertFalse(item["expiring_soon"])

        body = self.client.get(f"/api/inventory/{self.farm_id}", headers=self.h).get_json()
        self.assertEqual(body["low_stock"], 0)

    # ------------------------------------------------ harvest, sales, summary
    def test_harvest_sale_and_margin_summary(self):
        r = self.client.post(f"/api/sales/{self.farm_id}", headers=self.h,
                             json={"buyer": "Market Co", "crop": "tomato", "quantity": 100,
                                   "unit_price": 20, "transport_cost": 200,
                                   "payment_status": "paid"})
        self.assertEqual(r.status_code, 201, r.get_json())
        self.assertEqual(r.get_json()["sale"]["total_amount"], 2000.0)

        r = self.client.post(f"/api/harvest/{self.farm_id}", headers=self.h,
                             json={"crop": "tomato", "quantity": 120, "losses": 5, "grade": "A"})
        self.assertEqual(r.status_code, 201, r.get_json())

        self.client.post(f"/api/expenses/{self.farm_id}", headers=self.h,
                         json={"category": "seed", "amount": 500})

        summary = self.client.get(f"/api/ops/summary/{self.farm_id}",
                                  headers=self.h).get_json()["summary"]
        self.assertEqual(summary["revenue"], 2000.0)
        self.assertEqual(summary["expense_total"], 500.0)
        self.assertEqual(summary["estimated_margin"], 1300.0)
        self.assertEqual(summary["harvested_quantity"], 120.0)
        self.assertEqual(summary["revenue_by_crop"], {"tomato": 2000.0})

    def test_sale_rejects_zero_price(self):
        r = self.client.post(f"/api/sales/{self.farm_id}", headers=self.h,
                             json={"buyer": "Buyer", "quantity": 10, "unit_price": 0})
        self.assertEqual(r.status_code, 400)

    def test_operations_scoped_to_owner(self):
        other = self.client.post("/api/auth/register", json={
            "name": "Intruder", "email": f"intr{id(self)}@test.farm",
            "password": "secret1"}).get_json()
        oh = {"Authorization": f"Bearer {other['token']}"}
        for path in (f"/api/expenses/{self.farm_id}", f"/api/inventory/{self.farm_id}",
                     f"/api/harvest/{self.farm_id}", f"/api/sales/{self.farm_id}",
                     f"/api/ops/summary/{self.farm_id}", f"/api/tasks/{self.farm_id}"):
            self.assertEqual(self.client.get(path, headers=oh).status_code, 404, path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
