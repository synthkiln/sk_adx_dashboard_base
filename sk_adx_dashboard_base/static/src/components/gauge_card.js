/** @odoo-module **/

import { Component, onWillStart, useEffect, useRef } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { CardBoundary } from "./card_boundary";
import { loadChartJs } from "./chart_card";
import { formatADXValue } from "./formatters";

const BAND_COLORS = { danger: "#dc3545", warning: "#ffc107", success: "#28a745", info: "#17a2b8" };

/** Half-doughnut gauge (OTD %, utilization %, OEE). Colour follows the band containing the value. */
export class GaugeCard extends Component {
    static template = "sk_adx_dashboard_base.GaugeCard";
    static components = { CardBoundary };
    static props = {
        gauge: { type: Object, optional: true },
        currencyId: { type: Number, optional: true },
        loading: { type: Boolean, optional: true },
    };

    setup() {
        this.action = useService("action");
        this.canvasRef = useRef("canvas");
        onWillStart(loadChartJs);
        useEffect(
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
        if (this.props.loading || this.gauge.available === false || !this.canvasRef.el || !window.Chart) {
            return;
        }
        const { min = 0, max = 100 } = this.gauge;
        const value = this.gauge.value ?? min;
        const clamped = Math.min(Math.max(value, min), max) - min;
        this.chart = new window.Chart(this.canvasRef.el, {
            type: "doughnut",
            data: {
                datasets: [{ data: [clamped, max - min - clamped], backgroundColor: [this.color, "#e9ecef"], borderWidth: 0 }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                // Chart.js 2.9 (16.0): angles in radians
                rotation: -Math.PI,
                circumference: Math.PI,
                cutoutPercentage: 70,
                animation: false,
                legend: { display: false },
                tooltips: { enabled: false },
            },
        });
    }

    onClick() {
        if (this.gauge.action) {
            this.action.doAction(this.gauge.action);
        }
    }
}
