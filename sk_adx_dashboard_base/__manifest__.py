# -*- coding: utf-8 -*-
{
    "name": u"ADX Dashboard – Base",
    "summary": "Framework for role-based ERP dashboards: KPI cards, charts, tables, filters, drill-down",
    "version": "10.0.1.0.0",
    "category": "Productivity/Dashboards",
    "author": "Synth Kiln",
    "website": "https://synthkiln.com",
    "license": "LGPL-3",
    "support": "info@synthkiln.com",
    "images": ["static/description/banner.png"],
    "depends": ["base", "web", "web_tour"],
    "data": [
        "views/assets.xml",
        "security/adx_dashboard_security.xml",
        "views/res_config_settings_views.xml",
        "views/menu.xml",
        "views/client_action.xml",
    ],
    "qweb": [
        "static/src/legacy/adx_dashboard.xml",
    ],
    "application": True,
    "auto_install": False,
    "installable": True,
}
