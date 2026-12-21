"""Small 15.0+ helpers missing from 14.0."""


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


def get_lang(env):
    """``odoo.tools.misc.get_lang`` (13.0+) on 12.0: the context language, else en_US."""
    return env["res.lang"]._lang_get(env.context.get("lang") or "en_US")
