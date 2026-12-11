# R9 residual case register — 2026-12-11

Source: pinned operator shape SHA d2a8bd88e81eadda812f89b242d0737c1d1d8c59affa839031ca02fa7811b56a; Actions 48782309868 / 48788768412 (artifacts 16520667632 / 16523613548). 90% previously aligned; 14 residual groups total 4,466.59 m. The existing 12.57 m seam is at chainage 26,799.5 m.

| Case (first interval index) | Approx. chainage km | Source direction issue | Local review |
|---|---|---|---|
| 2 | 1.861–2.233 | 9 reverse of 18 samples; Carlos Londoño | legal airport approach and ring |
| 8 | 5.583–6.142 | 15 no aligned match, 5 reverse of 27 | El Edén divided road |
| 18 | 11.539–11.911 | 18 reverse of 18 | Montecarlo / Nicolás Macías |
| 23 | 13.214–13.400 | 8 reverse of 9 | Augusto Ramírez Gaviria |
| 27 | 15.819–16.005 | 9 reverse of 9 | Carrera 19A/20A |
| 31 | 19.355–19.541 | 1 reverse, 8 forward | Calle 5 Norte outbound vs published detour |
| 33 | 19.727–20.100 | 17 two-way/unknown, 1 forward | Calle 5 Norte to Carrera 19 |
| 47 | 26.055–26.241 | 9 reverse of 9 | Las Palmas / Pedro Alcántara Herrán |
| 51 | 28.288–28.847 | 27 reverse of 27 | Calle 23 / Carrera 20 / 19A |
| 59 | 31.080–31.266 | 9 reverse of 9 | Calle 30 / Carrera 31 |
| 61 | 32.755–33.127 | 17 reverse, 1 ambiguous | Montecarlo return |
| 70 | 38.524–39.083 | 23 reverse, 4 ambiguous | El Edén return |
| 77 | 42.433–42.619 | 8 reverse, 1 forward | Carlos Londoño return |
| 83 | 44.480–44.666 | terminal endpoint; no following neighbor | separate arrival endpoint, no artificial closing segment |

## Traffic evidence

August 2026 R9 published temporary itinerary (airport to Mercedes via Carrera 14, Calle 10 Norte, Carrera 19; return via Calle 5 Norte): https://elquindiano.com/noticia/272372/asi-seran-los-cambios-de-rutas-de-bus-en-armenia-por-obras-del-intercambiador-vial/ . Municipal closure announcement: https://armenia.gov.co/desde-el-lunes-10-de-agosto-cierre-total-del-sector-del-coliseo-por-obras-de-intercambiador-vial . The archived outbound path instead travels west along Calle 5 Norte in cases 31 and 33. Decree 330 of 27 October 2026, Gaceta 3277, pp. 13–14 (article 1 changes article 6 of decree 202 of 5 August): temporary left turn at Carrera 14/Calle 10 Norte toward Carrera 19 and bidirectional circulation on Calle 5 Norte. https://www.armenia.gov.co/images/2026/Gacetas/GACETA_MUNICIPAL_3277-OCT_27_DE_2026.pdf . The recital mentions Carreras 16–19; operative wording says 19–14. This is a general traffic act, not a confirmed updated R9 itinerary. Keep August detour geometry separate as a candidate, no route-wide override.

## Acceptance

Case-specific context windows and deviation bounds (50–85 m) are research hypotheses, not a global tolerance change. Require route length ratio 85–115% over extended span, both seams <=5 m, no reverse/conditional/off-network samples, >=80% aligned direction samples, no substantial backward projection. For deviation >50 m require >=90% aligned samples and two agreeing GraphHopper variants within 10 m; these are not independent real-world observations. Overlapping context windows and inherited seams still need final integration and validation. No R9 addition to GTFS in this PR.
