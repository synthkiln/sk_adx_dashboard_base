# -*- coding: utf-8 -*-
"""Small helpers of newer Odoo versions missing from 11.0 / 12.0 / 14.0."""
from __future__ import absolute_import, division, print_function
import re
from datetime import date, datetime, time, timedelta

import pytz

from odoo import fields
from odoo.osv import expression

try:
    string_types = basestring  # noqa: F821 (Python 2)
except NameError:
    string_types = str

REGEX_FIELD_AGG = re.compile(r'(\w+)(?::(\w+)(?:\((\w+)\))?)?$')


class Command(object):
    """``odoo.fields.Command`` (15.0+) on 14.0: the x2many write tuples."""

    CREATE, UPDATE, DELETE, UNLINK, LINK, CLEAR, SET = range(7)

    @staticmethod
    def create(values):
        return (0, 0, values)

    @staticmethod
    def update(record_id, values):
        return (1, record_id, values)

    @staticmethod
    def delete(record_id):
        return (2, record_id, 0)

    @staticmethod
    def unlink(record_id):
        return (3, record_id, 0)

    @staticmethod
    def link(record_id):
        return (4, record_id, 0)

    @staticmethod
    def clear():
        return (5, 0, 0)

    @staticmethod
    def set(record_ids):
        return (6, 0, list(record_ids))


def week_start(env):
    """First day of the week, 1 = Monday ... 7 = Sunday (11.0 languages have no ``week_start``: Monday)."""
    return int(getattr(get_lang(env), "week_start", 1) or 1)


def get_lang(env):
    """``odoo.tools.misc.get_lang`` (13.0+) on 12.0: the context language, else en_US."""
    return env["res.lang"]._lang_get(env.context.get("lang") or "en_US")


def to_date(value):
    """``fields.Date.to_date`` (12.0+) on 11.0, where record dates are strings."""
    if not value:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return fields.Date.from_string(value[:10])


def to_datetime(value):
    """``fields.Datetime.to_datetime`` (12.0+) on 11.0."""
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())
    return fields.Datetime.from_string(value if len(value) > 10 else value + " 00:00:00")


def context_today(record):
    """``fields.Date.context_today`` as a date (11.0 returns a string)."""
    return to_date(fields.Date.context_today(record))


def convert_currency(from_currency, amount, to_currency, company, day, round=True):
    """``res.currency._convert`` (12.0+) on 11.0: rate of ``day``."""
    day = fields.Date.to_string(to_date(day)) if day else fields.Date.today()
    return from_currency.with_context(date=day, company_id=company.id).compute(amount, to_currency, round=round)


def read_group_raw(model, domain, specs, groupby, orderby=False):
    """The 12.0 eager ``_read_group_raw`` (``name:func(field)`` aggregate specs) on 10.0 / 11.0.

    11.0 read_group only aggregates plain field names with their ``group_operator``.
    """
    model.check_access_rights("read")
    query = model._where_calc(domain)
    groupby = list(groupby)
    annotated = [model._read_group_process_groupby(gb, query) for gb in groupby]
    groupby_fields = [g["field"] for g in annotated]
    groupby_dict = {gb["groupby"]: gb for gb in annotated}
    model._apply_ir_rules(query, "read")
    aggregated, select_terms = [], []
    for spec in specs:
        if spec == "__count":
            continue
        name, func, fname = REGEX_FIELD_AGG.match(spec).groups()
        fname = fname or name
        func = func or model._fields[fname].group_operator
        if fname in groupby_fields:
            continue
        aggregated.append(name)
        expr = model._inherits_join_calc(model._table, fname, query)
        if func.lower() == "count_distinct":
            select_terms.append('COUNT(DISTINCT %s) AS "%s"' % (expr, name))
        else:
            select_terms.append('%s(%s) AS "%s"' % (func, expr, name))
    for gb in annotated:
        select_terms.append('%s as "%s" ' % (gb["qualified_field"], gb["groupby"]))
    groupby_terms, orderby_terms = model._read_group_prepare(
        orderby or ",".join(groupby), aggregated, annotated, query)
    from_clause, where_clause, params = query.get_sql()
    sql = u'SELECT min("{t}".id) AS id, count("{t}".id) AS "__count" {extra} FROM {frm} {where} {gb} {ob}'.format(
        t=model._table, extra="".join(", " + term for term in select_terms), frm=from_clause,
        where="WHERE " + where_clause if where_clause else "",
        gb="GROUP BY " + ",".join(groupby_terms) if groupby_terms else "",
        ob="ORDER BY " + ",".join(orderby_terms) if orderby_terms else "")
    model._cr.execute(sql, params)
    fetched = model._cr.dictfetchall()
    if not groupby_fields:
        return fetched
    many2ones = list({gb["field"] for gb in annotated if gb["type"] == "many2one"})
    if many2ones:  # 10.0: no _read_group_resolve_many2one_fields, read on the first record of each group
        values = {row["id"]: row for row in model.browse([r["id"] for r in fetched]).read(many2ones)}
        for row in fetched:
            row.update((name, values[row["id"]][name]) for name in many2ones)
    data = [{k: model._read_group_prepare_data(k, v, groupby_dict) for k, v in row.items()} for row in fetched]
    return [model._read_group_format_result(d, annotated, groupby, domain) for d in data]


def OR(domains):
    """``expression.OR`` normalising each domain first, as 12.0+ does (11.0 concatenates them as given)."""
    return expression.OR([expression.normalize_domain(domain) for domain in domains])


def AND(domains):
    """``expression.AND`` normalising each domain first, as 12.0+ does."""
    return expression.AND([expression.normalize_domain(domain) for domain in domains])


def day_work_intervals(calendar, tz, day, public_holidays=False):
    """Work intervals of ``calendar`` on the local ``day`` in ``tz``, as naive UTC ``(start, stop)``.

    10.0 calendars work in the context timezone, day by day (``get_working_intervals_of_day``);
    ``public_holidays`` removes the calendar leaves not linked to a resource.
    """
    # working hours are configuration metadata: 10.0 HR officers cannot read calendars, hence sudo
    intervals = calendar.sudo().with_context(tz=tz).get_working_intervals_of_day(
        start_dt=datetime.combine(day, time.min), compute_leaves=public_holidays)
    return [(interval[0], interval[1]) for interval in intervals]


def local_days(tz, dt_start, dt_end):
    """Local days in ``tz`` covering the naive UTC ``[dt_start, dt_end)``."""
    zone = pytz.timezone(tz) if tz in pytz.all_timezones_set else pytz.utc
    day = pytz.utc.localize(dt_start).astimezone(zone).date()
    last = pytz.utc.localize(dt_end - timedelta(microseconds=1)).astimezone(zone).date()
    while day <= last:
        yield day
        day += timedelta(days=1)


def work_hours(calendar, tz, dt_start, dt_end, public_holidays=True):
    """Working hours of ``calendar`` in ``tz`` inside the naive UTC ``[dt_start, dt_end)``."""
    seconds = 0.0
    for day in local_days(tz, dt_start, dt_end):
        for begin, stop in day_work_intervals(calendar, tz, day, public_holidays):
            seconds += max((min(stop, dt_end) - max(begin, dt_start)).total_seconds(), 0.0)
    return seconds / 3600.0
