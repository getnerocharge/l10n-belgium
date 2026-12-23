# Copyright 2026 Nero Charge BV
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

from lxml import etree

from odoo import api, models
from odoo.exceptions import UserError
from odoo.tools.misc import file_path

# Official Intervat schemas, per XML report of this module (see schemas/ and README).
INTERVAT_XSD = {
    "l10n_be_vat_reports.l10n_be_vat_listing_consignment_xml_template": (
        "l10n_be_vat_reports/schemas/NewLK-in_v0_9.xsd"
    ),
    "l10n_be_vat_reports.l10n_be_vat_intra_consignment_xml_template": (
        "l10n_be_vat_reports/schemas/NewICO-in_v0_9.xsd"
    ),
}


class IrActionsReport(models.Model):
    _inherit = "ir.actions.report"

    @api.model
    def _render_qweb_xml(self, report_ref, res_ids, data=None):
        content, report_format = super()._render_qweb_xml(report_ref, res_ids, data=data)
        xsd = INTERVAT_XSD.get(self._get_report(report_ref).report_name)
        if xsd:
            self._check_intervat_xsd(content, xsd)
        return content, report_format

    @api.model
    def _check_intervat_xsd(self, content, xsd):
        """Refuse an XML file that Intervat would refuse, before it is downloaded.
        xsd is the path of the schema, from the addons root."""
        parser = etree.XMLParser(no_network=True, resolve_entities=False)
        schema = etree.XMLSchema(etree.parse(file_path(xsd), parser))
        if not schema.validate(etree.fromstring(content, parser)):
            raise UserError(
                self.env._(
                    "This file does not match the Intervat schema %(schema)s, so "
                    "Intervat would refuse it. Nothing was exported.\n%(errors)s",
                    schema=xsd.rsplit("/", 1)[-1],
                    errors="\n".join(
                        f"line {error.line}: {error.message}"
                        for error in schema.error_log
                    ),
                )
            )
        return True
