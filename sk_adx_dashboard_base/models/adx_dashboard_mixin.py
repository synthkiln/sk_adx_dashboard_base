import copy
import json
import logging
import time
from datetime import date, datetime, timedelta

import pytz
from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models, tools
from odoo.exceptions import AccessError
from odoo.tools.misc import get_lang

_logger = logging.getLogger(__name__)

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
    def get_filter_options(self):
        """Selectable values of the filters this dashboard enables (read with the user's rights)."""
        self._adx_check_access()
        options = {
            "companies": [{"id": c.id, "name": c.name} for c in self.env.companies],
        }
        for key in self._adx_filters:
            model, domain = EXTRA_FILTERS[key]
            if model in self.env and self.env[model].check_access_rights("read", raise_exception=False):
                records = self.env[model].search(domain, limit=200)
                options[key] = [{"id": r.id, "name": r.display_name} for r in records]
        return options

    @tools.ormcache("self.env.uid", "tuple(self.env.companies.ids)", "self.env.lang", "key", "bucket")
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
        start = time.perf_counter()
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
        _logger.debug("%s computed in %.3fs", self._name, time.perf_counter() - start)
        return data

    def _adx_run_card(self, card):
        start = time.perf_counter()
        try:
            with self.env.cr.savepoint(flush=False):
                payload = card["compute"]()
        except AccessError:
            payload = self._unavailable(_("You do not have access to the data of this card."))
        except Exception:
            _logger.exception("ADX dashboard card %s.%s failed", self._name, card["key"])
            payload = self._unavailable(_("This card could not be computed."), error=True)
        _logger.debug("%s card %s: %.3fs", self._name, card["key"], time.perf_counter() - start)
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
        today = filters.get("today") and fields.Date.to_date(filters["today"]) or \
            datetime.now(pytz.UTC).astimezone(tz).date()
        period = filters.get("period") if filters.get("period") in PERIODS else "this_month"
        compare = filters.get("compare") if filters.get("compare") in COMPARES else "previous_period"

        if period == "custom" and filters.get("date_from") and filters.get("date_to"):
            date_from = fields.Date.to_date(filters["date_from"])
            date_to = fields.Date.to_date(filters["date_to"])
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

        allowed = self.env.companies.ids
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
            "currency": self.env.company.currency_id,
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
            week_start = int(get_lang(self.env).week_start)  # 1 = Monday ... 7 = Sunday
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
        for month, value in Model._read_group(domain + bounds, [f"{date_field}:month"], [aggregate]):
            if month:
                values[(month.year, month.month)] = value or 0.0
        return [values.get((b[0].year, b[0].month), 0.0) for b in buckets]

    # ------------------------------------------------------------------ helpers: money
    @api.model
    def _to_company_currency(self, amount, currency, day=None, f=None):
        """Convert ``amount`` in ``currency`` to the current company currency (rate of ``day``)."""
        target = self.env.company.currency_id
        if not amount or not currency or currency == target:
            return amount or 0.0
        day = day or (f and min(f["date_to"], f["today"])) or fields.Date.context_today(self)
        return currency._convert(amount, target, self.env.company, day, round=False)

    @api.model
    def _sum_converted(self, model, domain, amount_field, currency_field, f, groupby=()):
        """Σ ``amount_field`` converted to the company currency.

        Grouped by currency in SQL then converted per group (no Python loop on records).
        With ``groupby`` returns ``{group_key: amount}`` instead of a float.
        """
        groupby = list(groupby)
        rows = self.env[model]._read_group(domain, groupby + [currency_field], [f"{amount_field}:sum"])
        result = {}
        for row in rows:
            *keys, currency, amount = row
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
            return self._unavailable(_("Install %(app)s to see this indicator.", app=label))
        return None

    @api.model
    def _drilldown_action(self, model, domain, name, views=("list", "form", "pivot", "graph"), context=None):
        return {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": model,
            "domain": domain,
            "views": [(False, view) for view in views],
            "target": "current",
            "context": context or {},
        }
