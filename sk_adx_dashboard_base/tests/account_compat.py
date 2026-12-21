"""13.0 test helpers: the 14.0+ ``AccountTestInvoicingCommon`` API used by the finance / executive tests.

Imported only by test modules of dashboards that depend on ``account``.
"""
from odoo import fields
from odoo.tests import Form

from odoo.addons.account.tests.account_test_savepoint import AccountTestInvoicingCommon


class AdxInvoicingCommon(AccountTestInvoicingCommon):

    @classmethod
    def setup_company_data(cls, company_name, chart_template=None, **kwargs):
        chart_template = chart_template or cls.env.ref("l10n_generic_coa.configurable_chart_template")
        data = super().setup_company_data(company_name, chart_template, **kwargs)
        data.setdefault("currency", data["company"].currency_id)
        return data

    @classmethod
    def init_invoice(cls, move_type, partner=None, invoice_date=None, post=False, products=None, amounts=None,
                     taxes=None, currency=None):
        """14.0 ``init_invoice``: product lines and / or amount lines, optional taxes, optional post."""
        move_form = Form(cls.env["account.move"].with_context(default_type=move_type))
        move_form.invoice_date = invoice_date or fields.Date.from_string("2019-01-01")
        move_form.date = move_form.invoice_date
        move_form.partner_id = partner or cls.partner_a
        move_form.currency_id = currency or cls.company_data["company"].currency_id
        for product in products or ():
            with move_form.invoice_line_ids.new() as line_form:
                line_form.product_id = product
                if taxes:
                    line_form.tax_ids.clear()
                    for tax in taxes:
                        line_form.tax_ids.add(tax)
        for amount in amounts or ():
            with move_form.invoice_line_ids.new() as line_form:
                line_form.name = "test line"
                line_form.price_unit = amount
                if taxes:
                    line_form.tax_ids.clear()
                    for tax in taxes:
                        line_form.tax_ids.add(tax)
        move = move_form.save()
        if post:
            move.action_post()
        return move
