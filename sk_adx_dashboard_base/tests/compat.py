"""11.0 test helpers: what the tests use from the 12.0+ ``odoo.tests``.

``tagged`` maps the at_install / post_install tags to the 11.0 decorators, ``new_test_user`` is the 12.0
helper and ``HttpCase.browser_js`` runs the tours in PhantomJS (``phantom_js``).
"""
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
        return super().__new__(mcs, name, bases, attrs)


class SavepointCase(common.SavepointCase, metaclass=_GuardedSetUpClass):
    pass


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


class HttpCase(common.HttpCase):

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
