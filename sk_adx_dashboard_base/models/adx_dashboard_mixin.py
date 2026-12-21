# -*- coding: utf-8 -*-
from __future__ import absolute_import, division, print_function
import copy
from collections import OrderedDict
import json
import logging
import time
from datetime import date, datetime, timedelta

import pytz
from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models, tools
from odoo.exceptions import AccessError
from odoo.addons.sk_adx_dashboard_base.tools import context_today, convert_currency, get_lang, read_group_raw, \
    string_types, to_date, to_datetime, week_start as lang_week_start

_logger = logging.getLogger(__name__)

# 16.0+ ``account.account.account_type`` codes -> 15.0 ``account.account.type`` records
ADX_ACCOUNT_TYPES = {
    "asset_receivable": "account.data_account_type_receivable",
    "asset_cash": "account.data_account_type_liquidity",
    "asset_current": "account.data_account_type_current_assets",
    "asset_non_current": "account.data_account_type_non_current_assets",
    "asset_prepayments": "account.data_account_type_prepayments",
    "asset_fixed": "account.data_account_type_fixed_assets",
    "liability_payable": "account.data_account_type_payable",
    "liability_credit_card": "account.data_account_type_credit_card",
    "liability_current": "account.data_account_type_current_liabilities",
    "liability_non_current": "account.data_account_type_non_current_liabilities",
    "equity": "account.data_account_type_equity",
    "equity_unaffected": "account.data_unaffected_earnings",
    "income": "account.data_account_type_revenue",
    "income_other": "account.data_account_type_other_income",
    "expense": "account.data_account_type_expenses",
    "expense_depreciation": "account.data_account_type_depreciation",
    "expense_direct_cost": "account.data_account_type_direct_costs",
    "off_balance": "account.data_account_off_sheet",
}
ADX_ACCOUNT_TYPE_CODES = {xmlid: code for code, xmlid in ADX_ACCOUNT_TYPES.items()}

PERIODS = ("today", "this_week", "this_month", "this_quarter", "this_year", "last_12_months", "custom")
COMPARES = ("previous_period", "last_year", "none")
# extra filter key -> (model, domain) of the selectable records
EXTRA_FILTERS = {
    "user_ids": ("res.users", [("share", "=", False)]),
    "team_ids": ("crm.team", []),
    "warehouse_ids": ("stock.warehouse", []),
    "categ_ids": ("product.category", []),
}


