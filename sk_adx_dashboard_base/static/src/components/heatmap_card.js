/** @odoo-module **/

import { Component } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { CardBoundary } from "./card_boundary";
import { formatADXValue } from "./formatters";

/**
 * Heatmap rendered as a coloured table (Chart.js core has no matrix chart).
 * Payload: `{labels: [column labels], rows: [{label, values: [], actions?: []}], format}`.
 */
export class HeatmapCard extends Component {
    static template = "sk_adx_dashboard_base.HeatmapCard";
    static components = { CardBoundary };
    static props = {
        heatmap: { type: Object, optional: true },
        currencyId: { type: Number, optional: true },
        loading: { type: Boolean, optional: true },
    };

    setup() {
        this.action = useService("action");
    }

    get heatmap() {
        return this.props.heatmap || {};
    }

    get max() {
        return Math.max(0, ...(this.heatmap.rows || []).flatMap((row) => row.values));
    }

    cellStyle(value) {
        const ratio = this.max ? value / this.max : 0;
        return `background-color: rgba(113, 75, 103, ${(0.08 + ratio * 0.82).toFixed(2)}); color: ${ratio > 0.5 ? "#fff" : "inherit"}`;
    }

    format(value) {
        return value ? formatADXValue(value, this.heatmap.format, this.props.currencyId) : "";
    }

    open(row, index) {
        const action = row.actions && row.actions[index];
        if (action) {
            this.action.doAction(action);
        }
    }
}
