odoo.define("adx_dashboard_demo_tour", function (require) {
"use strict";

var tour = require("web_tour.tour");
var utils = require("sk_adx_dashboard_base.tour_utils");

tour.register("adx_dashboard_demo_tour", {test: true, url: "/web#action=sk_adx_dashboard_base.action_adx_dashboard_demo"}, [
    { content: "Gauge rendered", trigger: ".o_adx_gauge canvas", run: function () {} },
    { content: "Table rendered", trigger: ".o_adx_table table tbody td", run: function () {} },
].concat(utils.steps("new_contacts", ".o_kanban_view")));
});
