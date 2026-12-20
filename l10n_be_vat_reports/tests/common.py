# Copyright 2018 ACSONE SA/NV
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from lxml.etree import XML

from odoo.fields import Command

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


class TestVatReportsCommon(AccountTestInvoicingCommon):
    # 20.0: a Belgian company of the test framework instead of base.demo_company_be, so the
    # tests run without demo data, and as an accountant (security/ir.access.csv).
    @classmethod
    @AccountTestInvoicingCommon.setup_country("be")
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref("account.group_account_user")

    @classmethod
    def _chart_tax(cls, name):
        # 20.0: tax xml ids are no longer account.<company id>_<name> for every company.
        return cls.env["account.chart.template"].with_company(cls.env.company).ref(name)

    def _create_test_data(self, invoice_tax):
        company = self.env.company
        company.partner_id.write({"vat": "BE0477472701"})
        self.partner = self.env["res.partner"].create(
            {
                "name": "dummy customer",
                "vat": "BE0477472701",
            }
        )
        invoice = self._create_test_invoice(invoice_tax)
        invoice.action_post()

    def _create_test_invoice(self, invoice_tax):
        company = self.env.company
        account_line = self.env["account.account"].search(
            [
                ("account_type", "=", "income"),
                ("company_ids", "in", company.id),
            ],
            limit=1,
        )
        return self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "company_id": company.id,
                "currency_id": self.env.ref("base.EUR").id,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Computer SC234",
                            "price_unit": 450.0,
                            "quantity": 1.0,
                            "tax_ids": [Command.set(invoice_tax.ids)],
                            "account_id": account_line.id,
                        },
                    )
                ],
                "partner_id": self.partner.id,
            }
        )

    def _get_xml_from_report_action(self, report_action):
        report = self.env["ir.actions.report"]._get_report_from_name(
            report_action["report_name"]
        )
        report_result = report._render(
            report, report_action["context"]["active_ids"][0], {}
        )
        return XML(report_result[0])
