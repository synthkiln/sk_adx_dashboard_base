# -*- coding: utf-8 -*-
from __future__ import absolute_import, division, print_function
import io
import json
import re

from odoo import http
from odoo.http import content_disposition, request
from odoo.tools.misc import xlsxwriter


MAX_ROWS = 10000


class ADXDashboardExport(http.Controller):

    @http.route("/adx_dashboard/export_xlsx", type="http", auth="user", methods=["POST"])
    def export_xlsx(self, data, **kwargs):
        """Write the table rows posted by the client to XLSX.

        Reads nothing from the database: the rows are the ones the user already received
        from ``get_dashboard_data`` (D-11).
        """
        payload = json.loads(data)
        rows = (payload.get("rows") or [])[:MAX_ROWS]
        columns = payload.get("columns") or []
        output = io.BytesIO()
        # cell text is data, never a formula (no CSV/formula injection)
        workbook = xlsxwriter.Workbook(output, {"in_memory": True, "strings_to_formulas": False})
        sheet_name = re.sub(r"[\[\]:*?/\\']", "", payload.get("title") or "")[:31].strip() or "Data"
        sheet = workbook.add_worksheet(sheet_name)
        bold = workbook.add_format({"bold": True})
        for col, column in enumerate(columns):
            sheet.write(0, col, column.get("label") or column.get("name"), bold)
            sheet.set_column(col, col, 18)
        for row_index, row in enumerate(rows, start=1):
            for col, column in enumerate(columns):
                value = row.get(column.get("name"))
                if isinstance(value, (list, dict)):
                    value = json.dumps(value)
                sheet.write(row_index, col, value)
        workbook.close()
        filename = "%s.xlsx" % (payload.get("title") or "dashboard")
        return request.make_response(output.getvalue(), headers=[
            ("Content-Type", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
            ("Content-Disposition", content_disposition(filename)),
        ])
