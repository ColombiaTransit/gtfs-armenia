# R-PORTUGALITO research

## Confirmed evidence

- BASA catalogue snapshot supplied by user: route ID R-PORTUGALITO, status Activo, vehicle route key PORTUGALITO, shape key PORTUGALITO, colour #40E0D0. The archived 23,364-point shapes.json contains zero records with Portugalito in either route key or description (case-insensitive).
- Municipal mobility plan, Table 13, source BASA/TINTO 2023: one vehicle, cycle 120 min, four programmed runs, 43 km per cycle, 21.5 km/h, 172 km/day. Four cycles are consistent with the distance and eight hours of driving, but departure times, day types and layovers are unknown. See research/basa-operating-parameters-2023.csv.
- El Caimo communal development plan 2020–2023, printed p.43: requested extension of the existing Caimo–Portugalito service's route and operating hours. The document separately requests service for Golconda, Marmato and San Pedro; these should not be presumed to be served by Portugalito. Source: https://www.armenia.gov.co/wp-content/uploads/2022/DESARROLLO_SOCIAL_/PLANES_DE_DESARROLLO_COMUNAL_2020_2023/1._PLAN_DE_DESARROLLO_COMUNAL_SECTOR_RURAL_2_compressed.pdf
- El Caimo rural development plan 2024–2027, traffic/transport priorities: residents of Caimo and Cristales request an increased frequency for Portugalito. This is a request, not an approved new timetable. Source: https://armenia.gov.co/wp-content/uploads/2023_-_Unidad_de_Participacin_Ciudadana/PLAN_DE_DESARROLLO_CORREGIMIENTO_EL_CAIMO.pdf
- Municipality reports rehabilitation of one kilometre of rural road between El Caimo and Portugalito: https://armenia.gov.co/rehabilitacion-de-via-el-caimo-portugalito-mejora-la-movilidad-del-sector . This verifies a road corridor, not the whole bus alignment.
- Both communal plan text extracts were accessible via web indexing; direct PDF screenshot retrieval failed with 403/404. No verified current timetable or complete route description found in public search.

## Next steps / hold

Check whether BASA's website route selector (https://www.busesarmenia.com.co/rutas) returns a Portugalito route description. The text-only indexed page exposes no selection responses. If available, use it and OSM road geometry / GraphHopper to reconstruct and review the approximately 43 km loop; do not infer a city-side terminal or exact path from rural names alone. If there are four fixed daily dispatches, use explicit trips once departure times and day types are known; no automatic 120-minute headway. No realtime API polling. Keep route held in generator until sufficient evidence. No changes to generator in this research pass.

## Existing draft status

Actions run 45859718230 succeeded, and generator log confirms both Expresa variants emitted (17 and 26 candidate stops respectively), with Portugalito held. Successful execution does not by itself prove validator has no notices.


## Official BASA website route description (user-supplied)

Fondo_1

# RPortugalito

Calle 25 entre Carrera 17 y Carrera 16 — Carrera 16 — Calle 26 — Ordenador vial La Cejita — Carrera 19 - Glorieta Tres Esquinas — Calle 51 — Cementerio Jardines de Armenia - Puesto de Policía Granada — Corregimiento El Caimo — La Báscula — Portugalito — La Báscula — Corregimiento El Caimo — Puesto de Policia Granada — Cementerio Jardines de Armenia — Carrera 8 — Club de Caza Tiro y Pesca — Calle 50 — Carrera 18 — Calle 26 — Carrera 17 — Calle 25.

Source: BASA route selector response supplied by user; exact request URL and capture date not independently verified. This resolves the previously unknown city-side terminal and ordered itinerary. The rural corridor is shared in both directions; urban legs differ. Geocode and verify each named waypoint, then route with organization's bus GraphHopper profile, preserving direction and rural road access. Compare complete loop to 43 km historical target, not as a hard constraint. No verified GPS coordinates or exact departure times yet. Four programmed runs and 120-minute cycle do not determine dispatch times. Keep generator hold until geometry and schedule evidence are sufficient.

## Reconstruction 2026-12-11

Run 48802080054, artifact 16531545136: private Overpass road and landmark queries succeeded after correcting the multi-ID syntax. GraphHopper bus candidate is 40.749 km (historical 43 km; -5.23%), with 70.4 min raw routing time. All required search anchors resolved to candidate road positions; La Báscula is missing and the turnaround is unverified. Anchor resolution is not confirmation of the operator's exact itinerary. Retain the historical 120-minute cycle as context; no confirmed timetable.

