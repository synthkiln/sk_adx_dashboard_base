/** @odoo-module **/

import { Component, onError, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { EmptyState } from "./empty_state";

/**
 * Wraps a whole card component: any error in its setup, willStart (Chart.js loading),
 * rendering or effects (chart construction) replaces that card only (R-6).
 */
export class CardErrorBoundary extends Component {
    static template = "sk_adx_dashboard_base.CardErrorBoundary";
    static components = { EmptyState };
    static props = { slots: Object };

    setup() {
        this.state = useState({ error: false });
        this.reason = _t("This card could not be displayed.");
        onError((error) => {
            console.error(error);
            this.state.error = true;
        });
    }
}
