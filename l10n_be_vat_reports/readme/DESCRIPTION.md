This module contains the VAT reports for the Belgian localization.

The client listing and the intra-EU listing are exported as XML for Intervat.
The official XSD files are shipped in `schemas/`, and every XML export is
checked against them before it is downloaded. A file that Intervat would refuse
is not exported: the error names the schema, the line and the reason.

Source: the technical documentation page of Intervat (FPS Finance),
<https://financien.belgium.be/nl/E-services/Intervat/technische-documentatie>,
downloaded on 23/12/2026 (Intervat version 14.x, schemas valid from 01/07/2021):

- `NewLK-in_v0_9.xsd` (client listing, file of 12/01/2021)
- `NewICO-in_v0_9.xsd` (intra-EU listing, file of 11/02/2020)
- `IntervatInputCommon_v0_9.xsd` (03/07/2024), `IntervatIsoTypes_v0_9.xsd`
  (06/08/2024), `commontypes_v1.xsd` and `isotypes_v1.xsd` (imported by the
  others)