La Báscula evidence: Parques Nacionales Naturales, Reserva La María, describes a truck scale at a road junction after nine paved kilometres from the Panamericana access toward El Caimo: https://old.parquesnacionales.gov.co/portal/wp-content/uploads/2014/08/Rreserva-La-Maria-Quindio.pdf . CRQ Auto DDA-119-2025 (19 May 2025), printed p.5, names La Báscula in the El Caimo/Portugalito sector: https://crq.gov.co/download/305605/?tmstv=1755416814 . The indexed DMS latitude appears malformed/inconsistent with the corridor; page image retrieval failed, so do not adopt the OCR coordinate or invent a corrected value. Other reporting identifies a scale on the El Caimo–Calarcá road, but same-place identity is not proven. The official waypoint remains unresolved. Compare candidate route to the described road junction and obtain an independently locatable anchor before changing the shape.

## Targeted junction review — 2026-12-11

OSM shared node 321509732 at 4.4216785, -75.7610147 joins the El Caimo–El Edén road (way 816871809), Vía a El Caimo (816871808), Vía a El Portugalito (29230366), and Vía a la Granja Avícola La María (1352074762). This is a strong La Báscula *junction* candidate: the archived bus reconstruction passes it both ways, roughly 8.9 km along the route from the mapped El Caimo anchor; the PNN Reserva La María description references a truck scale at a crossroads and an unpaved entrance road. The readable CRQ longitude is close, but the malformed latitude cannot be used. No independent confirmation of the scale itself; no invented boarding point. The 40.749 km route is unchanged. The rural end is a mid-road reversal on way 29230366 near locality node 703492500, not a confirmed turnaround. Audit mapped turning circles, nearby intersections and bus stops with private Overpass and pinned prior road/stop data. Do not equate the locality with a verified terminal. The historical 120-minute cycle and four daily runs do not establish departure times or service days.

## Terminal comparison and research closure — 2026-12-11

Computed against OSM way 29230366, using pinned artifact 16550516585 (terminal-osm.json SHA-256 81f5722f6963333d9842615eb5a0e40dda69d16475bc2467c64ba738dde85bae). Distances are along the road, oriented from La Báscula toward Portugalito. The full-circuit scenarios add twice the extension to the 40.749 km GraphHopper baseline, excluding any turning maneuver. They are not new verified shapes.

| OSM node | Extension one way (m) | Scenario km | Finding |
|---|---:|---:|---|
| 321509674 | 638.7 | 42.026 | Private adjoining way |
| 7629576401 | 875.6 | 42.500 | Private adjoining way |
| 9451818101 | 1345.1 | 43.439 | Private adjoining way; closeness to 43 km is not evidence |
| 11368030675 | -1008.2 | 38.733 | Service-road junction before provisional terminal |
| 321509637 | 2036.3 | 44.822 | Private adjoining way |
| 321509626 | 2143.8 | 45.037 | Mapped road end; no mapped turning feature |
| 9451762887 | 2094.7 | 44.938 | Private adjoining service road |
| 321509732 | -1752.0 | 37.245 | La Báscula candidate, before Portugalito |

Locality node 703492500 was imported from OCHA Colombia 2010 and bears a fixme requesting review. It does not confirm the terminal. The September 24, 2026 municipal road rehabilitation report corroborates the corridor (https://www.armenia.gov.co/?p=14721&start=516), not the turn. No exact public departure timetable surfaced in the targeted search. The 2024–2027 El Caimo development plan requests additional frequency, not an adopted timetable. Keep the four 2023 programmed runs / 120-minute cycle separate from unknown departure times.

**Disposition:** retain the existing 40.749 km research-only candidate. Do not select an unverified private turn or infer departures. Reopen when the operator or municipal authority supplies the terminal location, access permission/turn maneuver, exact dispatches and day types, or independently verifiable evidence. Two unique proximity stop candidates and three ambiguous candidates remain, none operationally verified.

## Search of 22 December 2026

No departure times were found. Checked: the BASA website, the municipal profiles of 2011, 2014, 2018, 2022 and 2024, the mobility plan, the El Caimo plans of 2020-2023 and 2024-2027, and local news. The plan of 2024-2027 asks TINTO for more frequent service to the veredas El Caimo and Cristales, but gives no times. The route stays out of the feed until BASA gives the four departure times and the place where the bus turns round.
