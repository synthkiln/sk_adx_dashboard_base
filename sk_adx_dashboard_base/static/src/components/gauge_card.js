/** @odoo-module **/

import { Component, onWillStart, signal, t, useProps } from "@odoo/owl";
import { useLayoutEffect } from "@web/owl2/utils";
import { useService } from "@web/core/utils/hooks";
import { CardBoundary } from "./card_boundary";
import { loadChartJs } from "./chart_card";
import { formatADXValue } from "./formatters";

const BAND_COLORS = { danger: "#dc3545", warning: "#ffc107", success: "#28a745", info: "#17a2b8" };

/** Half-doughnut gauge (OTD %, utilization %, OEE). Colour follows the band containing the value. */
export class GaugeCard extends Component {
    static template = "sk_adx_dashboard_base.GaugeCard";
    static components = { CardBoundary };
    props = useProps({
        gauge: t.object().optional(),
        currencyId: t.number().optional(),
        loading: t.boolean().optional(),
    });

    setup() {
        this.action = useService("action");
        this.canvasRef = signal.ref();
        onWillStart(loadChartJs);
        useLayoutEffect(
            () => {
                this.renderGauge();
                return () => this.chart?.destroy();
            },
            () => [this.props.gauge, this.props.loading]
        );
    }

    get gauge() {
        return this.props.gauge || {};
    }

    format(value) {
        return formatADXValue(value, this.gauge.format, this.props.currencyId);
    }

    get color() {
        const value = this.gauge.value;
        if (value === null || value === undefined) {
            return "#e9ecef";
        }
        const band = (this.gauge.bands || []).find((b) => value <= b.to);
        return BAND_COLORS[band?.color] || BAND_COLORS.info;
    }

    renderGauge() {
        this.chart?.destroy();
        this.chart = null;
        if (this.props.loading || this.gauge.available === false || !this.canvasRef() || !window.Chart) {
            return;
        }
        const { min = 0, max = 100 } = this.gauge;
        const value = this.gauge.value ?? min;
        const clamped = Math.min(Math.max(value, min), max) - min;
        this.chart = new window.Chart(this.canvasRef(), {
            type: "doughnut",
            data: {
                datasets: [{ data: [clamped, max - min - clamped], backgroundColor: [this.color, "#e9ecef"], borderWidth: 0 }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                rotation: -90,
                circumference: 180,
                cutout: "70%",
                animation: false,
                plugins: { legend: { display: false }, tooltip: { enabled: false } },
            },
        });
    }

    onClick() {
        if (this.gauge.action) {
            this.action.doAction(this.gauge.action);
        }
    }
}
