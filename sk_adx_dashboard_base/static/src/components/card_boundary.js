/** @odoo-module **/

import { Component, onError, proxy, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { EmptyState } from "./empty_state";

/**
 * Wraps one card: shows a skeleton while loading, an EmptyState when the card is
 * unavailable and isolates rendering errors so one card never breaks the dashboard.
 */
export class CardBoundary extends Component {
    static template = "sk_adx_dashboard_base.CardBoundary";
    static components = { EmptyState };
    props = useProps({
        title: t.string().optional(),
        loading: t.boolean().optional(),
        available: t.boolean().optional(true),
        reason: t.string().optional(),
        error: t.boolean().optional(),
        className: t.string().optional(""),
        slots: t.object().optional(),
    });

    setup() {
        this.state = proxy({ crashed: false });
        onError((error) => {
            console.error(error);
            this.state.crashed = true;
        });
    }

    get crashReason() {
        return _t("This card could not be displayed.");
    }
}
