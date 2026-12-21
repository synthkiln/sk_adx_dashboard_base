/** @odoo-module **/

/**
 * Steps shared by every dashboard tour: wait for the cards, change the period,
 * wait for the reload, click a KPI and check the drill-down list opens.
 * 16.0 tours click the trigger when a step has no `run`: check-only steps run nothing.
 * @param {string} kpiKey key of the KPI to click
 * @param {string} [view] selector of the drill-down view expected
 * @param {string} [period] period to select
 */
export function adxDashboardSteps(kpiKey, view = ".o_list_view", period = "this_year") {
    return [
        { content: "Dashboard loaded", trigger: ".o_adx_dashboard .o_adx_kpi_body[data-kpi]", run() {} },
        { content: "Change period", trigger: "select.o_adx_period", run: `text ${period}` },
        { content: "Reload finished", trigger: ".o_adx_refresh:not(:has(.fa-spin))", run() {} },
        { content: "Open KPI drill-down", trigger: `.o_adx_kpi_body[data-kpi='${kpiKey}']`, run: "click" },
        { content: "Drill-down view opened", trigger: view, run() {} },
        { content: "Breadcrumb back to dashboard", trigger: ".o_breadcrumb .o_back_button, .breadcrumb-item a", run() {} },
    ];
}
