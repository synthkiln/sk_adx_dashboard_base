/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { download } from "@web/core/network/download";
import { useService } from "@web/core/utils/hooks";
import { CardBoundary } from "./card_boundary";
import { formatADXValue } from "./formatters";

/** Top-N table: client-side sort, show all, row click -> record, XLSX export. */
export class TableCard extends Component {
    static template = "sk_adx_dashboard_base.TableCard";
    static components = { CardBoundary };
    static props = {
        table: { type: Object, optional: true },
        currencyId: { type: Number, optional: true },
        loading: { type: Boolean, optional: true },
        onRefresh: { type: Function, optional: true },
    };

    setup() {
        this.action = useService("action");
        this.orm = useService("orm");
        this.state = useState({ sortBy: null, asc: false, showAll: false });
    }

    get table() {
        return this.props.table || {};
    }

    get rows() {
        const rows = [...(this.table.rows || [])];
        const { sortBy, asc } = this.state;
        if (sortBy) {
            rows.sort((a, b) => {
                const x = a[sortBy] ?? "";
                const y = b[sortBy] ?? "";
                const cmp = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y));
                return asc ? cmp : -cmp;
            });
        }
        return this.state.showAll ? rows : rows.slice(0, this.table.limit || 10);
    }

    get hasMore() {
        return (this.table.rows || []).length > (this.table.limit || 10);
    }

    format(value, column) {
        return formatADXValue(value, column.format, this.props.currencyId);
    }

    sort(column) {
        this.state.asc = this.state.sortBy === column.name ? !this.state.asc : false;
        this.state.sortBy = column.name;
    }

    toggleShowAll() {
        this.state.showAll = !this.state.showAll;
    }

    openRow(row) {
        if (row._action) {
            this.action.doAction(row._action);
        }
    }

    get hasButtons() {
        return (this.table.rows || []).some((row) => row._button);
    }

    async onButton(row) {
        const { model, method, res_id } = row._button;
        const result = await this.orm.call(model, method, [[res_id]]);
        if (result && typeof result === "object" && result.type) {
            await this.action.doAction(result);
        }
        await this.props.onRefresh?.();
    }

    async export() {
        const columns = this.table.columns || [];
        const rows = (this.table.rows || []).map((row) =>
            Object.fromEntries(columns.map((c) => [c.name, row[c.name] ?? null]))
        );
        await download({
            url: "/adx_dashboard/export_xlsx",
            data: { data: JSON.stringify({ title: this.table.title, columns, rows }) },
        });
    }
}
