# Copyright 2026 Nero Charge BV
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo.exceptions import UserError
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
        tax21 = cls._chart_tax("attn_VAT-OUT-21-S")
        tax6 = cls._chart_tax("attn_VAT-OUT-06-L")
        tax_eu = cls._chart_tax("attn_VAT-OUT-00-EU-S")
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
        # C has 200.00: listed above 199, not above 200 ("meer dan").
        listing = self.env["partner.vat.list"].with_user(self.accountant).create({"year": "2027", "limit_amount": 200})
        listing.get_partners()
        self.assertEqual(len(listing.partner_ids), 2)
        listing = self.env["partner.vat.list"].with_user(self.accountant).create({"year": "2027", "limit_amount": 199})
        listing.get_partners()
        self.assertEqual(len(listing.partner_ids), 3)
        self.assertEqual((listing.total_turnover, listing.total_vat), (1300.0, 228.0))


    def test_threshold_and_credit_notes_2026(self):
        """The limit is "meer dan 250 euro (excl. btw)" (FOD Financien, Intervat help),
        per client per calendar year, net of credit notes. In 2026:

        ======================  =========================================  =========  =====
        client                  2026                                       turnover   VAT
        ======================  =========================================  =========  =====
        F BE0453834195          250,00 at 21%                              left out (not more than 250)
        G BE0202239951 (C)      250,01 at 21%                              250,01     52,50
        H BE0403170701 (B)      300,00 invoice, 50,00 credit note          left out (net 250,00)
        I BE0477472701 (A)      credit note 100,00 on a 2025 invoice       left out (net -100,00)
        ======================  =========================================  =========  =====
        VAT of G: 250,01 x 21% = 52,5021, rounded 52,50.
        """
        tax21 = self._chart_tax("attn_VAT-OUT-21-S")
        f = self.env["res.partner"].create({"name": "Klant F", "vat": "BE0453834195"})
        for move_type, partner, price, day in [
            ("out_invoice", f, 250.00, "2026-02-01"),
            ("out_invoice", self.c, 250.01, "2026-03-01"),
            ("out_invoice", self.b, 300.00, "2026-04-01"),
            ("out_refund", self.b, 50.00, "2026-05-01"),
            ("out_invoice", self.a, 400.00, "2025-11-01"),
            ("out_refund", self.a, 100.00, "2026-01-15"),
        ]:
            self._move(move_type, partner, price, tax21, day).action_post()
        listing = self.env["partner.vat.list"].with_user(self.accountant).create({"year": "2026"})
        listing.get_partners()
        rows = {c.vat: (c.turnover, c.vat_amount) for c in listing.partner_ids}
        self.assertEqual(rows, {"BE0202239951": (250.01, 52.50)})
        xml = self._get_xml_from_report_action(listing.create_xml())
        node = xml.xpath("//ns2:ClientListing", namespaces=NS)[0]
        self.assertEqual((node.get("ClientsNbr"), node.get("TurnOverSum"), node.get("VATAmountSum")), ("1", "250.01", "52.50"))
        # 2025 holds A's invoice of 400,00 on its own
        listing_2025 = self.env["partner.vat.list"].with_user(self.accountant).create({"year": "2025"})
        listing_2025.get_partners()
        self.assertEqual([(c.vat, c.turnover, c.vat_amount) for c in listing_2025.partner_ids], [("BE0477472701", 400.0, 84.0)])

    def test_vat_without_prefix_and_manager(self):
        """A Belgian client whose VAT number was typed without BE (0417.497.106, country
        Belgium) is listed as BE0417497106; an accounting administrator can make the listing too, also
        without "Show Full Accounting Features". 2028: 400,00 at 21% = 84,00 VAT, plus
        A's 400,00 on 1/1/2028 from setUpClass."""
        j = self.env["res.partner"].create({"name": "Klant J", "vat": "0453.834.195",
                                            "country_id": self.env.ref("base.be").id})
        self._move("out_invoice", j, 400.0, self._chart_tax("attn_VAT-OUT-21-S"), "2028-02-01").action_post()
        manager = self.env["res.users"].create({
            "name": "Beheerder", "login": "beheerder.listing", "company_id": self.env.company.id,
            "company_ids": [Command.set(self.env.company.ids)],
            "group_ids": [Command.set([self.env.ref("account.group_account_manager").id])]})
        # On l10n_be alone the manager lacks account.group_account_user; other modules (for
        # example a "full accounting" setting) can give it, so this is not asserted.
        listing = self.env["partner.vat.list"].with_user(manager).create({"year": "2028"})
        listing.get_partners()
        rows = {c.vat: (c.turnover, c.vat_amount) for c in listing.partner_ids}
        self.assertEqual(rows, {"BE0453834195": (400.0, 84.0), "BE0477472701": (400.0, 84.0)})

    def test_nil_listing(self):
        """No client above the limit in 2029: a nil listing, still to be filed, with
        0 clients and both totals at 0.00 (Intervat: "het bedrag 0,00 invullen")."""
        listing = self.env["partner.vat.list"].with_user(self.accountant).create({"year": "2029"})
        listing.get_partners()
        self.assertFalse(listing.partner_ids)
        self.assertEqual((listing.total_turnover, listing.total_vat), (0.0, 0.0))
        xml = self._get_xml_from_report_action(listing.create_xml())
        node = xml.xpath("//ns2:ClientListing", namespaces=NS)[0]
        self.assertEqual((node.get("ClientsNbr"), node.get("TurnOverSum"), node.get("VATAmountSum")), ("0", "0.00", "0.00"))
        self.assertFalse(xml.xpath("//ns2:Client", namespaces=NS))
        self.assertEqual(xml.xpath("//ns2:Period", namespaces=NS)[0].text, "2029")

    def test_broken_files_refused(self):
        """A listing that breaks its Intervat schema is refused with the schema and the
        reason: here a client without a VAT number, and an intracom client without a code."""
        listing = b"""<ClientListingConsignment xmlns="http://www.minfin.fgov.be/ClientListingConsignment"
 xmlns:common="http://www.minfin.fgov.be/InputCommon" ClientListingsNbr="1">
<ClientListing SequenceNumber="1" ClientsNbr="1" DeclarantReference="1" TurnOverSum="300.00" VATAmountSum="63.00">
<Declarant><common:VATNumber>0417497106</common:VATNumber><common:Name>Nero</common:Name>
<common:Street>Straat 1</common:Street><common:PostCode>2000</common:PostCode>
<common:City>Antwerpen</common:City><common:CountryCode>BE</common:CountryCode>
<common:EmailAddress>a@b.be</common:EmailAddress><common:Phone>032000000</common:Phone></Declarant>
<Period>2027</Period>
<Client SequenceNumber="1"><TurnOver>300.00</TurnOver><VATAmount>63.00</VATAmount></Client>
</ClientListing></ClientListingConsignment>"""
        check = self.env["ir.actions.report"]._check_intervat_xsd
        with self.assertRaises(UserError) as error:
            check(listing, "l10n_be_vat_reports/schemas/NewLK-in_v0_9.xsd")
        self.assertIn("Intervat schema NewLK-in_v0_9.xsd", str(error.exception))
        self.assertIn("CompanyVATNumber", str(error.exception))

        intra = b"""<IntraConsignment xmlns="http://www.minfin.fgov.be/IntraConsignment"
 xmlns:common="http://www.minfin.fgov.be/InputCommon" IntraListingsNbr="1">
<IntraListing SequenceNumber="1" ClientsNbr="1" DeclarantReference="1" AmountSum="450.00">
<Declarant><common:VATNumber>0417497106</common:VATNumber><common:Name>Nero</common:Name>
<common:Street>Straat 1</common:Street><common:PostCode>2000</common:PostCode>
<common:City>Antwerpen</common:City><common:CountryCode>BE</common:CountryCode>
<common:EmailAddress>a@b.be</common:EmailAddress><common:Phone>032000000</common:Phone></Declarant>
<Period><Year>2027</Year></Period>
<IntraClient SequenceNumber="1"><CompanyVATNumber issuedBy="FR">23334175221</CompanyVATNumber>
<Amount>450.00</Amount></IntraClient>
</IntraListing></IntraConsignment>"""
        with self.assertRaises(UserError) as error:
            check(intra, "l10n_be_vat_reports/schemas/NewICO-in_v0_9.xsd")
        self.assertIn("Intervat schema NewICO-in_v0_9.xsd", str(error.exception))
