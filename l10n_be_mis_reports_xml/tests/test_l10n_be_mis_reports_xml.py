# Copyright 2021 Coop IT Easy SC
#   Robin Keunen <robin@coopiteasy.be>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

from datetime import date

from lxml import etree

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

NS = {
    "v": "http://www.minfin.fgov.be/VATConsignment",
    "c": "http://www.minfin.fgov.be/InputCommon",
}


@tagged("post_install", "-at_install")
class TestXMLReports(AccountTestInvoicingCommon):
    @classmethod
    @AccountTestInvoicingCommon.setup_country("be")
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.write({"vat": "BE0477472701", "phone": "+32 470 12 34 56"})
        cls.mr_instance = cls.env["mis.report.instance"].create(
            {
                "name": "Test VAT Report",
                "report_id": cls.env.ref("l10n_be_mis_reports.mis_report_vat").id,
                "date_from": date(2026, 7, 1),
                "date_to": date(2026, 9, 30),
                "company_id": cls.env.company.id,
            }
        )

    def test_be_vat_declaration_wizard(self):
        self.assertTrue(self.mr_instance._is_be_vat_declaration)
        vat_wizard = (
            self.env["be.vat.declaration.wizard"]
            .with_context(active_id=self.mr_instance.id)
            .create({"ask_restitution": True, "period": "quarter"})
        )
        self.assertEqual(vat_wizard.period_value, 3)
        self.assertEqual(vat_wizard.declarant_vat, "0477472701")
        self.assertEqual(vat_wizard.declarant_phone, "0032470123456")
        self.assertTrue(vat_wizard.generate_xml())
        report = self.env.ref(
            "l10n_be_mis_reports_xml.l10n_be_vat_declaration_xml_report"
        )
        xml, _format = self.env["ir.actions.report"]._render(
            report.report_name, vat_wizard.ids
        )
        root = etree.fromstring(xml)
        declaration = root.find("v:VATDeclaration", NS)
        self.assertEqual(
            declaration.findtext("v:Declarant/c:VATNumber", namespaces=NS),
            "0477472701",
        )
        self.assertEqual(declaration.findtext("v:Period/v:Quarter", namespaces=NS), "3")
        self.assertEqual(declaration.findtext("v:Period/v:Year", namespaces=NS), "2026")
        self.assertEqual(declaration.find("v:Ask", NS).get("Restitution"), "YES")

    def test_generate_xml_requires_company_vat(self):
        self.env.company.vat = False
        vat_wizard = (
            self.env["be.vat.declaration.wizard"]
            .with_context(active_id=self.mr_instance.id)
            .create({"period": "quarter"})
        )
        with self.assertRaises(UserError):
            vat_wizard.generate_xml()

    def test_xml_grids_as_accountant(self):
        """An accountant without admin rights exports the grids of posted moves."""
        tax_21 = self.env["account.chart.template"].ref("attn_VAT-OUT-21-L")
        self._create_invoice_one_line(
            price_unit=1000.0,
            tax_ids=tax_21,
            partner_id=self.partner_a,
            invoice_date="2026-08-10",
            post=True,
        )
        user = self.simple_accountman
        self.assertFalse(user.has_group("base.group_system"))
        instance = self.mr_instance.with_user(user)
        vat_wizard = (
            self.env["be.vat.declaration.wizard"]
            .with_user(user)
            .with_context(active_id=instance.id)
            .create({"period": "quarter"})
        )
        self.assertTrue(vat_wizard.generate_xml())
        xml, _format = (
            self.env["ir.actions.report"]
            .with_user(user)
            ._render(
                "l10n_be_mis_reports_xml.l10n_be_vat_declaration_xml_template",
                vat_wizard.ids,
            )
        )
        root = etree.fromstring(xml)
        amounts = {
            amount.get("GridNumber"): amount.text
            for amount in root.iterfind("v:VATDeclaration/v:Data/v:Amount", NS)
        }
        self.assertEqual(amounts.get("3"), "1000.00")
        self.assertEqual(amounts.get("54"), "210.00")
        self.assertEqual(amounts.get("71"), "210.00")

    def _render_quarter(self, date_from, date_to):
        instance = self.env["mis.report.instance"].create(
            {
                "name": "VAT",
                "report_id": self.env.ref("l10n_be_mis_reports.mis_report_vat").id,
                "date_from": date_from,
                "date_to": date_to,
                "company_id": self.env.company.id,
            }
        )
        wizard = (
            self.env["be.vat.declaration.wizard"]
            .with_context(active_id=instance.id)
            .create({"period": "quarter", "client_listing_nihil": True})
        )
        xml, _format = self.env["ir.actions.report"]._render(
            "l10n_be_mis_reports_xml.l10n_be_vat_declaration_xml_template", wizard.ids
        )
        return etree.fromstring(xml)

    def _amounts(self, root):
        return {
            amount.get("GridNumber"): amount.text
            for amount in root.iterfind("v:VATDeclaration/v:Data/v:Amount", NS)
        }

    def test_period_without_grid_88(self):
        """A sale of 1.000,00 at 21% and nothing else: no grid 88. The last grid without a
        value used to leave its GridNumber="88" on ClientListingNihil, which Intervat
        refuses. Rendering now passes the Intervat schema check."""
        self._create_invoice_one_line(
            price_unit=1000.0,
            tax_ids=self.env["account.chart.template"].ref("attn_VAT-OUT-21-L"),
            partner_id=self.partner_a,
            invoice_date="2026-08-10",
            post=True,
        )
        root = self._render_quarter(date(2026, 7, 1), date(2026, 9, 30))
        self.assertEqual(
            self._amounts(root), {"3": "1000.00", "54": "210.00", "71": "210.00"}
        )
        nihil = root.find("v:VATDeclaration/v:ClientListingNihil", NS)
        self.assertEqual((nihil.text, dict(nihil.attrib)), ("YES", {}))

    def test_empty_period_grid_71(self):
        """No moves at all in the quarter: grid 71 at 0.00 is the only amount, as
        Intervat needs grid 71 or 72 in every return."""
        root = self._render_quarter(date(2027, 10, 1), date(2027, 12, 31))
        self.assertEqual(self._amounts(root), {"71": "0.00"})

    def test_broken_file_refused(self):
        """A file that breaks the Intervat schema is refused with the schema, the line
        and the reason."""
        broken = b"""<VATConsignment xmlns="http://www.minfin.fgov.be/VATConsignment"
 xmlns:common="http://www.minfin.fgov.be/InputCommon" VATDeclarationsNbr="1">
<VATDeclaration SequenceNumber="1" DeclarantReference="1">
<Declarant><common:VATNumber>0477472701</common:VATNumber></Declarant>
<Period><Quarter>3</Quarter><Year>2026</Year></Period>
<Data><Amount GridNumber="71">0.00</Amount></Data>
<ClientListingNihil GridNumber="88">NO</ClientListingNihil>
<Ask Restitution="NO" Payment="NO"/>
</VATDeclaration></VATConsignment>"""
        with self.assertRaises(UserError) as error:
            self.env["ir.actions.report"]._check_intervat_xsd(
                broken, "l10n_be_mis_reports_xml/schemas/NewTVA-in_v0_9.xsd"
            )
        message = str(error.exception)
        self.assertIn("Intervat schema NewTVA-in_v0_9.xsd", message)
        self.assertIn("line 7", message)
        self.assertIn("GridNumber", message)
