/** @odoo-module **/

import { Component, signal, t, useProps } from "@odoo/owl";
import { useLayoutEffect } from "@web/owl2/utils";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { CardBoundary } from "./card_boundary";
import { formatADXValue } from "./formatters";

/**
 * KPI card: value, change vs comparison period (green/red by higherIsBetter),
 * optional target, 12-point sparkline, click -> server-built drill-down action.
 */
export class KpiCard extends Component {
    static template = "sk_adx_dashboard_base.KpiCard";
    static components = { CardBoundary };
    props = useProps({
        kpi: t.object().optional(),
        currencyId: t.number().optional(),
        loading: t.boolean().optional(),
    });

    setup() {
        this.action = useService("action");
        this.sparkRef = signal.ref();
        useLayoutEffect(
            () => {
                this.renderSparkline();
                return () => this.destroySparkline();
            },
            () => [this.props.kpi?.trend, this.props.loading]
        );
    }

    get kpi() {
        return this.props.kpi || {};
    }

    format(value, humanReadable = false) {
        return formatADXValue(value, this.kpi.format, this.props.currencyId, humanReadable);
    }

    formatSub(sub) {
        return formatADXValue(sub.value, sub.format || this.kpi.format, this.props.currencyId);
    }

    get deltaClass() {
        const delta = this.kpi.delta_pct;
        if (delta === null || delta === undefined || Math.abs(delta) < 0.05) {
            return "text-muted";
        }
        const good = delta > 0 === (this.kpi.higher_is_better !== false);
        return good ? "text-success" : "text-danger";
    }

    get deltaText() {
        const delta = this.kpi.delta_pct;
        if (delta === null || delta === undefined) {
            return "";
        }
        return `${delta > 0 ? "▲" : delta < 0 ? "▼" : ""} ${Math.abs(delta).toFixed(1)}%`;
    }

    get previousText() {
        return _t("vs %s", this.format(this.kpi.previous, true));
    }

    onClick() {
        if (this.kpi.action) {
            this.action.doAction(this.kpi.action);
        }
    }

    renderSparkline() {
        const trend = this.kpi.trend;
        if (!trend || !this.sparkRef() || !window.Chart) {
            return;
        }
        this.spark = new window.Chart(this.sparkRef(), {
            type: "line",
            data: {
                labels: trend.map((_, i) => i),
                datasets: [{ data: trend, borderWidth: 1.5, pointRadius: 0, tension: 0.3, fill: false }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                animation: false,
                events: [],
                plugins: { legend: { display: false }, tooltip: { enabled: false } },
                scales: { x: { display: false }, y: { display: false } },
            },
        });
    }

    destroySparkline() {
        this.spark?.destroy();
        this.spark = null;
    }
}
