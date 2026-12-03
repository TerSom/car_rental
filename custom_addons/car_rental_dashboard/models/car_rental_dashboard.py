from datetime import timedelta

from babel.dates import format_date

from odoo import api, fields, models

MAX_CATEGORIES = 5
MAX_VEHICLES = 5
MAX_TRANSACTIONS = 8
MAX_QUEUE = 5
SPARK_MONTHS = 7
WEEK_DAYS = 7


class CarRentalDashboard(models.AbstractModel):
    _name = "car.rental.dashboard"
    _description = "Car Rental Dashboard"

    @api.model
    def get_dashboard_data(self):
        today = fields.Date.today()
        week_start = today - timedelta(days=today.weekday())
        month_start = today.replace(day=1)
        prev_month_start = (month_start - timedelta(days=1)).replace(day=1)
        spark_start = self._shift_months(month_start, -(SPARK_MONTHS - 1))

        Vehicle = self.env["car.rental.vehicle"]
        Order = self.env["car.rental.order"]

        fleet = self._fleet_snapshot(Vehicle)
        month_revenue = self._revenue_total(Order, month_start, today)
        prev_revenue = self._revenue_total(Order, prev_month_start, month_start - timedelta(days=1))
        week_revenue = self._week_bars(Order, week_start)
        invoices = self._invoice_snapshot(month_start)
        transfers = self._transfer_snapshot()

        return {
            "today": fields.Date.to_string(today),
            "period_label": format_date(today, format="MMMM y", locale=self._locale()),
            "currency": self._currency_payload(),
            "headline": {
                "amount": month_revenue,
                "delta_pct": self._delta_pct(month_revenue, prev_revenue),
                "delta_direction": self._delta_direction(month_revenue, prev_revenue),
            },
            "revenue": week_revenue,
            "rail": {
                "revenue": month_revenue,
                "receivable": invoices["receivable"],
                "collected": invoices["collected"],
                "utilisation_pct": fleet["utilisation_pct"],
            },
            "fleet": {
                "total": fleet["total"],
                "available": fleet["available"],
                "rented": fleet["rented"],
                "maintenance": fleet["maintenance"],
            },
            "categories": self._categories(Vehicle, Order, month_start, today, fleet["total"]),
            "health": {
                "pct": self._percentage(fleet["available"], fleet["total"]),
                "available": fleet["available"],
                "total": fleet["total"],
            },
            "top_vehicles": self._top_vehicles(Order, spark_start, today),
            "transactions": self._transactions(Order),
            "queues": {
                "overdue": self._overdue_queue(Order, today),
                "unpaid": invoices["unpaid"],
                "outgoing": transfers["outgoing"],
                "incoming": transfers["incoming"],
            },
            "kpis": {
                "active_rentals": fleet["rented"],
                "completed_orders": Order.search_count([
                    ("state", "=", "done"),
                    ("date_end", ">=", month_start),
                ]),
                "overdue_orders": Order.search_count([
                    ("state", "=", "confirmed"),
                    ("date_end", "<", today),
                ]),
                "vehicles": fleet["total"],
                "available_vehicles": fleet["available"],
            },
            "availability": {
                "invoices": invoices["available"],
                "transfers": transfers["available"],
            },
        }

    # -- helpers ---------------------------------------------------------

    @api.model
    def _shift_months(self, day, delta):
        month_index = day.month - 1 + delta
        year = day.year + month_index // 12
        month = month_index % 12 + 1
        return day.replace(year=year, month=month, day=1)

    @api.model
    def _locale(self):
        """Return a babel-compatible locale, falling back to the user's lang.

        `env.lang` is None in some test and background contexts, which makes
        babel raise instead of formatting.
        """
        return self.env.lang or self.env.user.lang or "en_US"

    @api.model
    def _percentage(self, part, total):
        return round(part / total * 100) if total else 0

    @api.model
    def _currency_payload(self):
        currency = self.env.company.currency_id
        return {
            "name": currency.name,
            "symbol": currency.symbol,
            "position": currency.position,
            "decimals": currency.decimal_places,
        }

    @api.model
    def _delta_pct(self, current, previous):
        if not previous:
            return None
        return round((current - previous) / previous * 100, 1)

    @api.model
    def _delta_direction(self, current, previous):
        if not previous:
            return "flat"
        if current > previous:
            return "up"
        if current < previous:
            return "down"
        return "flat"

    @api.model
    def _fleet_snapshot(self, Vehicle):
        counts = {
            state: count
            for state, count in Vehicle._read_group([], ["state"], ["__count"])
        }
        total = sum(counts.values())
        available = counts.get("available", 0)
        rented = counts.get("rented", 0)
        return {
            "total": total,
            "available": available,
            "rented": rented,
            "maintenance": counts.get("maintenance", 0),
            "utilisation_pct": self._percentage(rented, total),
        }

    @api.model
    def _revenue_total(self, Order, date_from, date_to):
        rows = Order._read_group(
            [
                ("state", "in", ("confirmed", "done")),
                ("date_start", ">=", date_from),
                ("date_start", "<=", date_to),
            ],
            [],
            ["total_amount:sum"],
        )
        return rows[0][0] if rows else 0.0

    @api.model
    def _week_bars(self, Order, week_start):
        week_end = week_start + timedelta(days=WEEK_DAYS - 1)
        amounts = {
            bucket: amount
            for bucket, amount in Order._read_group(
                [
                    ("state", "in", ("confirmed", "done")),
                    ("date_start", ">=", week_start),
                    ("date_start", "<=", week_end),
                ],
                ["date_start:day"],
                ["total_amount:sum"],
            )
        }
        days = [week_start + timedelta(days=offset) for offset in range(WEEK_DAYS)]
        values = [amounts.get(day, 0.0) for day in days]
        total = sum(values)
        return {
            "total": total,
            "has_data": any(value > 0 for value in values),
            "bars": [
                {
                    "label": format_date(day, format="EEE", locale=self._locale()),
                    "date": fields.Date.to_string(day),
                    "amount": amount,
                    "share_pct": self._percentage(amount, total),
                }
                for day, amount in zip(days, values)
            ],
        }

    @api.model
    def _invoice_snapshot(self, month_start):
        Invoice = self.env["account.move"]
        if not Invoice.has_access("read"):
            return {
                "available": False,
                "receivable": 0.0,
                "collected": 0.0,
                "unpaid": [],
            }

        rental_domain = [
            ("move_type", "=", "out_invoice"),
            ("state", "=", "posted"),
            ("car_rental_order_id", "!=", False),
        ]
        receivable_rows = Invoice._read_group(
            rental_domain + [("payment_state", "in", ("not_paid", "partial"))],
            [],
            ["amount_residual:sum"],
        )
        collected_rows = Invoice._read_group(
            rental_domain
            + [
                ("payment_state", "=", "paid"),
                ("invoice_date", ">=", month_start),
            ],
            [],
            ["amount_total:sum"],
        )
        unpaid = Invoice.search(
            rental_domain + [("payment_state", "in", ("not_paid", "partial"))],
            limit=MAX_QUEUE,
            order="invoice_date_due asc, id desc",
        )
        return {
            "available": True,
            "receivable": receivable_rows[0][0] if receivable_rows else 0.0,
            "collected": collected_rows[0][0] if collected_rows else 0.0,
            "unpaid": [
                {
                    "id": invoice.id,
                    "name": invoice.name,
                    "customer": invoice.partner_id.name,
                    "amount": invoice.amount_residual,
                }
                for invoice in unpaid
            ],
        }

    @api.model
    def _transfer_snapshot(self):
        Picking = self.env["stock.picking"]
        if not Picking.has_access("read"):
            return {"available": False, "outgoing": [], "incoming": []}

        def pending(picking_type_code):
            return Picking.search(
                [
                    ("car_rental_order_id", "!=", False),
                    ("picking_type_code", "=", picking_type_code),
                    ("state", "not in", ("done", "cancel")),
                ],
                limit=MAX_QUEUE,
                order="scheduled_date asc, id desc",
            )

        def payload(pickings):
            return [
                {
                    "id": picking.id,
                    "name": picking.name,
                    "order": picking.car_rental_order_id.name,
                    "customer": picking.partner_id.name,
                }
                for picking in pickings
            ]

        return {
            "available": True,
            "outgoing": payload(pending("outgoing")),
            "incoming": payload(pending("incoming")),
        }

    @api.model
    def _categories(self, Vehicle, Order, month_start, today, vehicle_total):
        counts = {
            category.id if category else False: count
            for category, count in Vehicle._read_group([], ["category_id"], ["__count"])
        }
        rented = {
            category.id if category else False: count
            for category, count in Vehicle._read_group(
                [("state", "=", "rented")], ["category_id"], ["__count"]
            )
        }
        revenue = {
            category.id if category else False: amount
            for category, amount in Order._read_group(
                [
                    ("state", "in", ("confirmed", "done")),
                    ("date_start", ">=", month_start),
                    ("date_start", "<=", today),
                ],
                ["vehicle_id.category_id"],
                ["total_amount:sum"],
            )
        }
        Category = self.env["car.rental.category"]
        rows = []
        for category_id, count in counts.items():
            category = Category.browse(category_id) if category_id else Category
            rows.append({
                "id": category_id or False,
                "name": category.name if category else "Uncategorized",
                "count": count,
                "share_pct": self._percentage(count, vehicle_total),
                "rented": rented.get(category_id, 0),
                "revenue": revenue.get(category_id, 0.0),
            })
        rows.sort(key=lambda row: (-row["count"], row["name"]))
        return rows[:MAX_CATEGORIES]

    @api.model
    def _top_vehicles(self, Order, spark_start, today):
        year_ago = today - timedelta(days=365)
        rows = Order._read_group(
            [
                ("state", "in", ("confirmed", "done")),
                ("date_start", ">=", year_ago),
                ("date_start", "<=", today),
            ],
            ["vehicle_id"],
            ["total_amount:sum", "__count"],
            order="total_amount:sum desc",
            limit=MAX_VEHICLES,
        )
        if not rows:
            return []

        vehicle_ids = [vehicle.id for vehicle, _amount, _count in rows]
        months = [self._shift_months(today.replace(day=1), -offset) for offset in reversed(range(SPARK_MONTHS))]
        monthly = {}
        for vehicle, bucket, amount in Order._read_group(
            [
                ("state", "in", ("confirmed", "done")),
                ("date_start", ">=", spark_start),
                ("date_start", "<=", today),
                ("vehicle_id", "in", vehicle_ids),
            ],
            ["vehicle_id", "date_start:month"],
            ["total_amount:sum"],
        ):
            monthly[(vehicle.id, bucket)] = amount

        return [
            {
                "id": vehicle.id,
                "plate": vehicle.license_plate,
                "label": f"{vehicle.brand} {vehicle.model_name}".strip(),
                "revenue": amount,
                "orders": count,
                "spark": [monthly.get((vehicle.id, month), 0.0) for month in months],
            }
            for vehicle, amount, count in rows
        ]

    @api.model
    def _transactions(self, Order):
        orders = Order.search([], limit=MAX_TRANSACTIONS, order="date_start desc, id desc")
        return [
            {
                "id": order.id,
                "name": order.name,
                "partner": order.partner_id.name,
                "vehicle": order.vehicle_id.license_plate,
                "amount": order.total_amount,
                "date": fields.Date.to_string(order.date_start),
                "state": order.state,
                "payment_state": self._payment_state(order),
            }
            for order in orders
        ]

    @api.model
    def _payment_state(self, order):
        invoices = order.invoice_ids
        if not invoices:
            return "not_invoiced"
        if all(invoice.payment_state == "paid" for invoice in invoices):
            return "paid"
        return "open"

    @api.model
    def _overdue_queue(self, Order, today):
        overdue = Order.search(
            [("state", "=", "confirmed"), ("date_end", "<", today)],
            limit=MAX_QUEUE,
            order="date_end asc",
        )
        return [
            {
                "id": order.id,
                "name": order.name,
                "customer": order.partner_id.name,
                "vehicle": order.vehicle_id.license_plate,
                "date": fields.Date.to_string(order.date_end),
            }
            for order in overdue
        ]
