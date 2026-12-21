"""Small helpers of newer Odoo versions missing from 11.0 / 12.0 / 14.0."""
import re
from datetime import date, datetime

from odoo import fields
from odoo.osv import expression

REGEX_FIELD_AGG = re.compile(r'(\w+)(?::(\w+)(?:\((\w+)\))?)?$')


class Command:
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
    """The 12.0 eager ``_read_group_raw`` (``name:func(field)`` aggregate specs) on 11.0.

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
    sql = 'SELECT min("{t}".id) AS id, count("{t}".id) AS "__count" {extra} FROM {frm} {where} {gb} {ob}'.format(
        t=model._table, extra="".join(", " + term for term in select_terms), frm=from_clause,
        where="WHERE " + where_clause if where_clause else "",
        gb="GROUP BY " + ",".join(groupby_terms) if groupby_terms else "",
        ob="ORDER BY " + ",".join(orderby_terms) if orderby_terms else "")
    model._cr.execute(sql, params)
    fetched = model._cr.dictfetchall()
    if not groupby_fields:
        return fetched
    model._read_group_resolve_many2one_fields(fetched, annotated)
    data = [{k: model._read_group_prepare_data(k, v, groupby_dict) for k, v in row.items()} for row in fetched]
    return [model._read_group_format_result(d, annotated, groupby, domain) for d in data]


def OR(domains):
    """``expression.OR`` normalising each domain first, as 12.0+ does (11.0 concatenates them as given)."""
    return expression.OR([expression.normalize_domain(domain) for domain in domains])


def AND(domains):
    """``expression.AND`` normalising each domain first, as 12.0+ does."""
    return expression.AND([expression.normalize_domain(domain) for domain in domains])
