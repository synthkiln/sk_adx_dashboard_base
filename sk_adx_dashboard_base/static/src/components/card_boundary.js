/** @odoo-module **/

import { Component, onError, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { EmptyState } from "./empty_state";

/**
 * Wraps one card: shows a skeleton while loading, an EmptyState when the card is
 * unavailable and isolates rendering errors so one card never breaks the dashboard.
 */
export class CardBoundary extends Component {
    static template = "sk_adx_dashboard_base.CardBoundary";
    static components = { EmptyState };
    static props = {
        title: { type: String, optional: true },
        loading: { type: Boolean, optional: true },
        available: { type: Boolean, optional: true },
        reason: { type: String, optional: true },
        error: { type: Boolean, optional: true },
        className: { type: String, optional: true },
        slots: { type: Object, optional: true },
    };
    static defaultProps = { available: true, className: "" };

    setup() {
        this.state = useState({ crashed: false });
        onError((error) => {
            console.error(error);
            this.state.crashed = true;
        });
    }

    get crashReason() {
        return _t("This card could not be displayed.");
    }
}
