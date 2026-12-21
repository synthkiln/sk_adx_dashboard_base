/** @odoo-module **/

import { Component, t, useProps } from "@odoo/owl";

export class EmptyState extends Component {
    static template = "sk_adx_dashboard_base.EmptyState";
    props = useProps({
        reason: t.string().optional(),
        error: t.boolean().optional(),
    });
}
