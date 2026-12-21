# -*- coding: utf-8 -*-
from __future__ import absolute_import, division, print_function
from odoo import api, fields, models

# field -> (ir.config_parameter key, cast); 11.0 settings fields have no ``config_parameter``
PARAMS = {
    "adx_otd_target": ("adx_dashboard.otd_target", float),
    "adx_dead_stock_days": ("adx_dashboard.dead_stock_days", int),
    "adx_early_is_on_time": ("adx_dashboard.early_is_on_time", bool),
    "adx_cost_variance_pct": ("adx_dashboard.cost_variance_pct", float),
    "adx_cache_ttl": ("adx_dashboard.cache_ttl", int),
}


class ADXDashboardConfigSettings(models.TransientModel):
    """10.0: each app has its own settings model (no shared res.config.settings form)."""

    _name = "adx.dashboard.config.settings"
    _inherit = "res.config.settings"

    adx_otd_target = fields.Float(
        "On-time delivery target (%)", default=95.0)
    adx_dead_stock_days = fields.Integer(
        "Dead stock after (days)", default=180)
    adx_early_is_on_time = fields.Boolean(
        "Early deliveries count as on time", default=True)
    adx_cost_variance_pct = fields.Float(
        "Cost variance alert (%)", default=10.0)
    adx_cache_ttl = fields.Integer(
        "Cache duration (seconds)", default=60,
        help="Dashboard results are cached per user and filters for this duration. 0 disables the cache.")

    @api.model
    def get_default_adx_values(self, fields):
        """10.0 settings read their defaults from the ``get_default_*`` methods."""
        res = {}
        params = self.env["ir.config_parameter"].sudo()
        for field, (key, cast) in PARAMS.items():
            value = params.get_param(key)
            if value not in (None, False, ""):
                res[field] = value == "True" if cast is bool else cast(value)
        return res

    @api.multi
    def set_adx_values(self):
        """10.0 settings are saved by the ``set_*`` methods."""
        params = self.env["ir.config_parameter"].sudo()
        for field, (key, _cast) in PARAMS.items():
            params.set_param(key, repr(self[field]) if not isinstance(self[field], bool) else str(self[field]))
