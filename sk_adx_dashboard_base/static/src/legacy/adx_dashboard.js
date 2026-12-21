odoo.define('sk_adx_dashboard_base.ADXDashboard', function (require) {
"use strict";

/**
 * Generic data-driven dashboard (legacy client action, Odoo 10-15).
 * The action ``params`` give the service model (``adx.dashboard.<domain>``) and the extra
 * filters to show; the server returns the cards and their layout, so a domain module only
 * registers its tag. Written in ES5 so it runs unchanged from 10.0 to 15.0.
 */
var Widget = require('web.Widget');  // 11.0: no web.AbstractAction (client actions are widgets)
var ajax = require('web.ajax');
var core = require('web.core');
var session = require('web.session');
var framework = require('web.framework');
var format = require('sk_adx_dashboard_base.format');

var _t = core._t;
var _lt = core._lt;
var QWeb = core.qweb;

var PERIODS = [
    ['today', _lt("Today")], ['this_week', _lt("This week")], ['this_month', _lt("This month")],
    ['this_quarter', _lt("This quarter")], ['this_year', _lt("This year")],
    ['last_12_months', _lt("Last 12 months")], ['custom', _lt("Custom")],
];
var COMPARES = [
    ['previous_period', _lt("Previous period")], ['last_year', _lt("Same period last year")],
    ['none', _lt("No comparison")],
];
var EXTRA_LABELS = {
    user_ids: _lt("Salespersons"), team_ids: _lt("Sales teams"),
    warehouse_ids: _lt("Warehouses"), categ_ids: _lt("Product categories"),
};
var COLORS = ['#1f77b4', '#ff7f0e', '#aec7e8', '#ffbb78', '#2ca02c', '#98df8a', '#d62728', '#ff9896',
              '#9467bd', '#c5b0d5', '#8c564b', '#c49c94', '#e377c2', '#f7b6d2', '#7f7f7f', '#c7c7c7'];
var BAND_COLORS = {danger: '#dc3545', warning: '#ffc107', success: '#28a745', info: '#17a2b8'};
var DEFAULT_FILTERS = {period: 'this_month', compare: 'previous_period', company_ids: []};

function rgba(hex, alpha) {
    var value = parseInt(hex.slice(1), 16);
    return 'rgba(' + (value >> 16) + ',' + ((value >> 8) & 255) + ',' + (value & 255) + ',' + alpha + ')';
}

var ADXDashboard = Widget.extend({
    template: 'sk_adx_dashboard_base.Dashboard',
    events: {
        'change .o_adx_period': '_onPeriod',
        'change .o_adx_date_from': '_onDate',
        'change .o_adx_date_to': '_onDate',
        'change .o_adx_compare': '_onCompare',
        'change .o_adx_auto_refresh': '_onAutoRefresh',
        'click .o_adx_refresh': '_onRefresh',
        'click .o_adx_multi_option': '_onMultiOption',
        'click .o_adx_multi_clear': '_onMultiClear',
        'click .o_adx_multi_toggle': '_onMultiToggle',
        'click .o_adx_kpi_body': '_onKpi',
        'click .o_adx_gauge_body': '_onGauge',
        'click .o_adx_heat_cell': '_onHeatCell',
        'click .o_adx_sortable': '_onSort',
        'click .o_adx_show_all': '_onShowAll',
        'click .o_adx_row_button': '_onRowButton',
        'click .o_adx_table_row': '_onRow',
        'click .o_adx_export': '_onExport',
    },

    init: function (parent, action) {
        this._super.apply(this, arguments);
        var params = action.params || {};
        this.title = action.name || _t("Dashboard");
        this.model = params.model;
        this.enabledFilters = params.filters || [];
        this.storageKey = 'adx_dashboard:' + session.db + ':' + session.uid + ':' + action.tag;
        var stored = this._loadStored();
        this.filters = _.extend({}, DEFAULT_FILTERS, stored.filters || {});
        this.autoRefresh = stored.autoRefresh || 0;
        this.options = {companies: []};
        this.data = null;
        this.loading = true;
        this.error = null;
        this.lastUpdate = '';
        this.tables = {};  // key -> {sortBy, asc, showAll}
        this.charts = [];
        this.openMulti = null;
        this.requestId = 0;
        this.periods = PERIODS;
        this.compares = COMPARES;
        this.intervals = [0, 5, 15, 30];
    },

    willStart: function () {
        var self = this;
        return $.when(this._super.apply(this, arguments), this._loadChartJs()).then(function () {
            return self._call('get_filter_options', []).then(function (options) {
                self.options = options;
            }, function (error) {
                self.error = self._errorMessage(error);
                self.loading = false;
            });
        });
    },

    start: function () {
        var self = this;
        return $.when(this._super.apply(this, arguments)).then(function () {
            self._render();
            if (!self.error) {
                self.load();  // not awaited: the card skeletons show while the data loads
            }
            self._restartTimer();
        });
    },

    destroy: function () {
        clearInterval(this.timer);
        this._destroyCharts();
        this._super.apply(this, arguments);
    },

    // ------------------------------------------------------------------ data
    _rpc: function (params) {
        // 10.0 widgets have no _rpc (11.0+): call_kw through the widget rpc
        return this.rpc('/web/dataset/call_kw/' + params.model + '/' + params.method, {
            model: params.model, method: params.method, args: params.args || [],
            kwargs: _.extend({context: session.user_context}, params.kwargs || {}),
        });
    },

    _call: function (method, args) {
        return this._rpc({model: this.model, method: method, args: args});
    },

    _loadChartJs: function () {
        // 12.0 does not ship Chart.js: the module bundles Chart.js 2.9 (MIT)
        return window.Chart ? $.when() : ajax.loadJS('/sk_adx_dashboard_base/static/lib/Chart/Chart.js');
    },

    _errorMessage: function (error) {
        var data = error && (error.message || error.data);
        if (data && data.data && data.data.message) {
            return data.data.message;
        }
        return (data && data.message) || _t("The dashboard could not be loaded.");
    },

    load: function () {
        var self = this;
        var requestId = ++this.requestId;
        this.loading = true;
        this._renderHeader();
        return this._call('get_dashboard_data', [this.filters]).then(function (data) {
            if (requestId !== self.requestId) {
                return;  // only the latest request updates the cards
            }
            self.data = data;
            self.error = null;
            self.lastUpdate = _.str.sprintf(_t("Updated %s"), new Date().toLocaleTimeString());
        }, function (error, event) {
            if (event && event.preventDefault) {
                event.preventDefault();
            }
            if (requestId === self.requestId) {
                self.error = self._errorMessage(error);
            }
        }).then(done, done);
        function done() {
            if (requestId === self.requestId) {
                self.loading = false;
                self._render();
            }
        }
    },

    _loadStored: function () {
        try {
            return JSON.parse(window.localStorage.getItem(this.storageKey)) || {};
        } catch (e) {
            return {};
        }
    },

    _store: function () {
        try {
            window.localStorage.setItem(this.storageKey, JSON.stringify({filters: this.filters, autoRefresh: this.autoRefresh}));
        } catch (e) {
            // storage unavailable: the filters are simply not remembered
        }
    },

    _restartTimer: function () {
        var self = this;
        clearInterval(this.timer);
        if (this.autoRefresh) {
            this.timer = setInterval(function () { self.load(); }, this.autoRefresh * 60000);
        }
    },

    _changeFilters: function (patch) {
        _.extend(this.filters, patch);
        this._store();
        if (this.filters.period === 'custom' && !(this.filters.date_from && this.filters.date_to)) {
            this._render();
            return;
        }
        this.load();
    },

    // ------------------------------------------------------------------ view helpers (templates)
    format: function (value, fmt, humanReadable) {
        return format.value(value, fmt, this.data && this.data.meta.currency_id, humanReadable);
    },

    kpis: function () {
        if (!this.data) {
            return _.map(_.range(4), function (i) { return {key: 'skeleton_' + i, span: 3, skeleton: true}; });
        }
        return this.data.kpis;
    },

    blocks: function () {
        var data = this.data;
        if (!data) {
            return _.map(_.range(4), function (i) {
                return {type: 'chart', key: 'skeleton_' + i, span: 6, payload: {}, skeleton: true};
            });
        }
        return _.map(data.meta.layout, function (item) {
            return _.extend({}, item, {payload: (item.type === 'table' ? data.tables : data.charts)[item.key] || {}});
        });
    },

    multiFilters: function () {
        var self = this;
        var result = [];
        if ((this.options.companies || []).length > 1) {
            result.push({key: 'company_ids', label: _t("Companies"), options: this.options.companies});
        }
        _.each(this.enabledFilters, function (key) {
            if ((self.options[key] || []).length) {
                result.push({key: key, label: String(EXTRA_LABELS[key]), options: self.options[key]});
            }
        });
        return result;
    },

    selectedLabel: function (filter) {
        var selected = this.filters[filter.key] || [];
        if (!selected.length) {
            return filter.label;
        }
        if (selected.length === 1) {
            var option = _.findWhere(filter.options, {id: selected[0]});
            return option ? option.name : filter.label;
        }
        return filter.label + ' (' + selected.length + ')';
    },

    isSelected: function (key, id) {
        return _.contains(this.filters[key] || [], id);
    },

    kpiDelta: function (kpi) {
        var delta = kpi.delta_pct;
        if (delta === null || delta === undefined) {
            return {text: '', cls: 'text-muted'};
        }
        var cls = 'text-muted';
        if (Math.abs(delta) >= 0.05) {
            cls = (delta > 0) === (kpi.higher_is_better !== false) ? 'text-success' : 'text-danger';
        }
        return {text: (delta > 0 ? '▲' : delta < 0 ? '▼' : '') + ' ' + Math.abs(delta).toFixed(1) + '%', cls: cls};
    },

    vsText: function (kpi) {
        return _.str.sprintf(_t("vs %s"), this.format(kpi.previous, kpi.format, true));
    },

    tableRows: function (table) {
        var state = this.tables[table.key] || {};
        var rows = (table.rows || []).slice();
        if (state.sortBy) {
            rows.sort(function (a, b) {
                var x = a[state.sortBy], y = b[state.sortBy];
                x = x === null || x === undefined ? '' : x;
                y = y === null || y === undefined ? '' : y;
                var cmp = typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y));
                return state.asc ? cmp : -cmp;
            });
        }
        return state.showAll ? rows : rows.slice(0, table.limit || 10);
    },

    tableState: function (table) {
        return this.tables[table.key] || {};
    },

    hasButtons: function (table) {
        return _.some(table.rows || [], function (row) { return row._button; });
    },

    isText: function (column) {
        return column.format === 'char' || column.format === 'date';
    },

    heatStyle: function (heatmap, value) {
        var max = 0;
        _.each(heatmap.rows || [], function (row) { max = Math.max.apply(null, [max].concat(row.values)); });
        var ratio = max ? value / max : 0;
        return 'background-color: rgba(113, 75, 103, ' + (0.08 + ratio * 0.82).toFixed(2) + '); color: ' +
            (ratio > 0.5 ? '#fff' : 'inherit');
    },

    on_attach_callback: function () {
        if (this._super) {
            this._super.apply(this, arguments);
        }
        this._destroyCharts();
        this._drawCharts();
    },

    // ------------------------------------------------------------------ rendering
    _render: function () {
        this._destroyCharts();
        this.$el.html(QWeb.render('sk_adx_dashboard_base.DashboardBody', {widget: this}));
        this._drawCharts();
    },

    _renderHeader: function () {
        this.$('.o_adx_refresh .fa').toggleClass('fa-spin', this.loading);
    },

    _destroyCharts: function () {
        _.each(this.charts, function (chart) { chart.destroy(); });
        this.charts = [];
    },

    _drawCharts: function () {
        var self = this;
        // the data arrive asynchronously: a chart laid out before the action is in the DOM has no size,
        // and Chart.js 2.x then recurses in its layout until the stack overflows (on_attach_callback draws)
        if (!window.Chart || !this.data || !$.contains(document.documentElement, this.el)) {
            return;
        }
        this.$('canvas[data-spark]').each(function () {
            var kpi = _.findWhere(self.data.kpis, {key: this.getAttribute('data-spark')});
            if (kpi && kpi.trend) {
                self.charts.push(new window.Chart(this, {
                    type: 'line',
                    data: {labels: _.range(kpi.trend.length), datasets: [{data: kpi.trend, borderWidth: 1.5,
                        pointRadius: 0, lineTension: 0.3, fill: false, borderColor: COLORS[0]}]},
                    options: {responsive: true, maintainAspectRatio: false, animation: false, events: [],
                              legend: {display: false}, tooltips: {enabled: false},
                              scales: {xAxes: [{display: false}], yAxes: [{display: false}]}},
                }));
            }
        });
        this.$('canvas[data-chart]').each(function () {
            var chart = self.data.charts[this.getAttribute('data-chart')];
            if (chart && chart.available !== false) {
                self.charts.push(chart.type === 'gauge' ? self._gauge(this, chart) : self._chart(this, chart));
            }
        });
    },

    _gauge: function (canvas, gauge) {
        var min = gauge.min || 0, max = gauge.max === undefined ? 100 : gauge.max;
        var value = gauge.value === null || gauge.value === undefined ? min : gauge.value;
        var clamped = Math.min(Math.max(value, min), max) - min;
        var color = '#e9ecef';
        if (gauge.value !== null && gauge.value !== undefined) {
            var band = _.find(gauge.bands || [], function (b) { return value <= b.to; });
            color = BAND_COLORS[band && band.color] || BAND_COLORS.info;
        }
        return new window.Chart(canvas, {
            type: 'doughnut',
            data: {datasets: [{data: [clamped, max - min - clamped], backgroundColor: [color, '#e9ecef'], borderWidth: 0}]},
            options: {responsive: true, maintainAspectRatio: false, rotation: -Math.PI, circumference: Math.PI,
                      cutoutPercentage: 70, animation: false, legend: {display: false}, tooltips: {enabled: false}},
        });
    },

    _chart: function (canvas, data) {
        var self = this;
        var type = data.type, labels = data.labels || [], datasets = data.datasets || [];
        var currencyId = this.data.meta.currency_id;
        var pie = type === 'doughnut';
        var chartType = {stackedBar: 'bar', combo: 'bar', funnel: 'horizontalBar'}[type] || type;
        var usesY1 = _.some(datasets, function (ds) { return ds.yAxisID === 'y1'; });
        var chartDatasets = _.map(datasets, function (ds, i) {
            var color = COLORS[i % COLORS.length];
            var lineLike = (ds.type || chartType) === 'line';
            var result = {label: ds.label, data: ds.data, type: ds.type,
                          stack: type === 'stackedBar' ? 'stack' : ds.stack, order: lineLike ? 0 : 1,
                          borderWidth: lineLike ? 2 : 1, lineTension: 0.3, fill: false,
                          pointRadius: lineLike ? 2 : undefined};
            if (!pie && type !== 'funnel') {
                result.yAxisID = ds.yAxisID || 'y';
            }
            if (pie) {
                result.backgroundColor = _.map(labels, function (label, j) { return COLORS[j % COLORS.length]; });
            } else {
                result.backgroundColor = lineLike ? rgba(color, 0.15) : color;
                result.borderColor = color;
            }
            return result;
        });
        var datasetFormat = function (index) {
            return function (value) {
                return format.value(value, (datasets[index] || {}).format || data.format, currencyId, true);
            };
        };
        var chart;
        var options = {
            responsive: true,
            maintainAspectRatio: false,
            onClick: function (event) {
                var elements = chart.getElementAtEvent(event);
                var action = elements.length && self._pointAction(data, elements[0]);
                if (action) {
                    self.do_action(action);
                }
            },
            hover: {onHover: function (event, elements) {
                event.target.style.cursor = elements && elements.length && self._pointAction(data, elements[0]) ? 'pointer' : 'default';
            }},
            legend: {display: pie || datasets.length > 1, position: pie ? 'right' : 'bottom'},
            tooltips: {callbacks: {label: function (item, chartData) {
                var dataset = chartData.datasets[item.datasetIndex];
                var value = dataset.data[item.index];
                var text = (dataset.label || chartData.labels[item.index]) + ': ' + datasetFormat(item.datasetIndex)(value);
                if (type === 'funnel' && item.index > 0 && dataset.data[0]) {
                    text += ' (' + (value / dataset.data[0] * 100).toFixed(1) + '%)';
                }
                return text;
            }}},
        };
        if (!pie) {
            var valueAxis = {ticks: {beginAtZero: true, callback: datasetFormat(0)}, stacked: type === 'stackedBar'};
            if (type === 'funnel') {
                options.scales = {xAxes: [valueAxis], yAxes: [{gridLines: {display: false}}]};
            } else {
                var yAxes = [_.extend({id: 'y'}, valueAxis)];
                if (usesY1) {
                    var y1 = _.findIndex(datasets, function (ds) { return ds.yAxisID === 'y1'; });
                    yAxes.push({id: 'y1', position: 'right', gridLines: {display: false},
                                ticks: {beginAtZero: true, callback: datasetFormat(y1)}});
                }
                options.scales = {xAxes: [{stacked: type === 'stackedBar', gridLines: {display: false}}], yAxes: yAxes};
            }
        }
        chart = new window.Chart(canvas, {type: chartType, data: {labels: labels, datasets: chartDatasets}, options: options});
        return chart;
    },

    _pointAction: function (data, element) {
        var dataset = (data.datasets || [])[element._datasetIndex] || {};
        return (dataset.actions && dataset.actions[element._index]) || dataset.action || data.action;
    },

    // ------------------------------------------------------------------ handlers
    _onPeriod: function (ev) {
        this._changeFilters({period: ev.currentTarget.value});
    },
    _onDate: function (ev) {
        var patch = {};
        patch[$(ev.currentTarget).hasClass('o_adx_date_from') ? 'date_from' : 'date_to'] = ev.currentTarget.value;
        this._changeFilters(patch);
    },
    _onCompare: function (ev) {
        this._changeFilters({compare: ev.currentTarget.value});
    },
    _onAutoRefresh: function (ev) {
        this.autoRefresh = parseInt(ev.currentTarget.value, 10) || 0;
        this._store();
        this._restartTimer();
    },
    _onRefresh: function () {
        this.load();
    },
    _onMultiToggle: function (ev) {
        var key = $(ev.currentTarget).data('key');
        this.openMulti = this.openMulti === key ? null : key;
        this.$('.o_adx_multi_menu').addClass('o_hidden');
        if (this.openMulti) {
            this.$('.o_adx_multi_menu[data-key="' + key + '"]').removeClass('o_hidden');
        }
    },
    _onMultiOption: function (ev) {
        var $option = $(ev.currentTarget);
        var key = $option.data('key'), id = $option.data('id');
        var selected = (this.filters[key] || []).slice();
        var index = selected.indexOf(id);
        if (index >= 0) {
            selected.splice(index, 1);
        } else {
            selected.push(id);
        }
        var patch = {};
        patch[key] = selected;
        this._changeFilters(patch);
    },
    _onMultiClear: function (ev) {
        var patch = {};
        patch[$(ev.currentTarget).data('key')] = [];
        this.openMulti = null;
        this._changeFilters(patch);
    },
    _onKpi: function (ev) {
        var kpi = this.data && _.findWhere(this.data.kpis, {key: $(ev.currentTarget).data('kpi')});
        if (kpi && kpi.action) {
            this.do_action(kpi.action);
        }
    },
    _onGauge: function (ev) {
        var gauge = this.data && this.data.charts[$(ev.currentTarget).data('chart')];
        if (gauge && gauge.action) {
            this.do_action(gauge.action);
        }
    },
    _onHeatCell: function (ev) {
        var $cell = $(ev.currentTarget);
        var heatmap = this.data.charts[$cell.data('chart')];
        var row = heatmap.rows[$cell.data('row')];
        var action = row.actions && row.actions[$cell.data('col')];
        if (action) {
            this.do_action(action);
        }
    },
    _onSort: function (ev) {
        var $th = $(ev.currentTarget);
        var key = $th.data('table'), column = $th.data('column');
        var state = this.tables[key] = this.tables[key] || {};
        state.asc = state.sortBy === column ? !state.asc : false;
        state.sortBy = column;
        this._render();
    },
    _onShowAll: function (ev) {
        var key = $(ev.currentTarget).data('table');
        var state = this.tables[key] = this.tables[key] || {};
        state.showAll = !state.showAll;
        this._render();
    },
    _rowOf: function ($el) {
        var key = $el.closest('[data-table]').data('table');
        var table = this.data.tables[key];
        return this.tableRows(table)[$el.closest('tr').data('row')];
    },
    _onRow: function (ev) {
        var row = this._rowOf($(ev.currentTarget));
        if (row && row._action) {
            this.do_action(row._action);
        }
    },
    _onRowButton: function (ev) {
        ev.stopPropagation();
        var self = this;
        var button = this._rowOf($(ev.currentTarget))._button;
        return this._rpc({model: button.model, method: button.method, args: [[button.res_id]]}).then(function (result) {
            if (result && typeof result === 'object' && result.type) {
                return self.do_action(result);
            }
        }).then(function () {
            return self.load();
        });
    },
    _onExport: function (ev) {
        var table = this.data.tables[$(ev.currentTarget).data('table')];
        var columns = table.columns || [];
        var rows = _.map(table.rows || [], function (row) {
            var result = {};
            _.each(columns, function (c) { result[c.name] = row[c.name] === undefined ? null : row[c.name]; });
            return result;
        });
        framework.blockUI();
        session.get_file({
            url: '/adx_dashboard/export_xlsx',
            data: {data: JSON.stringify({title: table.title, columns: columns, rows: rows})},
            complete: framework.unblockUI,
            error: function () { framework.unblockUI(); },
        });
    },
});

