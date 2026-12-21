# -*- coding: utf-8 -*-
"""11.0 test helpers: what the tests use from the 12.0+ ``odoo.tests``.

``tagged`` maps the at_install / post_install tags to the 11.0 decorators, ``new_test_user`` is the 12.0
helper and ``HttpCase.browser_js`` runs the tours in PhantomJS (``phantom_js``).
"""
from __future__ import absolute_import, division, print_function
import contextlib
import logging
import urllib
from datetime import date, datetime

from odoo.tests import common


class _GuardedSetUpClass(type):
    """11.0 keeps the class cursor (and its locks) open when ``setUpClass`` fails, so the next test class
    waits forever: a failing ``setUpClass`` releases it before raising."""

    def __new__(mcs, name, bases, attrs):
        setup = attrs.get("setUpClass")
        if setup is not None:
            func = setup.__func__

            def guarded(cls):
                try:
                    func(cls)
                except Exception:
                    if getattr(cls, "cr", None) is not None and not cls.cr.closed:
                        cls.cr.rollback()
                        cls.cr.close()
                    raise
            attrs["setUpClass"] = classmethod(guarded)
        return super(_GuardedSetUpClass, mcs).__new__(mcs, name, bases, attrs)


class SavepointCase(common.SavepointCase):
    __metaclass__ = _GuardedSetUpClass  # Python 2 metaclass syntax

    @contextlib.contextmanager
    def subTest(self, msg=None, **params):
        """unittest ``subTest`` (Python 3.4+): runs the block, without sub-reporting."""
        yield

    @contextlib.contextmanager
    def assertLogs(self, logger=None, level="INFO"):
        """unittest ``assertLogs`` (Python 3.4+): at least one record of ``level`` or more on ``logger``."""
        records = []
        handler = logging.Handler()
        handler.emit = records.append
        handler.setLevel(getattr(logging, level) if isinstance(level, str) else level)
        log = logging.getLogger(logger)
        log.addHandler(handler)
        try:
            yield records
        finally:
            log.removeHandler(handler)
        self.assertTrue(records, "no logs of level %s or higher on %s" % (level, logger))


def tagged(*tags):
    def decorator(cls):
        if "post_install" in tags:
            cls = common.post_install(True)(cls)
        if "-at_install" in tags:
            cls = common.at_install(False)(cls)
        return cls
    return decorator


def new_test_user(env, login="", groups="base.group_user", context=None, **kwargs):
    """The 12.0 ``odoo.tests.new_test_user``."""
    if not login:
        raise ValueError("New users require at least a login")
    values = dict(kwargs, login=login, groups_id=[(6, 0, [env.ref(g).id for g in groups.split(",")])])
    values.setdefault("name", "%s (%s)" % (login, groups))
    values.setdefault("email", login if "@" in login else "%s.%s@example.com" % (login[0], login[0]))
    return env["res.users"].with_context(**(context or {})).create(values)


class _Response(object):
    """The ``status_code`` / ``content`` of a 11.0+ (requests) response, from a 10.0 urllib2 one."""

    def __init__(self, status_code, content):
        self.status_code, self.content = status_code, content


class HttpCase(common.HttpCase):

    def url_open(self, url, data=None, timeout=10):
        """10.0 posts ``data`` as is (urllib2): encode the form fields as 11.0 (requests) does."""
        if isinstance(data, dict):
            data = urllib.urlencode({key: value.encode("utf-8") if isinstance(value, unicode) else value  # noqa: F821
                                     for key, value in data.items()})
        response = super(HttpCase, self).url_open(url, data=data, timeout=timeout)
        return _Response(response.code, response.read())


    def browser_js(self, url_path, code, ready="window", login=None, timeout=120, **kw):
        """12.0+ Chrome tours -> 11.0 PhantomJS."""
        return self.phantom_js(url_path, code, ready=ready, login=login, timeout=timeout, **kw)


def create_multi(model, vals_list):
    """``model.create(vals_list)`` (12.0+ batch create) on 11.0."""
    records = model.browse()
    for vals in vals_list:
        records |= model.create(vals)
    return records


def now():
    """``fields.Datetime.now()`` as a datetime (11.0 returns a string)."""
    return datetime.now().replace(microsecond=0)


def today():
    """``fields.Date.today()`` as a date (11.0 returns a string)."""
    return date.today()


def transfer(picking, qty=None):
    """Validate ``picking`` with ``qty`` done on each operation (default: everything).

    10.0 has no ``quantity_done`` on moves: the pickings are processed through their pack operations
    (reserved, or forced when there is no stock); ``do_transfer`` creates the backorder of the rest.
    """
    if picking.state == "draft":
        picking.action_confirm()
    if picking.state != "assigned":
        picking.action_assign()
    if picking.state != "assigned":
        picking.force_assign()
    if not picking.pack_operation_ids:
        picking.do_prepare_partial()
    for operation in picking.pack_operation_ids:  # as do_new_transfer: the operations carry the done quantity
        done = operation.product_qty if qty is None else qty
        if done > 0:
            operation.write({"product_qty": done, "qty_done": done})
        else:
            operation.unlink()
    picking.do_transfer()
    return picking


def standard_calendar(env, name, **vals):
    """A 40 h calendar (Monday-Friday 8-12 / 13-17): 10.0 calendars have no default attendances."""
    attendances = [(0, 0, {"name": "%s %s" % (day, start), "dayofweek": str(day), "hour_from": start,
                           "hour_to": start + 4}) for day in range(5) for start in (8, 13)]
    return env["resource.calendar"].create(dict(vals, name=name, attendance_ids=attendances))
