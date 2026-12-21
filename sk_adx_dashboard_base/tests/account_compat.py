# -*- coding: utf-8 -*-
"""11.0 / 12.0 test helpers: what the finance / executive tests use from the 13.0+ ``AccountTestInvoicingCommon``.

12.0 invoices are ``account.invoice`` records: ``create_invoice`` creates one, validates it and returns its
journal entry (``account.move``), so the tests keep reading ``line_ids`` / ``move_id`` as on 13.0+.
Imported only by test modules of dashboards that depend on ``account``.
"""
from __future__ import absolute_import, division, print_function
from odoo import fields
from .compat import SavepointCase, create_multi

SALE_TYPES = ("out_invoice", "out_refund")


class AdxInvoicingCommon(SavepointCase):

    @classmethod
    def setUpClass(cls):
        super(AdxInvoicingCommon, cls).setUpClass()
        cls.chart_template = cls.env.ref("l10n_generic_coa.configurable_chart_template", raise_if_not_found=False)
        if not cls.chart_template:
            cls.skipTest(cls, "Accounting tests need the generic chart of accounts.")
        # a fresh company (as on 13.0+): the demo company has its own invoices and bank statements
        cls.company_data = cls.setup_company_data("company_1_data")
        cls.env.user.company_id = cls.company_data["company"]
        cls.currency_data = cls.setup_multi_currency_data()
        cls.partner_a = cls.env["res.partner"].create({"name": "partner_a", "company_id": False})

    @classmethod
    def _company_data(cls, company):
        Account, Journal = cls.env["account.account"], cls.env["account.journal"]

        def account(xmlid):
            return Account.search([("company_id", "=", company.id),
                                   ("user_type_id", "=", cls.env.ref(xmlid).id)], limit=1)

        def journal(journal_type):
            return Journal.search([("company_id", "=", company.id), ("type", "=", journal_type)], limit=1)

        return {
            "company": company,
            "currency": company.currency_id,
            "default_account_revenue": account("account.data_account_type_revenue"),
            "default_account_expense": account("account.data_account_type_expenses"),
            "default_account_receivable": account("account.data_account_type_receivable"),
            "default_account_payable": account("account.data_account_type_payable"),
            "default_journal_sale": journal("sale"),
            "default_journal_purchase": journal("purchase"),
            "default_journal_bank": journal("bank"),
            "default_journal_cash": journal("cash"),
            "default_journal_misc": journal("general"),
            # 11.0: the default taxes are ir.default values, not company fields
            "default_tax_sale": cls.env["account.tax"].search(
                [("company_id", "=", company.id), ("type_tax_use", "=", "sale")], limit=1),
            "default_tax_purchase": cls.env["account.tax"].search(
                [("company_id", "=", company.id), ("type_tax_use", "=", "purchase")], limit=1),
        }

    @classmethod
    def setup_company_data(cls, company_name, chart_template=None, **kwargs):
        """A new company with the generic chart of accounts (12.0 loads it for the user's current company)."""
        company = cls.env["res.company"].create(dict(name=company_name, **kwargs))
        user = cls.env.user
        current = user.company_id
        user.write({"company_ids": [(4, company.id)], "company_id": company.id})
        (chart_template or cls.chart_template).try_loading_for_current_company()
        user.company_id = current
        if "stock.warehouse" in cls.env and not cls.env["stock.warehouse"].search([("company_id", "=", company.id)]):
            cls.env["stock.warehouse"].create({"name": company_name, "code": "W%d" % company.id,
                                               "company_id": company.id})
        return cls._company_data(company)

    @classmethod
    def setup_multi_currency_data(cls, rate2016=3.0, rate2017=2.0):
        currency = cls.env["res.currency"].create({
            "name": "Gold Coin", "symbol": u"☺", "rounding": 0.001, "position": "after",
            "currency_unit_label": "Gold", "currency_subunit_label": "Silver"})
        company = cls.company_data["company"]
        create_multi(cls.env["res.currency.rate"], [
            {"name": "2016-01-01", "rate": rate2016, "currency_id": currency.id, "company_id": company.id},
            {"name": "2017-01-01", "rate": rate2017, "currency_id": currency.id, "company_id": company.id}])
        return {"currency": currency}

    @classmethod
    def create_invoice(cls, move_type, partner, day, lines, due=None, post=True, currency=None, company=None,
                       taxes=None):
        """An ``account.invoice`` with ``lines`` = [(amount, account or None[, product])].

        Returns its journal entry once validated (``post``), else the draft invoice.
        """
        company = company or cls.company_data["company"]
        data = cls._company_data(company)
        sale = move_type in SALE_TYPES
        Invoice = cls.env["account.invoice"].with_context(type=move_type, force_company=company.id,
                                                          company_id=company.id)
        line_vals = []
        for line in lines:
            amount, account, product = (tuple(line) + (None, None))[:3]
            line_vals.append((0, 0, {
                "name": product.name if product else "test line",
                "product_id": product.id if product else False,
                "quantity": 1, "price_unit": amount,
                "account_id": (account or data["default_account_revenue" if sale else "default_account_expense"]).id,
                "invoice_line_tax_ids": [(6, 0, taxes.ids if taxes else [])],
            }))
        invoice = Invoice.create({
            "type": move_type, "partner_id": partner.id, "company_id": company.id,
            "journal_id": data["default_journal_sale" if sale else "default_journal_purchase"].id,
            "account_id": data["default_account_receivable" if sale else "default_account_payable"].id,
            "date_invoice": day, "date": day, "payment_term_id": False, "date_due": due or day,
            "currency_id": (currency or company.currency_id).id,
            "invoice_line_ids": line_vals,
        })
        if not post:
            return invoice
        invoice.action_invoice_open()
        return invoice.move_id

    @classmethod
    def init_invoice(cls, move_type, partner=None, invoice_date=None, post=False, products=None, amounts=None,
                     taxes=None, currency=None):
        """The 14.0 ``init_invoice`` (amount and product lines), on ``create_invoice``."""
        lines = [(amount, None) for amount in amounts or ()] + \
            [(product.lst_price, None, product) for product in products or ()]
        return cls.create_invoice(move_type, partner or cls.partner_a,
                                  invoice_date or fields.Date.from_string("2019-01-01"), lines, post=post,
                                  currency=currency, taxes=taxes)

    @classmethod
    def create_entry(cls, day, line_vals, company=None):
        """A posted miscellaneous journal entry (12.0 entries need their journal)."""
        company = company or cls.company_data["company"]
        move = cls.env["account.move"].create({
            "journal_id": cls._company_data(company)["default_journal_misc"].id, "date": day,
            "company_id": company.id, "line_ids": line_vals})
        move.post()  # 11.0
        return move