class ADXDashboardMixin(models.AbstractModel):
    """Shared helpers of every ``adx.dashboard.<domain>`` service.

    A service inherits this mixin, sets ``_adx_filters`` / ``_adx_groups`` and implements
    ``_adx_layout(f)`` returning the cards; ``get_dashboard_data`` does the rest
    (access check, filters, cache, per-card error isolation, timing).
    """

    _name = "adx.dashboard.mixin"
    _description = "ADX Dashboard Service Mixin"

    # filters the dashboard shows besides period / compare / companies
    _adx_filters = ()
    # all of these groups are required to read the dashboard
    _adx_groups = ("sk_adx_dashboard_base.group_dashboard_user",)

    # ------------------------------------------------------------------ public API
    @api.model
    def get_dashboard_data(self, filters=None):
        self._adx_check_access()
        filters = filters or {}
        ttl = self._adx_param("adx_dashboard.cache_ttl", 60, int)
        if ttl <= 0:
            return self._adx_compute(filters)
        key = json.dumps(filters, sort_keys=True, default=str)
        bucket = int(time.time() // ttl)
        return copy.deepcopy(self._adx_compute_cached(key, bucket))

    @api.model
    def _adx_companies(self):
        """Companies the dashboard can show. 12.0 record rules expose the current company and its
        children only (no multi-company selection): switch company in the top bar to see another one."""
        user = self.env.user
        return user.company_ids & self.env["res.company"].sudo().search([("id", "child_of", user.company_id.id)])

    @api.model
    def get_filter_options(self):
        """Selectable values of the filters this dashboard enables (read with the user's rights)."""
        self._adx_check_access()
        options = {
            "companies": [{"id": c.id, "name": c.name} for c in self._adx_companies()],
        }
        for key in self._adx_filters:
            model, domain = EXTRA_FILTERS[key]
            if model in self.env and self.env[model].check_access_rights("read", raise_exception=False):
                records = self.env[model].search(domain, limit=200)
                options[key] = [{"id": r.id, "name": r.display_name} for r in records]
        return options

    @tools.ormcache("self.env.uid", "self.env.user.company_id.id", "tuple(self.env.user.company_ids.ids)",
                    "self.env.lang", "key", "bucket")
    def _adx_compute_cached(self, key, bucket):
        return self._adx_compute(json.loads(key))

    # ------------------------------------------------------------------ framework
    def _adx_check_access(self):
        if not all(self.env.user.has_group(group) for group in self._adx_groups):
            raise AccessError(_("You are not allowed to open this dashboard."))

    def _adx_layout(self, f):
        """Return the cards: list of dicts ``{type, key, compute, span?}``.

        ``type`` is ``kpi``, ``chart`` or ``table``; ``compute`` is a callable
        returning the card payload (see ``_kpi``, ``_chart``, ``_table``).
        """
        return []

    def _adx_compute(self, filters):
        start = time.time()
        f = self._parse_filters(filters)
        data = {
            "kpis": [],
            "charts": {},
            "tables": {},
            "meta": {
                "currency_id": f["currency"].id,
                "company_ids": f["company_ids"],
                "date_from": fields.Date.to_string(f["date_from"]),
                "date_to": fields.Date.to_string(f["date_to"]),
                "compare_from": f["compare_from"] and fields.Date.to_string(f["compare_from"]),
                "compare_to": f["compare_to"] and fields.Date.to_string(f["compare_to"]),
                "period": f["period"],
                "compare": f["compare"],
                "layout": [],
            },
        }
        for card in self._adx_layout(f):
            payload = self._adx_run_card(card)
            payload.update(key=card["key"], span=card.get("span", 3 if card["type"] == "kpi" else 6))
            if card["type"] == "kpi":
                data["kpis"].append(payload)
            else:
                data["charts" if card["type"] == "chart" else "tables"][card["key"]] = payload
                data["meta"]["layout"].append({"type": card["type"], "key": card["key"], "span": payload["span"]})
        _logger.debug("%s computed in %.3fs", self._name, time.time() - start)
        return data

    def _adx_run_card(self, card):
        start = time.time()
        try:
            with self.env.cr.savepoint():
                payload = card["compute"]()
        except AccessError:
            payload = self._unavailable(_("You do not have access to the data of this card."))
        except Exception:
            _logger.exception("ADX dashboard card %s.%s failed", self._name, card["key"])
            payload = self._unavailable(_("This card could not be computed."), error=True)
        _logger.debug("%s card %s: %.3fs", self._name, card["key"], time.time() - start)
        return payload

    # ------------------------------------------------------------------ helpers: environment
    @api.model
    @tools.ormcache("name")
    def _adx_module_installed(self, name):
        # ir.module.module is readable by Settings admins only; the module state is metadata,
        # not displayed business data, so it is read with a parameterised query (D-5).
        # The ormcache lives in the registry, which is rebuilt after each module install.
        self.env.cr.execute(
            "SELECT 1 FROM ir_module_module WHERE name = %s AND state = 'installed'", (name,)
        )
        return bool(self.env.cr.rowcount)

    @api.model
    def _adx_param(self, key, default, cast=str):
        value = self.env["ir.config_parameter"].sudo().get_param(key)
        if value in (None, False, ""):
            return default
        try:
            return cast(value)
        except ValueError:
            return default

    # ------------------------------------------------------------------ helpers: filters
    @api.model
    def _parse_filters(self, filters):
        """Normalise client filters; dates are computed in the user's timezone.

        Returns dates (inclusive bounds) plus naive UTC datetimes ``dt_*``
        (``[dt_from, dt_to)``) for datetime fields.
        """
        filters = filters or {}
        tz_name = self.env.user.tz or "UTC"
        tz = pytz.timezone(tz_name) if tz_name in pytz.all_timezones_set else pytz.UTC
        today = filters.get("today") and to_date(filters["today"]) or \
            datetime.now(pytz.UTC).astimezone(tz).date()
        period = filters.get("period") if filters.get("period") in PERIODS else "this_month"
        compare = filters.get("compare") if filters.get("compare") in COMPARES else "previous_period"

        if period == "custom" and filters.get("date_from") and filters.get("date_to"):
            date_from = to_date(filters["date_from"])
            date_to = to_date(filters["date_to"])
        else:
            period = "this_month" if period == "custom" else period
            date_from, date_to = self._adx_period_bounds(period, today)
        if date_to < date_from:
            date_from, date_to = date_to, date_from

        compare_from = compare_to = None
        if compare == "last_year":
            compare_from, compare_to = date_from - relativedelta(years=1), date_to - relativedelta(years=1)
        elif compare == "previous_period":
            months = {"this_month": 1, "this_quarter": 3, "this_year": 12, "last_12_months": 12}.get(period)
            if months:
                compare_from = date_from - relativedelta(months=months)
                compare_to = date_to - relativedelta(months=months)
            else:
                length = (date_to - date_from).days + 1
                compare_from, compare_to = date_from - timedelta(days=length), date_to - timedelta(days=length)

        allowed = self._adx_companies().ids
        company_ids = [cid for cid in filters.get("company_ids") or [] if cid in allowed] or allowed

        def to_utc(day):
            return tz.localize(datetime.combine(day, datetime.min.time())).astimezone(pytz.UTC).replace(tzinfo=None)

        res = {
            "period": period,
            "compare": compare,
            "today": today,
            "tz": tz.zone,
            "date_from": date_from,
            "date_to": date_to,
            "compare_from": compare_from,
            "compare_to": compare_to,
            "dt_from": to_utc(date_from),
            "dt_to": to_utc(date_to + timedelta(days=1)),
            "dt_compare_from": compare_from and to_utc(compare_from),
            "dt_compare_to": compare_to and to_utc(compare_to + timedelta(days=1)),
            "company_ids": company_ids,
            "currency": self.env.user.company_id.currency_id,
            "days": (date_to - date_from).days + 1,
            "to_utc": to_utc,
        }
        for key in EXTRA_FILTERS:
            res[key] = [int(i) for i in filters.get(key) or []]
        return res

    @api.model
    def _adx_period_bounds(self, period, today):
        if period == "today":
            return today, today
        if period == "this_week":
            week_start = lang_week_start(self.env)  # 1 = Monday ... 7 = Sunday
            offset = (today.isoweekday() - week_start) % 7
            return today - timedelta(days=offset), today
        if period == "this_quarter":
            return date(today.year, 3 * ((today.month - 1) // 3) + 1, 1), today
        if period == "this_year":
            return date(today.year, 1, 1), today
        if period == "last_12_months":
            return today - relativedelta(months=12) + timedelta(days=1), today
        return today.replace(day=1), today

    @api.model
    def _date_domain(self, model, field, f, compare=False):
        """Domain restricting ``field`` to the period (or the comparison period)."""
        if compare and not f["compare_from"]:
            return None
        if self.env[model]._fields[field].type == "datetime":
            frm, to = (f["dt_compare_from"], f["dt_compare_to"]) if compare else (f["dt_from"], f["dt_to"])
            return [(field, ">=", fields.Datetime.to_string(frm)), (field, "<", fields.Datetime.to_string(to))]
        frm, to = (f["compare_from"], f["compare_to"]) if compare else (f["date_from"], f["date_to"])
        return [(field, ">=", fields.Date.to_string(frm)), (field, "<=", fields.Date.to_string(to))]

    @api.model
    def _company_domain(self, f, field="company_id", allow_shared=False):
        domain = [(field, "in", f["company_ids"])]
        return ["|", (field, "=", False)] + domain if allow_shared else domain

    @api.model
    def _month_buckets(self, f, count=12, years_back=0):
        """``count`` months ending with the month of ``date_to`` -> list of ``(first_day, last_day)``."""
        last = f["date_to"].replace(day=1) - relativedelta(years=years_back)
        firsts = [last - relativedelta(months=i) for i in reversed(range(count))]
        return [(d, d + relativedelta(months=1, days=-1)) for d in firsts]

    @api.model
    def _monthly_series(self, model, domain, date_field, aggregate, buckets, f):
        """Values of ``aggregate`` (``'__count'`` or ``'field:sum'``) per month bucket, read_group based."""
        Model = self.env[model].with_context(tz=f["tz"])
        is_dt = Model._fields[date_field].type == "datetime"
        first, last = buckets[0][0], buckets[-1][1]
        bounds = [
            (date_field, ">=", fields.Datetime.to_string(f["to_utc"](first)) if is_dt else fields.Date.to_string(first)),
            (date_field, "<" if is_dt else "<=",
             fields.Datetime.to_string(f["to_utc"](last + timedelta(days=1))) if is_dt else fields.Date.to_string(last)),
        ]
        values = {}
        for month, value in self._adx_read_group(Model, domain + bounds, [u'{}:month'.format(date_field)], [aggregate]):
            if month:
                values[(month.year, month.month)] = value or 0.0
        return [values.get((b[0].year, b[0].month), 0.0) for b in buckets]

    # ------------------------------------------------------------------ helpers: valuation (12.0)
    @api.model
    def _valuation_not_supported(self):
        """12.0 has no stock valuation layers: the valuation based indicators are not available."""
        if "stock.valuation.layer" in self.env:
            return None
        return self._unavailable(_("Inventory valuation figures need Odoo 13.0 or later."))

    # ------------------------------------------------------------------ helpers: account types (15.0)
    @api.model
    def _adx_account_type_ids(self, account_types):
        """ids of the 15.0 ``account.account.type`` records behind the 16.0+ ``account_type`` codes."""
        types = self.env["account.account.type"]
        for code in account_types:
            xmlid = ADX_ACCOUNT_TYPES.get(code)
            record = xmlid and self.env.ref(xmlid, raise_if_not_found=False)
            types |= record or types.browse()
        return types.ids

    @api.model
    def _adx_account_type_domain(self, account_types, path="account_id"):
        """``[(path.account_type, 'in', account_types)]`` of 16.0+, on the 15.0 account types."""
        prefix = u'{}.'.format(path) if path else ""
        return [(u'{}user_type_id'.format(prefix), "in", self._adx_account_type_ids(account_types))]

    @api.model
    def _adx_account_type(self, account):
        """The 16.0+ ``account_type`` code of a 15.0 account."""
        xmlid = account.user_type_id.get_external_id().get(account.user_type_id.id)
        return ADX_ACCOUNT_TYPE_CODES.get(xmlid, "")

    # ------------------------------------------------------------------ helpers: read_group (16.0 / 15.0)
    @api.model
    def _adx_read_group(self, model, domain, groupby=(), aggregates=(), having=(), order=None, limit=None):
        """The 17.0+ ``_read_group(domain, groupby, aggregates, having, order, limit)`` on 15.0 / 16.0.

        16.0 only has the dict based ``read_group``; this keeps the formulas of the 18.0 code.
        Returns tuples ``(*groupby values, *aggregate values)``: relational groups are records,
        ``date:<granularity>`` groups the first day of the bucket (a date, or a naive datetime in
        the context timezone for datetime fields), ``field:recordset`` the union of the related
        records, ``__count`` the number of records. ``:week`` buckets start on the language week
        start (16.0 SQL weeks always start on Monday, so days are folded here); ``having`` / ``order``
        on aggregates and ``limit`` are applied in Python on the group rows.
        """
        groupby, aggregates = list(groupby), list(aggregates)
        sql_groupby = [gb[:-len("week")] + "day" if gb.endswith(":week") else gb for gb in groupby]
        # 13.0: non stored related groups (``sale.order.currency_id`` = ``pricelist_id.currency_id``) are
        # grouped on their first stored hop and mapped back; rows of one value are merged below
        related = {}
        for index, gb in enumerate(sql_groupby):
            field = model._fields[gb.split(":")[0]]
            if ":" not in gb and not field.store and field.related:
                path = field.related.split(".") if isinstance(field.related, string_types) else list(field.related)
                related[index] = ".".join(path[1:])
                sql_groupby[index] = path[0]
        specs = [u'adx{}:{}({})'.format(i, 'array_agg' if agg.split(':')[1] == 'recordset' else agg.split(':')[1], agg.split(':')[0]) for i, agg in enumerate(aggregates) if agg != "__count"]
        orderby = None
        order_terms = [term.split() for term in (order or "").split(",") if term.strip()]
        if order_terms and all(term[0] in groupby for term in order_terms):
            orderby = order  # many2one groups follow the comodel order, as in 17.0+
        elif not order_terms:
            orderby = ",".join(sql_groupby)  # many2one groups are re-sorted by id below (15.0 has no ``.id``)
        raw = read_group_raw(model, domain, specs, sql_groupby, orderby=orderby or False)
        tz = pytz.timezone(model.env.context["tz"]) if model.env.context.get("tz") in pytz.all_timezones_set \
            else None
        week_start = lang_week_start(self.env)

        def group_value(spec, data):
            field = model._fields[spec.split(":")[0]]
            value = data[spec]
            if field.type in ("many2one", "many2many"):
                return model.env[field.comodel_name].browse(value[0] if value else ())
            if field.type in ("date", "datetime"):
                if not value:
                    return False
                start = value[0].split("/")[0]  # 15.0 raw groups: ("<from>/<to>", label)
                if field.type == "date":
                    return to_date(start)
                start = to_datetime(start)
                return pytz.UTC.localize(start).astimezone(tz).replace(tzinfo=None) if tz else start
            return value

        def aggregate_value(index, agg, data):
            if agg == "__count":
                return data["__count"]
            fname, func = agg.split(":")
            if u'adx{}'.format(index) not in data:
                # 16.0 read_group drops aggregates of a grouped field: min / max of a field grouped
                # by itself (or by day) is the group value
                spec = next(gb for gb in sql_groupby if gb.split(":")[0] == fname)
                if func not in ("min", "max") or spec.split(":")[1:] not in ([], ["day"]):
                    raise ValueError(u'cannot aggregate {} grouped by {} on 15.0'.format(agg, spec))
                return group_value(spec, data)
            value = data[u'adx{}'.format(index)]
            if func == "recordset":
                field = model._fields[fname]
                ids = sorted({i for i in value or () if i})
                return model.env[field.comodel_name if field.relational else model._name].browse(ids)
            if model._fields[fname].type in ("date", "datetime") and isinstance(value, string_types):
                # 11.0 reads SQL dates as strings
                return to_date(value) if model._fields[fname].type == "date" else to_datetime(value)
            if value is None:  # NULL aggregate (no row): the 17.0+ empty values
                return 0 if func in ("count", "count_distinct") else [] if func == "array_agg" else False
            return value

        rows = OrderedDict()  # keeps the SQL order (Python 3.5 dicts are unordered)
        for data in raw:
            keys = []
            for index, (spec, final) in enumerate(zip(sql_groupby, groupby)):
                value = group_value(spec, data)
                if index in related:
                    value = value.mapped(related[index]) if value else value
                if final.endswith(":week") and value:
                    value -= timedelta(days=(value.isoweekday() - week_start) % 7)
                keys.append(value)
            values = [aggregate_value(i, agg, data) for i, agg in enumerate(aggregates)]
            key = tuple(keys)
            if key in rows:  # several days of one week: only additive aggregates are merged
                if any(agg != "__count" and not agg.endswith((":sum", ":count")) for agg in aggregates):
                    raise ValueError("only sum / count aggregates can be grouped by week or a related field")
                values = [(old or 0) + (new or 0) for old, new in zip(rows[key], values)]
            rows[key] = values
        result = [key + tuple(values) for key, values in rows.items()]

        def aggregate_at(row, agg):
            return row[len(groupby) + aggregates.index(agg)]

        operators = {">": float.__gt__, ">=": float.__ge__, "<": float.__lt__, "<=": float.__le__,
                     "=": float.__eq__, "!=": float.__ne__}
        for agg, operator, value in having or ():
            result = [row for row in result if operators[operator](float(aggregate_at(row, agg) or 0.0), float(value))]
        if not order_terms:
            result.sort(key=lambda row: tuple(
                (0, value.id) if isinstance(value, models.BaseModel) else (1, 0) if value is False else (0, value)
                for value in row[:len(groupby)]))
        if order_terms and orderby is None:
            for term in reversed(order_terms):  # aggregate terms only
                result.sort(key=lambda row: aggregate_at(row, term[0]) or 0,
                            reverse=len(term) > 1 and term[1].lower() == "desc")
        return result[:limit] if limit else result

    # ------------------------------------------------------------------ helpers: money
    @api.model
    def _to_company_currency(self, amount, currency, day=None, f=None):
        """Convert ``amount`` in ``currency`` to the current company currency (rate of ``day``)."""
        target = self.env.user.company_id.currency_id
        if not amount or not currency or currency == target:
            return amount or 0.0
        day = day or (f and min(f["date_to"], f["today"])) or context_today(self)
        return convert_currency(currency, amount, target, self.env.user.company_id, day, round=False)

    @api.model
    def _sum_converted(self, model, domain, amount_field, currency_field, f, groupby=()):
        """Σ ``amount_field`` converted to the company currency.

        Grouped by currency in SQL then converted per group (no Python loop on records).
        With ``groupby`` returns ``{group_key: amount}`` instead of a float.
        """
        groupby = list(groupby)
        rows = self._adx_read_group(self.env[model], domain, groupby + [currency_field], [u'{}:sum'.format(amount_field)])
        result = {}
        for row in rows:
            keys, currency, amount = row[:-2], row[-2], row[-1]
            key = tuple(keys) if len(keys) > 1 else (keys[0] if keys else None)
            result[key] = result.get(key, 0.0) + self._to_company_currency(amount, currency, f=f)
        return result if groupby else result.get(None, 0.0)

    # ------------------------------------------------------------------ helpers: payloads
    @api.model
    def _compare(self, current, previous):
        delta = None
        if current is not None and previous not in (None, False) and previous != 0:
            delta = (current - previous) / abs(previous) * 100.0
        return {"value": current, "previous": previous, "delta_pct": delta}

    @api.model
    def _ratio(self, numerator, denominator, factor=100.0):
        """``numerator / denominator * factor``, or None when there is nothing to divide by.

        None is displayed as "–" (no data), never as 0 (R-1 / R-11).
        """
        if not denominator:
            return None
        return numerator / denominator * factor

    @api.model
    def _kpi(self, label, value, previous=None, fmt="number", action=None, higher_is_better=True,
             target=None, trend=None, sub=None):
        payload = self._compare(value, previous)
        payload.update(
            available=True, label=label, format=fmt, action=action, higher_is_better=higher_is_better,
            target=target, trend=trend, sub=sub or [],
        )
        return payload

    @api.model
    def _chart(self, title, chart_type, labels, datasets, fmt="number", **extra):
        """``datasets``: ``[{label, data, type?, actions?: [action per point], action?}]``."""
        return dict(available=True, title=title, type=chart_type, labels=labels, datasets=datasets,
                    format=fmt, **extra)

    @api.model
    def _gauge(self, title, value, target=None, bands=None, minimum=0, maximum=100, fmt="percent", action=None):
        return dict(available=True, title=title, type="gauge", value=value, target=target, min=minimum,
                    max=maximum, bands=bands or [], format=fmt, action=action)

    @api.model
    def _adx_table(self, title, columns, rows, limit=10):
        """``columns``: ``[{name, label, format}]``.

        Each row may carry ``_action`` (opened on click) and ``_button``
        ``{label, model, method, res_id}``: a public method called on the record, which must
        check access itself; the dashboard is reloaded afterwards.
        """
        return dict(available=True, title=title, columns=columns, rows=rows, limit=limit)

    @api.model
    def _unavailable(self, reason, error=False):
        return {"available": False, "reason": reason, "error": error}

    @api.model
    def _requires_module(self, module, label):
        """Return an ``_unavailable`` payload when ``module`` is not installed, else None."""
        if not self._adx_module_installed(module):
            return self._unavailable(_("Install %(app)s to see this indicator.") % {"app": label})
        return None

    @api.model
    def _drilldown_action(self, model, domain, name, views=("list", "form", "pivot", "graph"), context=None):
        return {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": model,
            "domain": domain,
            # 15.0: the web client knows "list" (and load_views maps it to the "tree" arch)
            "views": [(False, view) for view in views],
            "target": "current",
            "context": context or {},
        }
