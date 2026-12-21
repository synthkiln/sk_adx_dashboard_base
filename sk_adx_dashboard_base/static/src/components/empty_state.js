/** @odoo-module **/

import { Component } from "@odoo/owl";

export class EmptyState extends Component {
    static template = "sk_adx_dashboard_base.EmptyState";
    static props = {
        reason: { type: String, optional: true },
        error: { type: Boolean, optional: true },
    };
}
