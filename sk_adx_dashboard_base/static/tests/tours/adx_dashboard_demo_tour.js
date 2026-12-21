/** @odoo-module **/

import { registry } from "@web/core/registry";
import { adxDashboardSteps } from "./adx_dashboard_tour_utils";

registry.category("web_tour.tours").add("adx_dashboard_demo_tour", {
    url: "/odoo/action-sk_adx_dashboard_base.action_adx_dashboard_demo",
    steps: () => [
        { content: "Gauge rendered", trigger: ".o_adx_gauge canvas" },
        { content: "Table rendered", trigger: ".o_adx_table table" },
        ...adxDashboardSteps("new_contacts", ".o_kanban_view"),
    ],
});
