odoo.define('sk_adx_dashboard_base.tour_utils', function () {
"use strict";

/**
 * Steps shared by every dashboard tour: wait for the cards, change the period, wait for the
 * reload, click a KPI and check the drill-down view opens.
 */
function steps(kpiKey, view, period) {
    view = view || '.o_list_view';
    period = period || 'this_year';
    return [
        {content: "Dashboard loaded", trigger: ".o_adx_dashboard .o_adx_kpi_body[data-kpi]", run: function () {}},
        {content: "Charts drawn", trigger: ".o_adx_dashboard .o_adx_kpi_body[data-kpi]", run: function () {
            if (!window.Chart) {
                throw new Error("Chart.js is not loaded: the dashboard charts stay blank");
            }
        }},
        {content: "Change period", trigger: "select.o_adx_period", run: "text " + period},
        {content: "Reload finished", trigger: ".o_adx_refresh:not(:has(.fa-spin))", run: function () {}},
        {content: "Open KPI drill-down", trigger: ".o_adx_kpi_body[data-kpi='" + kpiKey + "']", run: "click"},
        {content: "Drill-down view opened", trigger: view, run: function () {}},
    ];
}

return {steps: steps};
});
