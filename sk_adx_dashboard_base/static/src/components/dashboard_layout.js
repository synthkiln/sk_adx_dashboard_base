/** @odoo-module **/

import { Component } from "@odoo/owl";

/** Header (title, refresh, auto-refresh, filters slot) + responsive 12-column grid (default slot). */
export class DashboardLayout extends Component {
    static template = "sk_adx_dashboard_base.DashboardLayout";
    static props = {
        title: String,
        loading: { type: Boolean, optional: true },
        autoRefresh: { type: Number, optional: true },
        lastUpdate: { type: String, optional: true },
        onRefresh: Function,
        onAutoRefresh: Function,
        slots: Object,
    };

    setup() {
        this.intervals = [0, 5, 15, 30];
    }

    onAutoRefreshChange(ev) {
        this.props.onAutoRefresh(parseInt(ev.target.value, 10));
    }
}
