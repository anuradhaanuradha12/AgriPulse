"""End-to-end coverage for the agronomist, buyer and government roles."""
import os
import unittest
import uuid

os.environ.setdefault("MONGO_URI", "mongomock://")

from app import create_app, seed_admin  # noqa: E402


def _uid():
    return uuid.uuid4().hex[:10]


class RoleTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config["TESTING"] = True
        seed_admin()

    def setUp(self):
        self.client = self.app.test_client()
        token, _ = self._login("admin@agripulse.local", "Admin@123")
        self.admin = {"Authorization": f"Bearer {token}"}

    # ----------------------------- helpers -----------------------------

    def _login(self, email, password):
        r = self.client.post("/api/auth/login", json={"email": email, "password": password})
        self.assertEqual(r.status_code, 200, r.get_json())
        body = r.get_json()
        return body["token"], body["user"]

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
        return h, farm.get_json()["farm"]["id"], body["user"]

    def _staff(self, role):
        email = f"{role}_{_uid()}@example.com"
        r = self.client.post("/api/admin/users", headers=self.admin,
                             json={"name": f"Test {role.title()}", "email": email,
                                   "password": "Staff@123", "role": role})
        self.assertEqual(r.status_code, 201, r.get_json())
        token, user = self._login(email, "Staff@123")
        return {"Authorization": f"Bearer {token}", "user": user}, email

    # ------------------------- account management -------------------------

    def test_admin_creates_disables_and_deletes_staff(self):
        staff, email = self._staff("agronomist")
        self.assertEqual(staff["user"]["role"], "agronomist")
        self.assertEqual(staff["user"]["email"], email)

        listed = self.client.get("/api/admin/users?role=agronomist", headers=self.admin)
        self.assertEqual(listed.status_code, 200)
        self.assertTrue(any(u["email"] == email for u in listed.get_json()["users"]))

        uid = staff["user"]["id"]
        off = self.client.patch(f"/api/admin/users/{uid}", headers=self.admin, json={"active": False})
        self.assertEqual(off.status_code, 200, off.get_json())
        blocked = self.client.post("/api/auth/login", json={"email": email, "password": "Staff@123"})
        self.assertEqual(blocked.status_code, 403)

        back = self.client.patch(f"/api/admin/users/{uid}", headers=self.admin, json={"active": True})
        self.assertEqual(back.status_code, 200)
        self._login(email, "Staff@123")

        gone = self.client.delete(f"/api/admin/users/{uid}", headers=self.admin)
        self.assertEqual(gone.status_code, 200)
        self.assertEqual(self.client.post("/api/auth/login",
                                          json={"email": email, "password": "Staff@123"}).status_code, 401)

    def test_staff_endpoints_are_admin_only(self):
        staff, _ = self._staff("buyer")
        r = self.client.get("/api/admin/users", headers=staff)
        self.assertEqual(r.status_code, 403)
        r = self.client.post("/api/admin/users", headers=staff,
                             json={"name": "X Y", "email": f"x{_uid()}@e.com",
                                   "password": "secret1", "role": "government"})
        self.assertEqual(r.status_code, 403)

    def test_demo_staff_accounts_seeded(self):
        for role in ("agronomist", "buyer", "government"):
            email = f"{role}@agripulse.local"
            _, user = self._login(email, "Staff@123")
            self.assertEqual(user["role"], role)

    # ------------------------- role access control -------------------------

    def test_role_boundaries(self):
        farmer_h, farm_id, _ = self._farmer()
        agronomist, _ = self._staff("agronomist")
        buyer, _ = self._staff("buyer")

        self.assertEqual(self.client.get("/api/gov/overview", headers=farmer_h).status_code, 403)
        self.assertEqual(self.client.get("/api/gov/overview", headers=agronomist).status_code, 403)
        self.assertEqual(self.client.get("/api/gov/overview", headers=buyer).status_code, 403)

        self.assertEqual(self.client.post("/api/market/listings", headers=buyer,
                                          json={"farm_id": farm_id, "crop": "tomato",
                                                "quantity": 5, "price_per_unit": 20}).status_code, 403)
        self.assertEqual(self.client.post("/api/consultations", headers=agronomist,
                                          json={"farm_id": farm_id, "subject": "x y z",
                                                "description": "nothing to ask here"}).status_code, 403)
        self.assertEqual(self.client.post("/api/advisories", headers=farmer_h,
                                          json={"title": "Fake", "body": "not allowed at all"}).status_code, 403)

    # ---------------------------- consultations ----------------------------

    def test_consultation_lifecycle(self):
        farmer_h, farm_id, _ = self._farmer()
        created = self.client.post("/api/consultations", headers=farmer_h, json={
            "farm_id": farm_id, "subject": "Yellowing tomato leaves",
            "description": "Lower leaves are yellow with brown spots after rain.",
            "urgency": "high"})
        self.assertEqual(created.status_code, 201, created.get_json())
        created_doc = created.get_json()["consultation"]
        cid = created_doc["id"]
        # An AI first pass answers immediately, but the thread stays open for the queue.
        self.assertEqual(created_doc["status"], "open")
        self.assertTrue(created_doc["replies"], "expected an AI first-pass reply")
        self.assertEqual(created_doc["replies"][0]["author_role"], "ai")

        agronomist, _ = self._staff("agronomist")
        queue = self.client.get("/api/consultations?status=open", headers=agronomist)
        self.assertEqual(queue.status_code, 200)
        self.assertTrue(any(c["id"] == cid for c in queue.get_json()["consultations"]))

        claim = self.client.post(f"/api/consultations/{cid}/claim", headers=agronomist)
        self.assertEqual(claim.status_code, 200, claim.get_json())
        self.assertEqual(claim.get_json()["consultation"]["status"], "in_review")

        reply = self.client.post(f"/api/consultations/{cid}/replies", headers=agronomist,
                                 json={"body": "Apply copper oxychloride and remove affected leaves."})
        self.assertEqual(reply.status_code, 201, reply.get_json())
        body = reply.get_json()["consultation"]
        self.assertEqual(body["status"], "answered")
        roles = [r["author_role"] for r in body["replies"]]
        self.assertIn("ai", roles)
        self.assertEqual(roles[-1], "agronomist")

        mine = self.client.get("/api/consultations", headers=farmer_h).get_json()["consultations"]
        self.assertEqual(len(mine), 1)
        self.assertEqual(mine[0]["status"], "answered")

        resolved = self.client.patch(f"/api/consultations/{cid}", headers=farmer_h,
                                     json={"status": "resolved"})
        self.assertEqual(resolved.status_code, 200)
        self.assertEqual(resolved.get_json()["consultation"]["status"], "resolved")
        late = self.client.post(f"/api/consultations/{cid}/replies", headers=agronomist,
                                json={"body": "one more thing"})
        self.assertEqual(late.status_code, 409)

        other_h, _, _ = self._farmer()
        self.assertEqual(self.client.get(f"/api/consultations/{cid}", headers=other_h).status_code, 404)

    # ------------------------------ marketplace ------------------------------

    def test_listing_order_fulfil_creates_sale(self):
        farmer_h, farm_id, _ = self._farmer()
        buyer, _ = self._staff("buyer")

        listing = self.client.post("/api/market/listings", headers=farmer_h, json={
            "farm_id": farm_id, "crop": "tomato", "quantity": 100, "unit": "kg",
            "price_per_unit": 25, "quality_grade": "a"})
        self.assertEqual(listing.status_code, 201, listing.get_json())
        lid = listing.get_json()["listing"]["id"]

        browse = self.client.get("/api/market/listings", headers=buyer)
        self.assertTrue(any(l["id"] == lid for l in browse.get_json()["listings"]))

        over = self.client.post(f"/api/market/listings/{lid}/orders", headers=buyer,
                                json={"quantity": 500})
        self.assertEqual(over.status_code, 400)
        order = self.client.post(f"/api/market/listings/{lid}/orders", headers=buyer,
                                 json={"quantity": 40, "message": "Need delivery this week"})
        self.assertEqual(order.status_code, 201, order.get_json())
        oid = order.get_json()["order"]["id"]
        self.assertEqual(order.get_json()["order"]["total_amount"], 1000)

        duplicate = self.client.post(f"/api/market/listings/{lid}/orders", headers=buyer,
                                     json={"quantity": 10})
        self.assertEqual(duplicate.status_code, 409)

        buyer_sees = self.client.get("/api/market/orders", headers=buyer).get_json()["orders"]
        self.assertEqual(len(buyer_sees), 1)
        farmer_sees = self.client.get("/api/market/orders", headers=farmer_h).get_json()["orders"]
        self.assertEqual(len(farmer_sees), 1)

        accepted = self.client.patch(f"/api/market/orders/{oid}", headers=farmer_h,
                                     json={"status": "accepted"})
        self.assertEqual(accepted.status_code, 200, accepted.get_json())

        fulfilled = self.client.patch(f"/api/market/orders/{oid}", headers=farmer_h,
                                      json={"status": "fulfilled"})
        self.assertEqual(fulfilled.status_code, 200, fulfilled.get_json())
        self.assertIsNotNone(fulfilled.get_json()["order"]["sale_id"])

        sales = self.client.get(f"/api/sales/{farm_id}", headers=farmer_h)
        self.assertEqual(sales.status_code, 200)
        rows = sales.get_json()["sales"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["total_amount"], 1000)
        self.assertEqual(rows[0]["channel"], "marketplace")

        refreshed = self.client.get(f"/api/market/listings/{lid}", headers=farmer_h).get_json()["listing"]
        self.assertEqual(refreshed["quantity"], 60)

        summary = self.client.get("/api/market/summary", headers=buyer).get_json()["summary"]
        self.assertEqual(summary["committed_value"], 1000)

        again = self.client.patch(f"/api/market/orders/{oid}", headers=farmer_h,
                                  json={"status": "fulfilled"})
        self.assertEqual(again.status_code, 409)

    def test_competing_orders_cannot_oversell_a_listing(self):
        farmer_h, farm_id, _ = self._farmer()
        buyer_a, _ = self._staff("buyer")
        buyer_b, _ = self._staff("buyer")
        lid = self.client.post("/api/market/listings", headers=farmer_h, json={
            "farm_id": farm_id, "crop": "grapes", "quantity": 10, "price_per_unit": 50}).get_json()["listing"]["id"]
        a = self.client.post(f"/api/market/listings/{lid}/orders", headers=buyer_a,
                             json={"quantity": 10}).get_json()["order"]["id"]
        b = self.client.post(f"/api/market/listings/{lid}/orders", headers=buyer_b,
                             json={"quantity": 10}).get_json()["order"]["id"]
        self.assertEqual(self.client.patch(f"/api/market/orders/{a}", headers=farmer_h,
                                           json={"status": "fulfilled"}).status_code, 200)
        blocked = self.client.patch(f"/api/market/orders/{b}", headers=farmer_h,
                                    json={"status": "accepted"})
        self.assertEqual(blocked.status_code, 409, blocked.get_json())

    def test_buyer_cannot_see_other_buyers_orders(self):
        farmer_h, farm_id, _ = self._farmer()
        buyer_a, _ = self._staff("buyer")
        buyer_b, _ = self._staff("buyer")
        lid = self.client.post("/api/market/listings", headers=farmer_h, json={
            "farm_id": farm_id, "crop": "onion", "quantity": 20, "price_per_unit": 30}).get_json()["listing"]["id"]
        self.client.post(f"/api/market/listings/{lid}/orders", headers=buyer_a, json={"quantity": 5})
        self.assertEqual(self.client.get("/api/market/orders", headers=buyer_b).get_json()["orders"], [])

    # ------------------------------- advisories -------------------------------

    def test_advisory_broadcast_and_permissions(self):
        gov, _ = self._staff("government")
        farmer_h, _, _ = self._farmer()
        published = self.client.post("/api/advisories", headers=gov, json={
            "title": "Late blight warning", "body": "Cool humid nights favour late blight. Scout fields daily.",
            "crop": "tomato", "severity": "critical"})
        self.assertEqual(published.status_code, 201, published.get_json())
        aid = published.get_json()["advisory"]["id"]

        board = self.client.get("/api/advisories?crop=tomato", headers=farmer_h)
        self.assertEqual(board.status_code, 200)
        self.assertTrue(any(a["id"] == aid for a in board.get_json()["advisories"]))

        self.assertEqual(self.client.delete(f"/api/advisories/{aid}", headers=farmer_h).status_code, 403)
        retired = self.client.patch(f"/api/advisories/{aid}", headers=gov, json={"active": False})
        self.assertEqual(retired.status_code, 200)
        board = self.client.get("/api/advisories", headers=farmer_h).get_json()["advisories"]
        self.assertFalse(any(a["id"] == aid for a in board))

    # ------------------------------- oversight -------------------------------

    def test_government_overview_and_audit(self):
        farmer_h, farm_id, _ = self._farmer()
        gov, _ = self._staff("government")
        self.client.post("/api/expenses/{0}".format(farm_id), headers=farmer_h,
                         json={"category": "seed", "amount": 1500})
        self.client.post("/api/harvest/{0}".format(farm_id), headers=farmer_h,
                         json={"crop": "tomato", "quantity": 200, "losses": 5})

        r = self.client.get("/api/gov/overview", headers=gov)
        self.assertEqual(r.status_code, 200, r.get_json())
        ov = r.get_json()["overview"]
        self.assertGreaterEqual(ov["farms"], 1)
        self.assertGreaterEqual(ov["finance"]["expenses"], 1500)
        self.assertGreaterEqual(ov["production"]["harvested"], 200)
        self.assertTrue(any(c["crop"] == "tomato" for c in ov["crop_distribution"]))

        regions = self.client.get("/api/gov/regions", headers=gov).get_json()["regions"]
        self.assertTrue(any(x["village"] == "Nashik" for x in regions))

        audit = self.client.get("/api/gov/audit?entity=user", headers=self.admin)
        self.assertEqual(audit.status_code, 200)
        self.assertTrue(any(e["action"] == "staff.create" for e in audit.get_json()["entries"]))


if __name__ == "__main__":
    unittest.main()
