from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    adx_otd_target = fields.Float(
        "On-time delivery target (%)", default=95.0, config_parameter="adx_dashboard.otd_target")
    adx_dead_stock_days = fields.Integer(
        "Dead stock after (days)", default=180, config_parameter="adx_dashboard.dead_stock_days")
    adx_early_is_on_time = fields.Boolean(
        "Early deliveries count as on time", default=True, config_parameter="adx_dashboard.early_is_on_time")
    adx_cost_variance_pct = fields.Float(
        "Cost variance alert (%)", default=10.0, config_parameter="adx_dashboard.cost_variance_pct")
    adx_cache_ttl = fields.Integer(
        "Cache duration (seconds)", default=60, config_parameter="adx_dashboard.cache_ttl",
        help="Dashboard results are cached per user and filters for this duration. 0 disables the cache.")
