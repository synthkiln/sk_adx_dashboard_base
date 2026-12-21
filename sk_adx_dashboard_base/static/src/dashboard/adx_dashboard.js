/** @odoo-module **/

import { Component, onWillStart, onWillUnmount, proxy, useProps } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { KeepLast } from "@web/core/utils/concurrency";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { session } from "@web/session";
import { CardErrorBoundary } from "../components/card_error_boundary";
import { DashboardLayout } from "../components/dashboard_layout";
import { EmptyState } from "../components/empty_state";
import { FilterBar } from "../components/filter_bar";
import { KpiCard } from "../components/kpi_card";
import { ChartCard } from "../components/chart_card";
import { GaugeCard } from "../components/gauge_card";
import { HeatmapCard } from "../components/heatmap_card";
import { TableCard } from "../components/table_card";

const DEFAULT_FILTERS = { period: "this_month", compare: "previous_period", company_ids: [] };

/**
 * Generic data-driven dashboard (client action). The action `params` give the service
 * model (`adx.dashboard.<domain>`) and the extra filters to show; the server returns the
 * cards and their layout, so a domain module only registers its tag (D-9).
 */
export class ADXDashboard extends Component {
    static template = "sk_adx_dashboard_base.ADXDashboard";
    static components = { CardErrorBoundary, DashboardLayout, EmptyState, FilterBar, KpiCard, ChartCard, GaugeCard, HeatmapCard, TableCard };
    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.keepLast = new KeepLast();
        const params = this.props.action.params || {};
        this.model = params.model;
        this.enabledFilters = params.filters || [];
        this.storageKey = `adx_dashboard:${session.db}:${user.userId}:${this.props.action.tag}`;
        this.state = proxy({
            filters: { ...DEFAULT_FILTERS, ...this.loadStored().filters },
            autoRefresh: this.loadStored().autoRefresh || 0,
            options: { companies: [] },
            data: null,
            loading: true,
            error: null,
            lastUpdate: "",
        });
        onWillStart(async () => {
            try {
                this.state.options = await this.orm.call(this.model, "get_filter_options", []);
            } catch (error) {
                this.state.error = error.data?.message || error.message;
                this.state.loading = false;
                return;
            }
            // not awaited: the card skeletons render while the data loads (R-14)
            this.load();
        });
        this.restartTimer();
        onWillUnmount(() => browser.clearInterval(this.timer));
    }

    get title() {
        return this.props.action.name || _t("Dashboard");
    }

    loadStored() {
        try {
            return JSON.parse(browser.localStorage.getItem(this.storageKey)) || {};
        } catch {
            return {};
        }
    }

    store() {
        try {
            browser.localStorage.setItem(
                this.storageKey,
                JSON.stringify({ filters: this.state.filters, autoRefresh: this.state.autoRefresh })
            );
        } catch {
            // storage unavailable (private mode...): filters are simply not remembered
        }
    }

    async load() {
        this.state.loading = true;
        try {
            // only the latest request may update the cards (R-13)
            this.state.data = await this.keepLast.add(
                this.orm.call(this.model, "get_dashboard_data", [this.state.filters])
            );
            this.state.error = null;
            this.state.lastUpdate = _t("Updated %s", new Date().toLocaleTimeString());
        } catch (error) {
            this.state.error = error.data?.message || error.message || _t("The dashboard could not be loaded.");
        } finally {
            this.state.loading = false;
        }
    }

    onFiltersChange(patch) {
        Object.assign(this.state.filters, patch);
        const { period, date_from, date_to } = this.state.filters;
        this.store();
        if (period === "custom" && !(date_from && date_to)) {
            return;
        }
        this.load();
    }

    onAutoRefresh(minutes) {
        this.state.autoRefresh = minutes;
        this.store();
        this.restartTimer();
    }

    restartTimer() {
        browser.clearInterval(this.timer);
        if (this.state.autoRefresh) {
            this.timer = browser.setInterval(() => this.load(), this.state.autoRefresh * 60000);
        }
    }

    get kpis() {
        return this.state.data?.kpis || Array.from({ length: 4 }, (_, i) => ({ key: `skeleton_${i}`, span: 3 }));
    }

    get blocks() {
        const data = this.state.data;
        if (!data) {
            return Array.from({ length: 4 }, (_, i) => ({ type: "chart", key: `skeleton_${i}`, span: 6, payload: {} }));
        }
        return data.meta.layout.map((item) => ({
            ...item,
            payload: (item.type === "table" ? data.tables : data.charts)[item.key],
        }));
    }

    get skeleton() {
        return Boolean(this.state.loading && !this.state.data);
    }

    get currencyId() {
        return this.state.data?.meta.currency_id;
    }
}

registry.category("actions").add("adx_dashboard_demo", ADXDashboard);
