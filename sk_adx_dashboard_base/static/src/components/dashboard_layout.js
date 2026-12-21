/** @odoo-module **/

import { Component, t, useProps } from "@odoo/owl";

/** Header (title, refresh, auto-refresh, filters slot) + responsive 12-column grid (default slot). */
export class DashboardLayout extends Component {
    static template = "sk_adx_dashboard_base.DashboardLayout";
    props = useProps({
        title: t.string(),
        loading: t.boolean().optional(),
        autoRefresh: t.number().optional(),
        lastUpdate: t.string().optional(),
        onRefresh: t.function(),
        onAutoRefresh: t.function(),
        slots: t.object(),
    });

    setup() {
        this.intervals = [0, 5, 15, 30];
    }

    onAutoRefreshChange(ev) {
        this.props.onAutoRefresh(parseInt(ev.target.value, 10));
    }
}
