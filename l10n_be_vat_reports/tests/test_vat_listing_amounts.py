# Copyright 2026 Nero Charge BV
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo.fields import Command
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

from .common import TestVatReportsCommon

NS = {"ns2": "http://www.minfin.fgov.be/ClientListingConsignment"}


@tagged("post_install", "-at_install")
class TestVatListingAmounts(TestVatReportsCommon):
    """The client listing of one year, with amounts worked out by hand, made by an accountant
    without admin rights:

    =========================  ===========================  ===========  =======
    client                     invoices in 2027             turnover     VAT
    =========================  ===========================  ===========  =======
    A BE0477472701             1.000,00 at 21%, credit       800,00       168,00
                               note 200,00 at 21%
    B BE0403170701             300,00 at 6%                  300,00        18,00
    C BE0202239951             200,00 at 21%: under 250      left out
    D FR (intra-EU, 0%)        1.000,00                      left out (not Belgian)
    E private, no VAT number   500,00 at 21%                 left out
    A                          400,00 at 21% on 1/1/2028     left out (other year)
    A                          999,00 draft                  left out
    =========================  ===========================  ===========  =======
    Total: 1.100,00 turnover, 186,00 VAT, 2 clients.
    """

    @classmethod
    @AccountTestInvoicingCommon.setup_country("be")
    def setUpClass(cls):
        super().setUpClass()
        company = cls.env.company
        company.partner_id.write({"vat": "BE0417497106", "phone": "+32 470 12 34 56"})
        cls.accountant = cls.env["res.users"].create({
            "name": "Boekhouder", "login": "boekhouder.listing",
            "company_id": company.id, "company_ids": [Command.set(company.ids)],
            "group_ids": [Command.set([cls.env.ref("base.group_user").id,
                                       cls.env.ref("account.group_account_user").id])],
        })
        assert not cls.accountant.has_group("base.group_system")
        Partner = cls.env["res.partner"]
        cls.a = Partner.create({"name": "Klant A", "vat": "BE0477472701"})
        cls.b = Partner.create({"name": "Klant B", "vat": "BE 0403.170.701"})
        cls.c = Partner.create({"name": "Klant C", "vat": "BE0202239951"})
        cls.d = Partner.create({"name": "Client D", "vat": "FR23334175221",
                                "country_id": cls.env.ref("base.fr").id})
        cls.e = Partner.create({"name": "Particulier E"})
        tax21 = cls._chart(cls, "attn_VAT-OUT-21-S")
        tax6 = cls._chart(cls, "attn_VAT-OUT-06-L")
        tax_eu = cls._chart(cls, "attn_VAT-OUT-00-EU-S")
        post = [
            ("out_invoice", cls.a, 1000.0, tax21, "2027-03-01"),
            ("out_refund", cls.a, 200.0, tax21, "2027-04-01"),
            ("out_invoice", cls.b, 300.0, tax6, "2027-05-01"),
            ("out_invoice", cls.c, 200.0, tax21, "2027-06-01"),
            ("out_invoice", cls.d, 1000.0, tax_eu, "2027-07-01"),
            ("out_invoice", cls.e, 500.0, tax21, "2027-08-01"),
            ("out_invoice", cls.a, 400.0, tax21, "2028-01-01"),
        ]
        for move_type, partner, price, tax, day in post:
            cls._move(cls, move_type, partner, price, tax, day).action_post()
        cls._move(cls, "out_invoice", cls.a, 999.0, tax21, "2027-09-01")  # draft

    def _chart(self, name):
        return self.env["account.chart.template"].with_company(self.env.company).ref(name)

    def _move(self, move_type, partner, price, tax, day):
        return self.env["account.move"].create({
            "move_type": move_type, "partner_id": partner.id, "invoice_date": day, "date": day,
            "invoice_line_ids": [Command.create({
                "name": "Verhuur", "price_unit": price, "quantity": 1.0, "tax_ids": [Command.set(tax.ids)],
                "account_id": self.company_data["default_account_revenue"].id})],
        })

    def test_listing_2027(self):
        listing = self.env["partner.vat.list"].with_user(self.accountant).create({"year": "2027"})
        self.assertEqual(listing.limit_amount, 250)
        listing.get_partners()
        rows = {c.vat: (c.turnover, c.vat_amount) for c in listing.partner_ids}
        self.assertEqual(rows, {"BE0477472701": (800.0, 168.0), "BE0403170701": (300.0, 18.0)})
        self.assertEqual((listing.total_turnover, listing.total_vat), (1100.0, 186.0))

        xml = self._get_xml_from_report_action(listing.create_xml())
        node = xml.xpath("//ns2:ClientListing", namespaces=NS)[0]
        self.assertEqual(node.get("ClientsNbr"), "2")
        self.assertEqual(node.get("TurnOverSum"), "1100.00")
        self.assertEqual(node.get("VATAmountSum"), "186.00")
        self.assertEqual(xml.xpath("//ns2:Period", namespaces=NS)[0].text, "2027")
        clients = {
            c.find("ns2:CompanyVATNumber", NS).text: (c.find("ns2:TurnOver", NS).text, c.find("ns2:VATAmount", NS).text)
            for c in xml.xpath("//ns2:Client", namespaces=NS)
        }
        self.assertEqual(clients, {"0477472701": ("800.00", "168.00"), "0403170701": ("300.00", "18.00")})
        declarant = xml.xpath("//ns2:Declarant", namespaces=NS)[0]
        self.assertEqual(declarant.find("{http://www.minfin.fgov.be/InputCommon}VATNumber").text, "0417497106")
        self.assertEqual(declarant.find("{http://www.minfin.fgov.be/InputCommon}Phone").text, "+32470123456")

    def test_limit_lowered_takes_c(self):
        listing = self.env["partner.vat.list"].with_user(self.accountant).create({"year": "2027", "limit_amount": 200})
        listing.get_partners()
        self.assertEqual(len(listing.partner_ids), 3)
        self.assertEqual((listing.total_turnover, listing.total_vat), (1300.0, 228.0))
