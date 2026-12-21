# -*- coding: utf-8 -*-
from __future__ import absolute_import, division, print_function
from datetime import timedelta

from odoo import _, api, fields, models


class ADXDashboardDemo(models.AbstractModel):
    """Demo dashboard on contacts: exercises every card type with data any DB has."""

    _name = "adx.dashboard.demo"
    _inherit = "adx.dashboard.mixin"
    _description = u"ADX Dashboard – Demo (contacts)"

    @api.model
    def _base_domain(self, f):
        return [("active", "=", True)] + self._company_domain(f, allow_shared=True)

    def _adx_layout(self, f):
        return [
            {"type": "kpi", "key": "contacts", "compute": lambda: self._kpi_contacts(f)},
            {"type": "kpi", "key": "new_contacts", "compute": lambda: self._kpi_new_contacts(f)},
            {"type": "kpi", "key": "company_share", "compute": lambda: self._kpi_company_share(f)},
            {"type": "kpi", "key": "sale_orders", "compute": lambda: self._kpi_sale_orders(f)},
            {"type": "chart", "key": "new_per_month", "span": 8, "compute": lambda: self._chart_new_per_month(f)},
            {"type": "chart", "key": "email_gauge", "span": 4, "compute": lambda: self._gauge_email(f)},
            {"type": "chart", "key": "by_country", "compute": lambda: self._chart_by_country(f)},
            {"type": "chart", "key": "by_type", "compute": lambda: self._chart_by_type(f)},
            {"type": "chart", "key": "funnel", "compute": lambda: self._chart_funnel(f)},
            {"type": "table", "key": "top_countries", "compute": lambda: self._table_top_countries(f)},
        ]

    def _count(self, domain):
        return self.env["res.partner"].search_count(domain)

    def _action(self, domain, name):
        return self._drilldown_action("res.partner", domain, name, views=("kanban", "list", "form"))

    def _created_before(self, day, f):
        return [("create_date", "<", fields.Datetime.to_string(f["to_utc"](day)))]

    def _kpi_contacts(self, f):
        domain = self._base_domain(f) + self._created_before(f["date_to"] + timedelta(days=1), f)
        previous = None
        if f["compare_to"]:
            previous = self._count(self._base_domain(f) + self._created_before(f["compare_to"] + timedelta(days=1), f))
        return self._kpi(_("Contacts"), self._count(domain), previous, action=self._action(domain, _("Contacts")))

    def _kpi_new_contacts(self, f):
        domain = self._base_domain(f) + self._date_domain("res.partner", "create_date", f)
        compare = self._date_domain("res.partner", "create_date", f, compare=True)
        previous = self._count(self._base_domain(f) + compare) if compare else None
        buckets = self._month_buckets(f)
        trend = self._monthly_series("res.partner", self._base_domain(f), "create_date", "__count", buckets, f)
        return self._kpi(_("New contacts"), self._count(domain), previous,
                         action=self._action(domain, _("New contacts")), trend=trend)

    def _kpi_company_share(self, f):
        total = self._count(self._base_domain(f))
        companies = self._count(self._base_domain(f) + [("is_company", "=", True)])
        value = companies / total * 100.0 if total else 0.0
        return self._kpi(_("Companies share"), value, None, fmt="percent", target=50.0,
                         action=self._action(self._base_domain(f) + [("is_company", "=", True)], _("Companies")))

    def _kpi_sale_orders(self, f):
        missing = self._requires_module("sale", _("Sales"))
        if missing:
            return missing
        Order = self.env["sale.order"]
        domain = [("state", "=", "sale")] + self._company_domain(f) + self._date_domain("sale.order", "date_order", f)
        compare = self._date_domain("sale.order", "date_order", f, compare=True)
        previous = Order.search_count([("state", "=", "sale")] + self._company_domain(f) + compare) if compare else None
        return self._kpi(_("Sales orders"), Order.search_count(domain), previous,
                         action=self._drilldown_action("sale.order", domain, _("Sales orders")))

    def _chart_new_per_month(self, f):
        buckets = self._month_buckets(f)
        last_year = self._month_buckets(f, years_back=1)
        domain = self._base_domain(f)
        current = self._monthly_series("res.partner", domain, "create_date", "__count", buckets, f)
        previous = self._monthly_series("res.partner", domain, "create_date", "__count", last_year, f)
        cumulative, running = [], self._count(domain + self._created_before(buckets[0][0], f))
        for value in current:
            running += value
            cumulative.append(running)
        actions = [self._action(domain + self._month_domain(s, e, f), _("New contacts")) for s, e in buckets]
        labels = [start.strftime("%m/%Y") for start, _end in buckets]
        return self._chart(_("New contacts per month"), "combo", labels, [
            {"label": _("New contacts"), "type": "bar", "data": current, "actions": actions},
            {"label": _("Same month last year"), "type": "bar", "data": previous},
            {"label": _("Total contacts"), "type": "line", "data": cumulative, "yAxisID": "y1"},
        ])

    def _month_domain(self, start, end, f):
        return [
            ("create_date", ">=", fields.Datetime.to_string(f["to_utc"](start))),
            ("create_date", "<", fields.Datetime.to_string(f["to_utc"](end + timedelta(days=1)))),
        ]

    def _gauge_email(self, f):
        total = self._count(self._base_domain(f))
        with_email = self._count(self._base_domain(f) + [("email", "!=", False)])
        value = with_email / total * 100.0 if total else 0.0
        return self._gauge(_("Contacts with email"), value, target=80.0,
                           bands=[{"to": 50, "color": "danger"}, {"to": 80, "color": "warning"},
                                  {"to": 100, "color": "success"}],
                           action=self._action(self._base_domain(f) + [("email", "=", False)], _("Contacts without email")))

    def _chart_by_country(self, f):
        domain = self._base_domain(f)
        rows = self._adx_read_group(self.env["res.partner"], domain, ["country_id"], ["__count"], order="__count desc")
        top, rest = rows[:8], rows[8:]
        labels = [country.name or _("No country") for country, _count in top]
        data = [count for _country, count in top]
        actions = [self._action(domain + [("country_id", "=", country.id or False)], label)
                   for (country, _count), label in zip(top, labels)]
        if rest:
            labels.append(_("Other"))
            data.append(sum(count for _country, count in rest))
            other = [("country_id", "not in", [c.id for c, _n in top if c])]
            if any(not country for country, _count in top):
                other.append(("country_id", "!=", False))
            actions.append(self._action(domain + other, _("Other countries")))
        return self._chart(_("Contacts by country"), "doughnut", labels,
                           [{"label": _("Contacts"), "data": data, "actions": actions}])

    def _chart_by_type(self, f):
        buckets = self._month_buckets(f, count=6)
        datasets = []
        for is_company, label in ((True, _("Companies")), (False, _("Individuals"))):
            domain = self._base_domain(f) + [("is_company", "=", is_company)]
            datasets.append({
                "label": label,
                "data": self._monthly_series("res.partner", domain, "create_date", "__count", buckets, f),
                "actions": [self._action(domain + self._month_domain(s, e, f), label) for s, e in buckets],
            })
        return self._chart(_("New contacts by type"), "stackedBar",
                           [start.strftime("%m/%Y") for start, _end in buckets], datasets)

    def _chart_funnel(self, f):
        steps = [
            (_("Contacts"), []),
            (_("With email"), [("email", "!=", False)]),
            (_("With email and phone"), [("email", "!=", False), ("phone", "!=", False)]),
            (_("Companies with email and phone"), [("email", "!=", False), ("phone", "!=", False),
                                                   ("is_company", "=", True)]),
        ]
        domains = [self._base_domain(f) + extra for _label, extra in steps]
        return self._chart(_("Contact completeness"), "funnel", [label for label, _extra in steps], [{
            "label": _("Contacts"),
            "data": [self._count(domain) for domain in domains],
            "actions": [self._action(domain, label) for domain, (label, _extra) in zip(domains, steps)],
        }])

    def _table_top_countries(self, f):
        domain = self._base_domain(f)
        total = self._count(domain) or 1
        rows = self._adx_read_group(self.env["res.partner"], domain, ["country_id"], ["__count"], order="__count desc", limit=20)
        return self._adx_table(_("Top countries"), [
            {"name": "country", "label": _("Country"), "format": "char"},
            {"name": "count", "label": _("Contacts"), "format": "number"},
            {"name": "share", "label": _("Share"), "format": "percent"},
        ], [{
            "country": country.name or _("No country"),
            "count": count,
            "share": count / total * 100.0,
            "_action": self._action(domain + [("country_id", "=", country.id or False)], country.name or _("No country")),
        } for country, count in rows], limit=10)
