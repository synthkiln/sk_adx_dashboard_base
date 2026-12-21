/** @odoo-module **/

/**
 * Steps shared by every dashboard tour: wait for the cards, change the period,
 * wait for the reload, click a KPI and check the drill-down list opens.
 * Odoo 17: a step without `run` clicks its trigger, so checks are `isCheck`.
 * @param {string} kpiKey key of the KPI to click
 * @param {string} [view] selector of the drill-down view expected
 * @param {string} [period] period to select
 */
export function adxDashboardSteps(kpiKey, view = ".o_list_view", period = "this_year") {
    return [
        { content: "Dashboard loaded", trigger: ".o_adx_dashboard .o_adx_kpi_body[data-kpi]", isCheck: true },
        {
            content: "Change period",
            trigger: "select.o_adx_period",
            run() {
                const select = this.$anchor[0];
                select.value = period;
                select.dispatchEvent(new Event("change", { bubbles: true }));
            },
        },
        { content: "Reload finished", trigger: ".o_adx_refresh:not(:has(.fa-spin))", isCheck: true },
        { content: "Open KPI drill-down", trigger: `.o_adx_kpi_body[data-kpi='${kpiKey}']`, run: "click" },
        { content: "Drill-down view opened", trigger: view, isCheck: true },
        { content: "Breadcrumb back to dashboard", trigger: ".o_breadcrumb .o_back_button, .breadcrumb-item a", isCheck: true },
    ];
}
