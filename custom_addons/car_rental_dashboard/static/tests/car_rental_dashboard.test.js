import { expect, test } from "@odoo/hoot";
import { click, waitFor } from "@odoo/hoot-dom";
import { mockService } from "@web/../tests/web_test_helpers";
import { mountWithCleanup } from "@web/../tests/_framework/component_test_helpers";

import { CarRentalDashboard } from "@car_rental_dashboard/js/car_rental_dashboard";

const PAYLOAD = {
    today: "2026-12-03",
    period_label: "December 2026",
    currency: { name: "USD", symbol: "$", position: "before", decimals: 2 },
    headline: { amount: 48200000, delta_pct: 12.5, delta_direction: "up" },
    revenue: {
        total: 48200000,
        has_data: true,
        bars: [
            { label: "Mon", date: "2026-12-01", amount: 1000000, share_pct: 2 },
            { label: "Tue", date: "2026-12-02", amount: 2000000, share_pct: 4 },
            { label: "Wed", date: "2026-12-03", amount: 0, share_pct: 0 },
            { label: "Thu", date: "2026-12-04", amount: 0, share_pct: 0 },
            { label: "Fri", date: "2026-12-05", amount: 0, share_pct: 0 },
            { label: "Sat", date: "2026-12-06", amount: 0, share_pct: 0 },
            { label: "Sun", date: "2026-12-07", amount: 0, share_pct: 0 },
        ],
    },
    rail: { revenue: 48200000, receivable: 12000000, collected: 36000000, utilisation_pct: 68 },
    fleet: { total: 10, available: 5, rented: 4, maintenance: 1 },
    categories: [
        { id: 1, name: "SUV", count: 6, share_pct: 60, rented: 3, revenue: 9000000 },
        { id: 2, name: "Sedan", count: 4, share_pct: 40, rented: 1, revenue: 3000000 },
    ],
    health: { pct: 50, available: 5, total: 10 },
    top_vehicles: [
        {
            id: 7,
            plate: "B 1234 XY",
            label: "Toyota Avanza",
            revenue: 12000000,
            orders: 3,
            spark: [0, 1, 2, 1, 3, 2, 4],
        },
    ],
    transactions: [
        {
            id: 12,
            name: "RENT/2026/0012",
            partner: "Budi",
            vehicle: "B 1234 XY",
            amount: 350000,
            date: "2026-12-02",
            state: "confirmed",
            payment_state: "open",
        },
    ],
    queues: { overdue: [], unpaid: [], outgoing: [], incoming: [] },
    kpis: {
        active_rentals: 4,
        completed_orders: 2,
        overdue_orders: 0,
        vehicles: 10,
        available_vehicles: 5,
    },
    availability: { invoices: true, transfers: true },
};

function mockDashboard(payload = PAYLOAD) {
    mockService("orm", {
        async call(model, method, args) {
            expect(model).toBe("car.rental.dashboard");
            expect(method).toBe("get_dashboard_data");
            expect(args).toEqual([]);
            return payload;
        },
    });
}

test("dashboard renders headline, rail, and seven revenue bars", async () => {
    mockDashboard();

    await mountWithCleanup(CarRentalDashboard, { props: { action: {}, actionId: 1 } });
    await waitFor(".o_crd_headline_value");

    expect(".o_crd_bar_slot").toHaveCount(7);
    expect(".o_crd_rail_row").toHaveCount(4);
    expect(".o_crd_headline_value").toHaveText("$48,200,000");
});

test("dashboard shows honest empty state when there is no revenue", async () => {
    const emptyBars = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((label, index) => ({
        label,
        date: `2026-12-0${index + 1}`,
        amount: 0,
        share_pct: 0,
    }));
    mockDashboard({
        ...PAYLOAD,
        headline: { amount: 0, delta_pct: null, delta_direction: "flat" },
        revenue: { total: 0, has_data: false, bars: emptyBars },
        categories: [],
        top_vehicles: [],
        transactions: [],
    });

    await mountWithCleanup(CarRentalDashboard, { props: { action: {}, actionId: 1 } });
    await waitFor(".o_crd_chart_empty_note");

    expect(".o_crd_bar_slot").toHaveCount(7);
    expect(".o_crd_bar_mark.is-zero").toHaveCount(7);
});

test("dashboard bars are keyboard focusable and expose labels", async () => {
    mockDashboard();

    await mountWithCleanup(CarRentalDashboard, { props: { action: {}, actionId: 1 } });
    await waitFor(".o_crd_bar_slot");

    expect(".o_crd_bar_slot[tabindex='0']").toHaveCount(7);
    expect(".o_crd_bar_slot[aria-label]").toHaveCount(7);
});

test("clicking a category row opens the vehicle list filtered by category", async () => {
    mockDashboard();
    const calls = [];
    mockService("action", {
        doAction(action) {
            calls.push(action);
        },
    });

    await mountWithCleanup(CarRentalDashboard, { props: { action: {}, actionId: 1 } });
    await waitFor(".o_crd_category_row");
    await click(".o_crd_category_row");

    expect(calls.length).toBe(1);
    expect(calls[0].res_model).toBe("car.rental.vehicle");
    expect(calls[0].domain).toEqual([["category_id", "=", 1]]);
});
