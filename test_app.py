from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import re
import secrets
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from app import create_app


class LoyaltyTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.database = Path(folder.name) / "test.sqlite"
        self.owner_password = secrets.token_urlsafe(24)
        self.app = create_app({
            "TESTING": True,
            "SECRET_KEY": secrets.token_urlsafe(32),
            "OWNER_PASSWORD": self.owner_password,
            "DATABASE": self.database,
        })
        self.owner = self.app.test_client()
        self.assertEqual(self.owner.get("/").location, "/login")
        self.assertEqual(
            self.post(self.owner, "/login", username="owner", password=self.owner_password).location, "/",
        )
        self.assertContains(self.owner.get("/owner"), "Factory dashboard")

    def assertContains(self, response, text):
        self.assertEqual(response.status_code, 200)
        self.assertIn(text, response.get_data(as_text=True))

    def post(self, client, url, follow=False, **data):
        client.get("/")
        with client.session_transaction() as session:
            data["csrf"] = session["csrf"]
        return client.post(url, data=data, follow_redirects=follow)

    def customer(self, username="buyer", *, register=True):
        client = self.app.test_client()
        response = self.post(
            client, "/register" if register else "/login",
            username=username, password="sample customer password",
        )
        self.assertEqual(response.location, "/account" if register else "/")
        return client

    def issue(self, quantity=1):
        response = self.post(self.owner, "/owner/codes", quantity=quantity)
        self.assertContains(response, "Box code batch")
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        codes = re.findall(r"[A-F0-9]{5}(?:-[A-F0-9]{5}){3}", response.get_data(as_text=True))
        self.assertEqual(len(set(codes)), quantity)
        return codes

    def rows(self, query):
        with closing(sqlite3.connect(self.database)) as db:
            return db.execute(query).fetchall()

    def test_full_flow(self):
        customer = self.customer()
        code, unused_code = self.issue(2)
        for plaintext in (code, unused_code):
            self.assertNotIn(plaintext.replace("-", ""), str(self.rows("SELECT digest FROM codes")))
        self.assertContains(
            self.post(customer, "/claim", follow=True, code=code.lower().replace("-", "")),
            "You earned 10 points",
        )
        self.assertContains(
            self.post(self.customer("second"), "/claim", follow=True, code=code),
            "invalid or has already been claimed",
        )
        self.post(self.owner, "/owner/rewards", name="Spare lid", cost=10, active=1)
        offer = {"name": "Spare lid", "cost": 10}
        self.assertContains(self.post(customer, "/rewards/1/redeem", follow=True, **offer), "Reward requested")
        self.assertContains(self.post(customer, "/rewards/1/redeem", follow=True, **offer), "You need more points")
        self.post(self.owner, "/owner/rewards/1", name="New lid", cost=20)
        self.assertContains(self.owner.get("/owner"), "Spare lid")
        self.assertContains(
            self.post(self.owner, "/owner/redemptions/1/fulfill", follow=True), "marked as collected",
        )
        self.assertContains(
            self.post(self.owner, "/owner/redemptions/1/fulfill", follow=True), "no longer pending",
        )
        history = customer.get("/account")
        self.assertContains(history, "Collected")
        self.assertContains(history, "Spare lid")
        self.assertNotIn("New lid", history.get_data(as_text=True))
        self.assertEqual(self.rows("SELECT points FROM customers ORDER BY id"), [(0,), (0,)])
        self.assertEqual(self.rows("SELECT claimed_by FROM codes WHERE claimed_by IS NOT NULL"), [(1,)])

    def test_permissions_csrf_and_invalid_input(self):
        customer = self.customer()
        self.assertEqual(customer.get("/owner").status_code, 403)
        self.assertEqual(self.post(customer, "/owner/codes", quantity=1).status_code, 403)
        self.assertEqual(self.post(self.owner, "/claim", code="anything").status_code, 403)
        self.assertEqual(customer.post("/claim", data={"code": "missing token"}).status_code, 400)
        self.assertEqual(customer.post("/claim", data={"csrf": "é"}).status_code, 400)
        self.assertContains(
            self.post(self.owner, "/owner/codes", follow=True, quantity=101), "Enter a batch size",
        )
        self.assertEqual(self.rows("SELECT COUNT(*) FROM codes"), [(0,)])
        self.assertEqual(self.app.test_client().get("/missing").status_code, 404)
        self.assertEqual(
            self.post(self.app.test_client(), "/register", username="owner", password=self.owner_password).status_code,
            400,
        )

    def test_claim_limit(self):
        customer = self.customer()
        for _ in range(20):
            self.assertEqual(self.post(customer, "/claim", code="wrong").status_code, 302)
        self.assertEqual(self.post(customer, "/claim", code="wrong").status_code, 429)
        self.assertEqual(self.rows("SELECT points FROM customers"), [(0,)])

    def test_price_change_requires_review(self):
        customer = self.customer()
        for code in self.issue(2):
            self.post(customer, "/claim", code=code)
        self.post(self.owner, "/owner/rewards", name="Spare lid", cost=10, active=1)
        self.post(self.owner, "/owner/rewards/1", name="Spare lid", cost=20, active=1)
        self.assertContains(
            self.post(customer, "/rewards/1/redeem", follow=True, name="Spare lid", cost=10),
            "That reward has changed",
        )
        self.assertEqual(self.rows("SELECT points FROM customers"), [(20,)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM redemptions"), [(0,)])

    def test_concurrent_claims_and_redemptions(self):
        buyer = self.customer()
        second_session = self.customer(register=False)
        rival = self.customer("other")
        code, second_code = self.issue(2)
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(self.post, buyer, "/claim", code=code)
            second = pool.submit(self.post, rival, "/claim", code=code)
            self.assertEqual([first.result().status_code, second.result().status_code], [302, 302])
        self.assertEqual(self.rows("SELECT SUM(points) FROM customers"), [(10,)])

        if self.rows("SELECT points FROM customers WHERE username = 'buyer'") == [(0,)]:
            self.post(buyer, "/claim", code=second_code)
        self.post(self.owner, "/owner/rewards", name="Spare lid", cost=10, active=1)
        with ThreadPoolExecutor(max_workers=2) as pool:
            offer = {"name": "Spare lid", "cost": 10}
            first = pool.submit(self.post, buyer, "/rewards/1/redeem", **offer)
            second = pool.submit(self.post, second_session, "/rewards/1/redeem", **offer)
            self.assertEqual([first.result().status_code, second.result().status_code], [302, 302])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM redemptions"), [(1,)])
        self.assertEqual(self.rows("SELECT points FROM customers WHERE username = 'buyer'"), [(0,)])


if __name__ == "__main__":
    unittest.main()