core.action_registry.add('adx_dashboard_demo', ADXDashboard);
return ADXDashboard;
});

odoo.define('sk_adx_dashboard_base.format', function (require) {
"use strict";

/** Dashboard values: percent values come from the server as 0-100. */
var core = require('web.core');
var session = require('web.session');
var _t = core._t;

function number(value, digits) {
    var params = core._t.database.parameters;
    var parts = Math.abs(value).toFixed(digits).split('.');
    parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, params.thousands_sep || ',');
    return (value < 0 ? '-' : '') + parts.join(params.decimal_point || '.');
}

function human(value) {
    var abs = Math.abs(value);
    var units = [[1e9, 'G'], [1e6, 'M'], [1e3, 'k']];
    for (var i = 0; i < units.length; i++) {
        if (abs >= units[i][0]) {
            return number(value / units[i][0], 1) + units[i][1];
        }
    }
    return number(value, value % 1 === 0 ? 0 : 1);
}

function value(v, format, currencyId, humanReadable) {
    if (v === null || v === undefined || v === false) {
        return '–';
    }
    switch (format) {
        case 'monetary':
            var currency = (session.currencies || {})[currencyId];
            var text = humanReadable ? human(v) : number(v, 0);
            if (!currency) {
                return text;
            }
            return currency.position === 'after' ? text + ' ' + currency.symbol : currency.symbol + ' ' + text;
        case 'percent':
            return number(v, 1) + '%';
        case 'days':
            return _.str.sprintf(_t("%s days"), number(v, 1));
        case 'hours':
            return _.str.sprintf(_t("%s h"), number(v, 1));
        case 'number':
            return humanReadable ? human(v) : number(v, v % 1 === 0 ? 0 : 1);
        default:
            return String(v);
    }
}

return {value: value, number: number};
});
