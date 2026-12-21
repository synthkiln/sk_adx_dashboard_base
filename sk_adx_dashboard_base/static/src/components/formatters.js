/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { sprintf } from "@web/core/utils/strings";
import { formatFloat, formatMonetary } from "@web/views/fields/formatters";

/**
 * Format a dashboard value. Percent values are sent by the server as 0-100.
 * @param {number|null} value
 * @param {"monetary"|"number"|"percent"|"days"|"hours"|"char"} format
 * @param {number} [currencyId]
 * @param {boolean} [humanReadable]
 */
export function formatADXValue(value, format, currencyId, humanReadable = false) {
    if (value === null || value === undefined || value === false) {
        return "–";
    }
    switch (format) {
        case "monetary":
            return formatMonetary(value, { currencyId, humanReadable, digits: [16, humanReadable ? 1 : 0] });
        case "percent":
            return `${formatFloat(value, { digits: [16, 1] })}%`;
        case "days":
            return sprintf(_t("%s days"), formatFloat(value, { digits: [16, 1] }));
        case "hours":
            return sprintf(_t("%s h"), formatFloat(value, { digits: [16, 1] }));
        case "number":
            return formatFloat(value, { digits: [16, Number.isInteger(value) ? 0 : 1], humanReadable });
        default:
            return String(value);
    }
}
