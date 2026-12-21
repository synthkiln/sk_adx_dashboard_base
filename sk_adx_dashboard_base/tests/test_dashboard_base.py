# -*- coding: utf-8 -*-
from __future__ import absolute_import, division, print_function
import io
import json
import zipfile
from datetime import date
from mock import patch  # Python 2: the mock package

from odoo import http
from odoo.addons.sk_adx_dashboard_base.tools import Command
from odoo.exceptions import AccessError
from odoo.addons.sk_adx_dashboard_base.tests.compat import HttpCase, SavepointCase, new_test_user, tagged, create_multi


@tagged("post_install", "-at_install")
class TestADXDashboardBase(SavepointCase):  # 14.0: class-level setup needs SavepointCase

    @classmethod
    def setUpClass(cls):
        super(TestADXDashboardBase, cls).setUpClass()
        cls.env["ir.config_parameter"].set_param("adx_dashboard.cache_ttl", "0")
        cls.company_a = cls.env.user.company_id
        cls.company_b = cls.env["res.company"].create({"name": "ADX Company B"})
        cls.user = new_test_user(
            cls.env, login="adx_user", groups="base.group_user,sk_adx_dashboard_base.group_dashboard_user",
            company_id=cls.company_a.id, company_ids=[Command.set(cls.company_a.ids)], tz="Asia/Ho_Chi_Minh",
        )
        cls.Mixin = cls.env["adx.dashboard.mixin"].sudo(cls.user)
        cls.Demo = cls.env["adx.dashboard.demo"].sudo(cls.user)

    # ------------------------------------------------------------------ filters
    def test_periods(self):
        today = date(2026, 11, 26)  # Thursday
        cases = {
            "today": (date(2026, 11, 26), date(2026, 11, 26), date(2026, 11, 25), date(2026, 11, 25)),
            "this_month": (date(2026, 11, 1), today, date(2026, 10, 1), date(2026, 10, 26)),
            "this_quarter": (date(2026, 10, 1), today, date(2026, 7, 1), date(2026, 8, 26)),
            "this_year": (date(2026, 1, 1), today, date(2025, 1, 1), date(2025, 11, 26)),
            "last_12_months": (date(2025, 11, 27), today, date(2024, 11, 27), date(2025, 11, 26)),
        }
        for period, (frm, to, cfrm, cto) in cases.items():
            with self.subTest(period=period):
                f = self.Mixin._parse_filters({"period": period, "today": "2026-11-26"})
                self.assertEqual((f["date_from"], f["date_to"]), (frm, to))
                self.assertEqual((f["compare_from"], f["compare_to"]), (cfrm, cto))

    def test_week_start_and_compare_modes(self):
        self.env["res.lang"]._lang_get(self.user.lang).week_start = "1"  # Monday
        f = self.Mixin._parse_filters({"period": "this_week", "today": "2026-11-26", "compare": "last_year"})
        self.assertEqual(f["date_from"], date(2026, 11, 23))
        self.assertEqual(f["compare_from"], date(2025, 11, 23))
        f = self.Mixin._parse_filters({"period": "this_week", "today": "2026-11-26", "compare": "none"})
        self.assertIsNone(f["compare_from"])
        self.assertIsNone(self.Mixin._date_domain("res.partner", "create_date", f, compare=True))

    def test_custom_period_and_timezone(self):
        f = self.Mixin._parse_filters({"period": "custom", "date_from": "2026-03-10", "date_to": "2026-03-01"})
        self.assertEqual((f["date_from"], f["date_to"]), (date(2026, 3, 1), date(2026, 3, 10)))
        # Asia/Ho_Chi_Minh is UTC+7: the local day starts at 17:00 UTC the day before
        self.assertEqual(str(f["dt_from"]), "2026-02-28 17:00:00")
        self.assertEqual(str(f["dt_to"]), "2026-03-10 17:00:00")
        self.assertEqual(f["compare_from"], date(2026, 2, 19))

    def test_companies_limited_to_allowed(self):
        f = self.Mixin._parse_filters({"company_ids": [self.company_b.id]})
        self.assertEqual(f["company_ids"], self.company_a.ids)

    # ------------------------------------------------------------------ helpers
    def test_module_installed(self):
        self.assertTrue(self.Mixin._adx_module_installed("sk_adx_dashboard_base"))
        self.assertFalse(self.Mixin._adx_module_installed("adx_no_such_module"))

    def test_compare(self):
        self.assertEqual(self.Mixin._compare(150, 100)["delta_pct"], 50.0)
        self.assertIsNone(self.Mixin._compare(10, 0)["delta_pct"])
        self.assertEqual(self.Mixin._compare(50, -100)["delta_pct"], 150.0)

    def test_currency_conversion(self):
        foreign = self.env["res.currency"].with_context(active_test=False).search(
            [("id", "!=", self.company_a.currency_id.id)], limit=1)
        foreign.active = True
        # 16.0 demo data (account / sale) has dated rates that would win over the test rate
        self.env["res.currency.rate"].search(
            [("currency_id", "in", (foreign | self.company_a.currency_id).ids)]).unlink()
        self.env["res.currency.rate"].create({
            "currency_id": foreign.id, "company_id": self.company_a.id, "name": "2026-01-01",
            "rate": 2.0 * (self.company_a.currency_id.rate or 1.0),
        })
        amount = self.Mixin._to_company_currency(100.0, foreign, date(2026, 6, 1))
        self.assertAlmostEqual(amount, 50.0, places=2)
        self.assertEqual(self.Mixin._to_company_currency(100.0, self.company_a.currency_id), 100.0)

    def test_ratio(self):
        self.assertIsNone(self.Mixin._ratio(5, 0))
        self.assertEqual(self.Mixin._ratio(1, 4), 25.0)
        self.assertIsNone(self.Mixin._compare(None, 10)["delta_pct"])

    def test_drilldown_action(self):
        action = self.Mixin._drilldown_action("res.partner", [("id", "=", 1)], "X")
        self.assertEqual(action["type"], "ir.actions.act_window")
        self.assertEqual(action["domain"], [("id", "=", 1)])
        self.assertEqual(action["views"][0], (False, "list"))

    # ------------------------------------------------------------------ demo service
    def test_demo_dashboard(self):
        data = self.Demo.get_dashboard_data({"period": "this_year"})
        kpis = {k["key"]: k for k in data["kpis"]}
        self.assertEqual(set(kpis), {"contacts", "new_contacts", "company_share", "sale_orders"})
        self.assertGreater(kpis["contacts"]["value"], 0)
        self.assertEqual(len(kpis["new_contacts"]["trend"]), 12)
        self.assertEqual(kpis["contacts"]["action"]["res_model"], "res.partner")
        if not self.Demo._adx_module_installed("sale"):
            self.assertFalse(kpis["sale_orders"]["available"])
            self.assertIn("Sales", kpis["sale_orders"]["reason"])
        layout = [item["key"] for item in data["meta"]["layout"]]
        self.assertEqual(layout, ["new_per_month", "email_gauge", "by_country", "by_type", "funnel", "top_countries"])
        self.assertEqual(data["charts"]["email_gauge"]["type"], "gauge")
        self.assertEqual(data["charts"]["new_per_month"]["type"], "combo")
        self.assertTrue(data["tables"]["top_countries"]["rows"])
        json.dumps(data)  # payload must be JSON serialisable

    def test_demo_new_contacts_and_drilldown_domain(self):
        Partner = self.env["res.partner"]
        before = self.Demo.get_dashboard_data({"period": "today"})
        create_multi(Partner, [{"name": "ADX new %s" % i, "company_id": self.company_a.id} for i in range(3)])
        after = self.Demo.get_dashboard_data({"period": "today"})
        new_before = next(k for k in before["kpis"] if k["key"] == "new_contacts")
        new_after = next(k for k in after["kpis"] if k["key"] == "new_contacts")
        self.assertEqual(new_after["value"], new_before["value"] + 3)
        # the drill-down domain is the computation domain
        self.assertEqual(Partner.sudo(self.user).search_count(new_after["action"]["domain"]), new_after["value"])

    def test_multi_company_isolation(self):
        self.env["res.partner"].create({"name": "ADX secret B", "company_id": self.company_b.id})
        data = self.Demo.get_dashboard_data({"period": "today", "company_ids": [self.company_b.id]})
        contacts = next(k for k in data["kpis"] if k["key"] == "contacts")
        domain = contacts["action"]["domain"]
        names = self.env["res.partner"].search(domain).mapped("name")
        self.assertNotIn("ADX secret B", names)

    def test_card_error_is_isolated(self):
        with patch.object(type(self.env["adx.dashboard.demo"]), "_chart_by_country", side_effect=ZeroDivisionError), \
                self.assertLogs("odoo.addons.sk_adx_dashboard_base.models.adx_dashboard_mixin", level="ERROR"):
            data = self.Demo.get_dashboard_data({})
        self.assertFalse(data["charts"]["by_country"]["available"])
        self.assertTrue(data["charts"]["by_country"]["error"])
        self.assertTrue(data["charts"]["by_type"]["available"])

    def test_access(self):
        outsider = new_test_user(self.env, login="adx_outsider", groups="base.group_user")
        with self.assertRaises(AccessError):
            self.env["adx.dashboard.demo"].sudo(outsider).get_dashboard_data({})
        self.assertTrue(self.env.ref("base.user_root").has_group("sk_adx_dashboard_base.group_dashboard_manager"))

    def test_cache(self):
        self.env["ir.config_parameter"].set_param("adx_dashboard.cache_ttl", "60")
        Demo = type(self.env["adx.dashboard.demo"])
        with patch.object(Demo, "_adx_compute", autospec=True, side_effect=lambda self, filters: {"n": 1}) as compute:
            self.Demo.get_dashboard_data({"period": "today"})
            self.Demo.get_dashboard_data({"period": "today"})
            self.assertEqual(compute.call_count, 1)
            self.Demo.get_dashboard_data({"period": "this_year"})
            self.assertEqual(compute.call_count, 2)
            self.env["ir.config_parameter"].set_param("adx_dashboard.cache_ttl", "0")
            self.Demo.get_dashboard_data({"period": "today"})
            self.assertEqual(compute.call_count, 3)
        self.env.registry.clear_caches()

    def test_settings(self):
        settings = self.env["adx.dashboard.config.settings"].create({"adx_dead_stock_days": 90, "adx_otd_target": 97.5})
        settings.execute()
        self.assertEqual(self.Mixin._adx_param("adx_dashboard.dead_stock_days", 180, int), 90)
        self.assertEqual(self.Mixin._adx_param("adx_dashboard.otd_target", 95.0, float), 97.5)


