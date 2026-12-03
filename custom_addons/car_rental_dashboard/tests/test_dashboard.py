from datetime import timedelta

from odoo import fields
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDashboardData(TransactionCase):

    def setUp(self):
        super().setUp()
        self.Dashboard = self.env["car.rental.dashboard"]
        self.partner = self.env["res.partner"].create({"name": "Budi"})
        self._vehicle_counter = 0

    def _make_category(self, name="SUV"):
        return self.env["car.rental.category"].create({"name": name})

    def _make_vehicle(self, plate=None, category=None, state=None, rate=100.0):
        self._vehicle_counter += 1
        plate = plate or f"TST {self._vehicle_counter:04d}"
        values = {
            "license_plate": plate,
            "brand": "Toyota",
            "model_name": "Avanza",
            "category_id": (category or self._make_category()).id,
            "daily_rate": rate,
        }
        if state:
            values["state"] = state
        return self.env["car.rental.vehicle"].create(values)

    def _make_order(self, start, end, vehicle):
        return self.env["car.rental.order"].create({
            "partner_id": self.partner.id,
            "vehicle_id": vehicle.id,
            "date_start": start,
            "date_end": end,
        })

    def test_zero_division_helpers_return_zero(self):
        # The dashboard must never divide by zero when there are no records.
        self.assertEqual(self.Dashboard._percentage(0, 0), 0)
        self.assertEqual(self.Dashboard._percentage(3, 0), 0)
        self.assertIsNone(self.Dashboard._delta_pct(100.0, 0.0))
        self.assertEqual(self.Dashboard._delta_direction(100.0, 0.0), "flat")
        self.assertEqual(self.Dashboard._delta_pct(150.0, 100.0), 50.0)
        self.assertEqual(self.Dashboard._delta_direction(150.0, 100.0), "up")
        self.assertEqual(self.Dashboard._delta_direction(50.0, 100.0), "down")

    def test_revenue_bars_always_have_seven_entries(self):
        data = self.Dashboard.get_dashboard_data()

        self.assertEqual(len(data["revenue"]["bars"]), 7)
        for bar in data["revenue"]["bars"]:
            self.assertIn("date", bar)
            self.assertIn("amount", bar)
            self.assertIn("share_pct", bar)

    def test_revenue_counts_confirmed_and_done_only(self):
        today = fields.Date.today()
        vehicle = self._make_vehicle()
        order = self._make_order(today - timedelta(days=1), today, vehicle)
        self.assertEqual(order.state, "confirmed")

        data = self.Dashboard.get_dashboard_data()
        self.assertGreater(data["rail"]["revenue"], 0)

        order.state = "done"
        data = self.Dashboard.get_dashboard_data()
        self.assertGreater(data["rail"]["revenue"], 0)

    def test_cancelled_orders_are_excluded_from_revenue(self):
        today = fields.Date.today()
        vehicle = self._make_vehicle()
        order = self._make_order(today - timedelta(days=1), today, vehicle)

        before = self.Dashboard.get_dashboard_data()["rail"]["revenue"]
        order.action_cancel()
        after = self.Dashboard.get_dashboard_data()["rail"]["revenue"]

        self.assertGreater(before, after)
        self.assertAlmostEqual(before - after, order.total_amount)

    def test_transaction_payment_state_derived_from_invoices(self):
        today = fields.Date.today()
        vehicle = self._make_vehicle()
        self._make_order(today - timedelta(days=2), today - timedelta(days=1), vehicle)

        data = self.Dashboard.get_dashboard_data()
        self.assertEqual(data["transactions"][0]["payment_state"], "not_invoiced")

    def test_availability_flags_for_user_without_accounting_access(self):
        user = self.env["res.users"].create({
            "name": "Counter User",
            "login": "crd_counter_user",
            "group_ids": [(6, 0, [
                self.env.ref("base.group_user").id,
                self.env.ref("car_rental.group_car_rental_user").id,
            ])],
        })

        data = self.Dashboard.with_user(user).get_dashboard_data()

        self.assertIn("invoices", data["availability"])
        self.assertIn("transfers", data["availability"])

    def test_fleet_and_category_shares(self):
        category = self._make_category("Dashboard Test Category")
        self._make_vehicle(category=category)
        self._make_vehicle(category=category, state="maintenance")

        data = self.Dashboard.get_dashboard_data()

        row = next(
            (item for item in data["categories"] if item["name"] == "Dashboard Test Category"),
            None,
        )
        self.assertIsNotNone(row)
        self.assertEqual(row["count"], 2)
        self.assertEqual(row["share_pct"], self.Dashboard._percentage(2, data["fleet"]["total"]))

    def test_top_vehicles_spark_has_seven_points(self):
        today = fields.Date.today()
        vehicle = self._make_vehicle()
        self._make_order(today - timedelta(days=3), today - timedelta(days=2), vehicle)

        data = self.Dashboard.get_dashboard_data()

        self.assertEqual(len(data["top_vehicles"][0]["spark"]), 7)

    def test_currency_comes_from_company(self):
        data = self.Dashboard.get_dashboard_data()
        currency = self.env.company.currency_id

        self.assertEqual(data["currency"]["name"], currency.name)
        self.assertEqual(data["currency"]["decimals"], currency.decimal_places)
        self.assertEqual(data["currency"]["position"], currency.position)
