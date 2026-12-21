/** @odoo-module **/

import tour from "web_tour.tour";
import { adxDashboardSteps } from "./adx_dashboard_tour_utils";

tour.register("adx_dashboard_demo_tour", { test: true, url: "/web#action=sk_adx_dashboard_base.action_adx_dashboard_demo" }, [
    { content: "Gauge rendered", trigger: ".o_adx_gauge canvas", run() {} },
    { content: "Table rendered", trigger: ".o_adx_table table", run() {} },
    ...adxDashboardSteps("new_contacts", ".o_kanban_view"),
]);
