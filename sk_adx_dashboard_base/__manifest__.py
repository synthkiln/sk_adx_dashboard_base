{
    "name": "ADX Dashboard – Base",
    "summary": "Framework for role-based ERP dashboards: KPI cards, charts, tables, filters, drill-down",
    "version": "15.0.1.0.0",
    "category": "Productivity/Dashboards",
    "author": "Synth Kiln",
    "website": "https://synthkiln.com",
    "license": "LGPL-3",
    "support": "info@synthkiln.com",
    "images": ["static/description/banner.png"],
    "depends": ["base", "web"],
    "data": [
        "security/adx_dashboard_security.xml",
        "views/res_config_settings_views.xml",
        "views/menu.xml",
        "views/client_action.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "sk_adx_dashboard_base/static/src/legacy/adx_dashboard.js",
            "sk_adx_dashboard_base/static/src/legacy/adx_dashboard.css",
        ],
        "web.assets_qweb": [
            "sk_adx_dashboard_base/static/src/legacy/adx_dashboard.xml",
        ],
        "web.assets_tests": [
            "sk_adx_dashboard_base/static/tests/tours/adx_dashboard_tour_utils.js",
            "sk_adx_dashboard_base/static/tests/tours/adx_dashboard_demo_tour.js",
        ],
    },
    "application": True,
    "auto_install": False,
    "installable": True,
}