@tagged("post_install", "-at_install")
class TestADXDashboardUi(HttpCase):

    def test_export_xlsx(self):
        self.authenticate("admin", "admin")
        payload = {"title": "Top", "columns": [{"name": "a", "label": "A"}], "rows": [{"a": 1}, {"a": "x"}]}
        response = self.url_open("/adx_dashboard/export_xlsx", data={
            "data": json.dumps(payload), "csrf_token": http.WebRequest.csrf_token.__func__(self)  # Python 2: unbound method,
        })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.content.startswith(b"PK"))
        # crafted title and formula-like text: no crash, text stays text (R-12)
        payload = {"title": "a[b]'c:*", "columns": [{"name": "a", "label": "A"}], "rows": [{"a": "=1+1"}]}
        response = self.url_open("/adx_dashboard/export_xlsx", data={
            "data": json.dumps(payload), "csrf_token": http.WebRequest.csrf_token.__func__(self)  # Python 2: unbound method,
        })
        self.assertEqual(response.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(response.content)) as xlsx:
            self.assertIn(b"=1+1", xlsx.read("xl/sharedStrings.xml"))
            self.assertNotIn(b"<f>", xlsx.read("xl/worksheets/sheet1.xml"))

    def test_demo_tour(self):
        self.env["ir.config_parameter"].set_param("adx_dashboard.cache_ttl", "0")
        self.browser_js("/web", "odoo.__DEBUG__.services['web_tour.tour'].run('adx_dashboard_demo_tour')",
                        "odoo.__DEBUG__.services['web_tour.tour'].tours.adx_dashboard_demo_tour.ready", login="admin")  # 12.0: no start_tour
