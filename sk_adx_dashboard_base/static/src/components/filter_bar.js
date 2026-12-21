/** @odoo-module **/

import { Component } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _lt } from "@web/core/l10n/translation";

export const PERIODS = [
    ["today", _lt("Today")],
    ["this_week", _lt("This week")],
    ["this_month", _lt("This month")],
    ["this_quarter", _lt("This quarter")],
    ["this_year", _lt("This year")],
    ["last_12_months", _lt("Last 12 months")],
    ["custom", _lt("Custom")],
];
export const COMPARES = [
    ["previous_period", _lt("Previous period")],
    ["last_year", _lt("Same period last year")],
    ["none", _lt("No comparison")],
];
const EXTRA_LABELS = {
    user_ids: _lt("Salespersons"),
    team_ids: _lt("Sales teams"),
    warehouse_ids: _lt("Warehouses"),
    categ_ids: _lt("Product categories"),
};

/**
 * Period / comparison / companies + the extra filters a dashboard enables.
 * Stateless: `filters` comes from the dashboard, changes go through `onChange(patch)`.
 */
export class FilterBar extends Component {
    static template = "sk_adx_dashboard_base.FilterBar";
    static components = { Dropdown, DropdownItem };
    static props = {
        filters: Object,
        options: Object,
        enabled: { type: Array, optional: true },
        onChange: Function,
    };
    static defaultProps = { enabled: [] };

    setup() {
        this.periods = PERIODS;
        this.compares = COMPARES;
    }

    get multiFilters() {
        const result = [];
        if ((this.props.options.companies || []).length > 1) {
            result.push({ key: "company_ids", label: _lt("Companies"), options: this.props.options.companies });
        }
        for (const key of this.props.enabled) {
            if ((this.props.options[key] || []).length) {
                result.push({ key, label: EXTRA_LABELS[key], options: this.props.options[key] });
            }
        }
        return result;
    }

    selectedLabel(filter) {
        const selected = this.props.filters[filter.key] || [];
        if (!selected.length) {
            return filter.label;
        }
        if (selected.length === 1) {
            return filter.options.find((o) => o.id === selected[0])?.name || filter.label;
        }
        return `${filter.label} (${selected.length})`;
    }

    isSelected(filter, option) {
        return (this.props.filters[filter.key] || []).includes(option.id);
    }

    toggle(filter, option) {
        const selected = new Set(this.props.filters[filter.key] || []);
        selected.has(option.id) ? selected.delete(option.id) : selected.add(option.id);
        this.props.onChange({ [filter.key]: [...selected] });
    }

    clear(filter) {
        this.props.onChange({ [filter.key]: [] });
    }

    onSelect(key, ev) {
        this.props.onChange({ [key]: ev.target.value });
    }
}
