/** @odoo-module **/

import { Component, onWillStart, signal, t, useProps } from "@odoo/owl";
import { useLayoutEffect } from "@web/owl2/utils";
import { loadBundle } from "@web/core/assets";
import { cookie } from "@web/core/browser/cookie";
import { getColor, hexToRGBA } from "@web/core/colors/colors";
import { useService } from "@web/core/utils/hooks";
import { CardBoundary } from "./card_boundary";
import { formatADXValue } from "./formatters";

export async function loadChartJs() {
    await loadBundle("web.chartjs_lib");
}

/** Line area colour: the palette colour at 15 % opacity (20.0 palettes use #RRGGBBAA colours). */
function transparent(color) {
    return /^#[0-9a-f]{6}/i.test(color) ? hexToRGBA(color.slice(0, 7), 0.15) : color;
}

export function colorAt(index, count) {
    return getColor(index, cookie.get("color_scheme") || "light", count);
}

/**
 * Chart.js wrapper. Types: bar, line, doughnut, stackedBar, combo (bar + line datasets),
 * funnel (sorted horizontal bar, Chart.js has no funnel). Clicking a point opens
 * `datasets[i].actions[j]` (or `datasets[i].action`) built by the server.
 */
export class ChartCard extends Component {
    static template = "sk_adx_dashboard_base.ChartCard";
    static components = { CardBoundary };
    props = useProps({
        chart: t.object().optional(),
        currencyId: t.number().optional(),
        loading: t.boolean().optional(),
    });

    setup() {
        this.action = useService("action");
        this.canvasRef = signal.ref();
        onWillStart(loadChartJs);
        useLayoutEffect(
            () => {
                this.renderChart();
                return () => this.chart?.destroy();
            },
            () => [this.props.chart, this.props.loading]
        );
    }

    get data() {
        return this.props.chart || {};
    }

    format(value) {
        return formatADXValue(value, this.data.format, this.props.currencyId, true);
    }

    get isEmpty() {
        return !(this.data.datasets || []).some((ds) => (ds.data || []).some((v) => v));
    }

    buildConfig() {
        const { type, labels = [], datasets = [] } = this.data;
        const pie = type === "doughnut";
        const chartType = { stackedBar: "bar", combo: "bar", funnel: "bar" }[type] || type;
        const usesY1 = datasets.some((ds) => ds.yAxisID === "y1");
        const chartDatasets = datasets.map((ds, i) => {
            const color = colorAt(i, datasets.length);
            const lineLike = (ds.type || chartType) === "line";
            const result = {
                label: ds.label,
                data: ds.data,
                type: ds.type,
                yAxisID: ds.yAxisID,
                stack: type === "stackedBar" ? "stack" : ds.stack,
                order: lineLike ? 0 : 1,
                borderWidth: lineLike ? 2 : 1,
                tension: 0.3,
                pointRadius: lineLike ? 2 : undefined,
            };
            if (pie) {
                result.backgroundColor = labels.map((_, j) => colorAt(j, labels.length));
            } else {
                result.backgroundColor = lineLike ? transparent(color) : color;
                result.borderColor = color;
            }
            return result;
        });
        const formatter = (value) => this.format(value);
        const datasetFormatter = (index) => (value) =>
            formatADXValue(value, datasets[index]?.format || this.data.format, this.props.currencyId, true);
        const y1Index = datasets.findIndex((ds) => ds.yAxisID === "y1");
        const options = {
            responsive: true,
            maintainAspectRatio: false,
            onClick: (event, elements) => this.onPointClick(elements),
            onHover: (event, elements) => {
                event.native.target.style.cursor = elements.length && this.actionFor(elements[0]) ? "pointer" : "default";
            },
            plugins: {
                legend: { display: pie || datasets.length > 1, position: pie ? "right" : "bottom" },
                tooltip: {
                    callbacks: {
                        label: (ctx) => {
                            const value = pie || type === "funnel" ? ctx.raw : ctx.parsed.y ?? ctx.parsed.x;
                            let text = `${ctx.dataset.label || ctx.label}: ${datasetFormatter(ctx.datasetIndex)(value)}`;
                            if (type === "funnel" && ctx.dataIndex > 0 && ctx.dataset.data[0]) {
                                text += ` (${((ctx.raw / ctx.dataset.data[0]) * 100).toFixed(1)}%)`;
                            }
                            return text;
                        },
                    },
                },
            },
        };
        if (!pie) {
            const valueAxis = { beginAtZero: true, ticks: { callback: formatter }, stacked: type === "stackedBar" };
            options.scales = type === "funnel"
                ? { x: valueAxis, y: { grid: { display: false } } }
                : { x: { stacked: type === "stackedBar", grid: { display: false } }, y: valueAxis };
            if (usesY1) {
                options.scales.y1 = {
                    position: "right",
                    beginAtZero: true,
                    grid: { display: false },
                    ticks: { callback: datasetFormatter(y1Index) },
                };
            }
            if (type === "funnel") {
                options.indexAxis = "y";
            }
        }
        return { type: chartType, data: { labels, datasets: chartDatasets }, options };
    }

    renderChart() {
        this.chart?.destroy();
        this.chart = null;
        if (this.props.loading || this.data.available === false || !this.canvasRef() || !window.Chart) {
            return;
        }
        this.chart = new window.Chart(this.canvasRef(), this.buildConfig());
    }

    actionFor(element) {
        const dataset = (this.data.datasets || [])[element.datasetIndex] || {};
        return (dataset.actions && dataset.actions[element.index]) || dataset.action || this.data.action;
    }

    onPointClick(elements) {
        const action = elements.length && this.actionFor(elements[0]);
        if (action) {
            this.action.doAction(action);
        }
    }
}
