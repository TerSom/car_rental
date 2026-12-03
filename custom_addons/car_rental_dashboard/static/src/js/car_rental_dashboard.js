/** @odoo-module **/

import { Component, computed, onWillStart, proxy, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

const FLEET_SEGMENTS = [
    { key: "available", label: "Available" },
    { key: "rented", label: "Rented" },
    { key: "maintenance", label: "Maintenance" },
];

export class CarRentalDashboard extends Component {
    static template = "car_rental_dashboard.Dashboard";

    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = proxy({
            loading: true,
            refreshing: false,
            error: null,
            data: null,
            hoveredBar: null,
            revenueView: "chart",
        });
        onWillStart(() => this.refresh());
    }

    async refresh() {
        this.state.loading = !this.state.data;
        this.state.refreshing = true;
        this.state.error = null;
        this.state.hoveredBar = null;
        try {
            this.state.data = await this.orm.call("car.rental.dashboard", "get_dashboard_data", []);
        } catch (error) {
            this.state.error =
                error?.data?.message || error?.message || "Unable to load car rental metrics.";
        } finally {
            this.state.loading = false;
            this.state.refreshing = false;
        }
    }

    revenueChart = computed(() => {
        const bars = this.state.data?.revenue?.bars || [];
        const amounts = bars.map((bar) => bar.amount || 0);
        const maxRaw = amounts.length ? Math.max(...amounts) : 0;
        const hasData = maxRaw > 0;
        const yMax = this.niceCeiling(maxRaw);
        const peakIndex = hasData ? amounts.indexOf(maxRaw) : -1;

        return {
            hasData,
            yMax,
            ticks: hasData ? [yMax, yMax / 2, 0] : [0],
            peakIndex,
            bars: bars.map((bar, index) => ({
                ...bar,
                amount: bar.amount || 0,
                heightPct: hasData ? Math.round(((bar.amount || 0) / yMax) * 1000) / 10 : 0,
                isPeak: index === peakIndex,
            })),
        };
    });

    fleetSegments = computed(() => {
        const fleet = this.state.data?.fleet || {};
        const total = fleet.total || 0;
        return FLEET_SEGMENTS.map((segment) => {
            const count = fleet[segment.key] || 0;
            const pct = total ? (count / total) * 100 : 0;
            return {
                ...segment,
                count,
                pct,
                roundedPct: Math.round(pct),
                showLabel: count > 0 && pct >= 14,
                domain: [["state", "=", segment.key]],
            };
        });
    });

    activeFleetSegments = computed(() =>
        this.fleetSegments().filter((segment) => segment.count > 0)
    );

    niceCeiling(value) {
        if (!value) {
            return 1;
        }
        const magnitude = Math.pow(10, Math.floor(Math.log10(value)));
        const normalized = value / magnitude;
        const step = normalized <= 1 ? 1 : normalized <= 2 ? 2 : normalized <= 5 ? 5 : 10;
        return step * magnitude;
    }

    formatCurrency(amount) {
        const currency = this.state.data?.currency;
        if (!currency?.name) {
            return new Intl.NumberFormat(undefined, { maximumFractionDigits: 0 }).format(
                amount || 0
            );
        }
        try {
            return new Intl.NumberFormat(undefined, {
                style: "currency",
                currency: currency.name,
                minimumFractionDigits: 0,
                maximumFractionDigits: currency.decimals,
            }).format(amount || 0);
        } catch {
            return `${currency.symbol || ""}${new Intl.NumberFormat(undefined, {
                maximumFractionDigits: currency.decimals,
            }).format(amount || 0)}`;
        }
    }

    formatCompact(amount) {
        if (!amount) {
            return "0";
        }
        return new Intl.NumberFormat(undefined, {
            notation: "compact",
            maximumFractionDigits: 1,
        }).format(amount);
    }

    sparkPoints(values) {
        const series = values && values.length ? values : [0];
        const max = Math.max(...series);
        const stepX = series.length > 1 ? 70 / (series.length - 1) : 0;
        return series
            .map((value, index) => {
                const x = Math.round(index * stepX * 100) / 100;
                const y = max ? Math.round((24 - (value / max) * 20) * 100) / 100 : 22;
                return `${x},${y}`;
            })
            .join(" ");
    }

    paymentStateLabel(state) {
        return {
            not_invoiced: "Not invoiced",
            open: "Open",
            paid: "Paid",
        }[state] || state;
    }

    setRevenueView(mode) {
        this.state.revenueView = mode;
        this.state.hoveredBar = null;
    }

    setHoveredBar(bar) {
        this.state.hoveredBar = bar;
    }

    clearHoveredBar() {
        this.state.hoveredBar = null;
    }

    openModel(model, domain = []) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            views: [
                [false, "list"],
                [false, "form"],
            ],
            domain,
        });
    }

    openRecord(model, id) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            views: [[false, "form"]],
            res_id: id,
        });
    }

    openCategory(category) {
        return this.openModel("car.rental.vehicle", [["category_id", "=", category.id]]);
    }

    openVehicle(vehicle) {
        return this.openRecord("car.rental.vehicle", vehicle.id);
    }

    openOrder(order) {
        return this.openRecord("car.rental.order", order.id);
    }

    createRental() {
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "car.rental.order",
            views: [[false, "form"]],
            target: "current",
        });
    }

    exportOrders() {
        return this.action.doAction("car_rental.action_export_orders_wizard");
    }
}

registry.category("actions").add("car_rental_dashboard.dashboard", CarRentalDashboard);
