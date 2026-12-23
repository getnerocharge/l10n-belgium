This module allows to export Belgian VAT declaration as an XML file that
follows the official definition and can be submitted to the
administration's online services.

The XML domain definitions (XSD files) can be found on [the
administration
website](https://finances.belgium.be/fr/E-services/Intervat/documentation-technique).

The official XSD files are shipped in `schemas/`, and every XML export is
checked against them before it is downloaded. A file that Intervat would refuse
is not exported: the error names the schema, the line and the reason.

Source: the technical documentation page of Intervat (FPS Finance),
<https://financien.belgium.be/nl/E-services/Intervat/technische-documentatie>,
downloaded on 23/12/2026 (Intervat version 14.x, schemas valid from 01/07/2021):

- `NewTVA-in_v0_9.xsd` (periodic VAT return, file of 23/11/2023, download
  `NewTVA-in_v0_9-20231231.zip`)
- `IntervatInputCommon_v0_9.xsd` (03/07/2024), `IntervatIsoTypes_v0_9.xsd`
  (06/08/2024), `commontypes_v1.xsd` and `isotypes_v1.xsd` (imported by the
  others)

Grid 71 or 72 is in every return: when both are zero, grid 71 is exported at
0.00, as Intervat needs one of them.
