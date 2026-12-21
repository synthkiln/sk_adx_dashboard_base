/** @odoo-module **/

import { Component, onWillStart, useEffect, useRef } from "@odoo/owl";
import { loadJS } from "@web/core/assets";
import { useService } from "@web/core/utils/hooks";
import { getColor, hexToRGBA } from "@web/views/graph/colors";
import { CardBoundary } from "./card_boundary";
import { formatADXValue } from "./formatters";

/** 16.0 ships Chart.js 2.9 as a plain library (no ``web.chartjs_lib`` bundle). */
export async function loadChartJs() {
    await loadJS("/web/static/lib/Chart/Chart.js");
}

export function colorAt(index) {
    return getColor(index);
}

/**
 * Chart.js wrapper. Types: bar, line, doughnut, stackedBar, combo (bar + line datasets),
 * funnel (sorted horizontal bar, Chart.js has no funnel). Clicking a point opens
 * `datasets[i].actions[j]` (or `datasets[i].action`) built by the server.
 */
export class ChartCard extends Component {
    static template = "sk_adx_dashboard_base.ChartCard";
    static components = { CardBoundary };
    static props = {
        chart: { type: Object, optional: true },
        currencyId: { type: Number, optional: true },
        loading: { type: Boolean, optional: true },
    };

    setup() {
        this.action = useService("action");
        this.canvasRef = useRef("canvas");
        onWillStart(loadChartJs);
        useEffect(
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

    /** Chart.js 2.9 configuration (16.0). */
    buildConfig() {
        const { type, labels = [], datasets = [] } = this.data;
        const pie = type === "doughnut";
        const chartType = { stackedBar: "bar", combo: "bar", funnel: "horizontalBar" }[type] || type;
        const usesY1 = datasets.some((ds) => ds.yAxisID === "y1");
        const chartDatasets = datasets.map((ds, i) => {
            const color = colorAt(i);
            const lineLike = (ds.type || chartType) === "line";
            const result = {
                label: ds.label,
                data: ds.data,
                type: ds.type,
                stack: type === "stackedBar" ? "stack" : ds.stack,
                order: lineLike ? 0 : 1,
                borderWidth: lineLike ? 2 : 1,
                lineTension: 0.3,
                fill: false,
                pointRadius: lineLike ? 2 : undefined,
            };
            if (!pie && type !== "funnel") {
                result.yAxisID = ds.yAxisID || "y";
            }
            if (pie) {
                result.backgroundColor = labels.map((_, j) => colorAt(j));
            } else {
                result.backgroundColor = lineLike ? hexToRGBA(color, 0.15) : color;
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
            onClick: (event) => this.onPointClick(this.chart.getElementAtEvent(event)),
            onHover: (event, elements) => {
                const target = event.target || event.native?.target;
                if (target) {
                    target.style.cursor = elements.length && this.actionFor(elements[0]) ? "pointer" : "default";
                }
            },
            legend: { display: pie || datasets.length > 1, position: pie ? "right" : "bottom" },
            tooltips: {
                callbacks: {
                    label: (item, data) => {
                        const dataset = data.datasets[item.datasetIndex];
                        const value = dataset.data[item.index];
                        const label = dataset.label || data.labels[item.index];
                        let text = `${label}: ${datasetFormatter(item.datasetIndex)(value)}`;
                        if (type === "funnel" && item.index > 0 && dataset.data[0]) {
                            text += ` (${((value / dataset.data[0]) * 100).toFixed(1)}%)`;
                        }
                        return text;
                    },
                },
            },
        };
        if (!pie) {
            const valueAxis = {
                ticks: { beginAtZero: true, callback: formatter },
                stacked: type === "stackedBar",
            };
            if (type === "funnel") {
                options.scales = { xAxes: [valueAxis], yAxes: [{ gridLines: { display: false } }] };
            } else {
                const yAxes = [{ id: "y", ...valueAxis }];
                if (usesY1) {
                    yAxes.push({
                        id: "y1",
                        position: "right",
                        gridLines: { display: false },
                        ticks: { beginAtZero: true, callback: datasetFormatter(y1Index) },
                    });
                }
                options.scales = {
                    xAxes: [{ stacked: type === "stackedBar", gridLines: { display: false } }],
                    yAxes,
                };
            }
        }
        return { type: chartType, data: { labels, datasets: chartDatasets }, options };
    }

    renderChart() {
        this.chart?.destroy();
        this.chart = null;
        if (this.props.loading || this.data.available === false || !this.canvasRef.el || !window.Chart) {
            return;
        }
        this.chart = new window.Chart(this.canvasRef.el, this.buildConfig());
    }

    actionFor(element) {
        // Chart.js 2.9 elements expose _datasetIndex / _index
        const dataset = (this.data.datasets || [])[element._datasetIndex] || {};
        return (dataset.actions && dataset.actions[element._index]) || dataset.action || this.data.action;
    }

    onPointClick(elements) {
        const action = elements.length && this.actionFor(elements[0]);
        if (action) {
            this.action.doAction(action);
        }
    }
}
