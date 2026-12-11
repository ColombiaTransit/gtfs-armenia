# Intermunicipal service research

Provisional decisions from research discussion; original documents still need archival verification.

| Route | Headway | Departure window | Evidence and uncertainty |
|---|---|---|---|
| R9 | 12 min | 06:00–19:00 | 2023 fleet/cycle estimate (8 vehicles, 96 min); window from historical 2012/2018 registers. Current 2026 detour and 44.76 km geometry require operational verification. |
| R33 | 23 min | 05:00–22:00 | Historical 45 departures per day in 2021/2022, ordinary and holiday; assumed window, direction/dispatch definition unverified. Geometry reaches La Tebaida. |
| R24/R25 | Unknown | Unknown | Armenia–Calarca corridor historical 6 min, 05:00–21:00 (2016), multiple operators; do not assign corridor frequency to individual variants. |

Historical BASA intermunicipal authorizations to locate: 01031 (1992), 03338 (1993), 004 (2011). Historical departure points: Calle 35 Carrera 23–24, Calarca (R24/R25); Calle 26, La Tebaida (R33). No verified current operator timetable yet. Keep these estimates separate from confirmed schedules. Generator unchanged pending explicit implementation and geometry/stop review.

## Further research

Ficha Basica Municipal 2022, pp. 125–128, source Terminal de Transportes de Armenia (2021), lists Armenia–Calarca dispatches ordinary/holiday: CMCC 46/46, COOBURQUIN 71/71, COOMOCAL 164/164, COOTRAFUN 54/54. BASA Calarca routes are not listed; BASA La Tebaida is 45/45. These are terminal statistics and cannot establish BASA R24/R25 frequencies. The 2021 and 2022 figures may refer to the same underlying reporting year, not independent observations. Source: https://www.scribd.com/document/995954943/Ficha-Basica-Municipal-2022

Municipal mobility plan identifies R24 and R25 as separate interurban routes: https://www.armenia.gov.co/wp-content/uploads/2024/02/1Plan_de_Movilidad_Sostenible_y_Segura.pdf . Archived BASA geometry shows R24 via Avenida Bolivar and R25 via Avenida Centenario. Keep both distinct. Calarca historical planning regulation article 109 describes permitted streets but not frequencies: https://tramites1.suit.gov.co/registro-web/suit_descargar_archivo?A=125041 . No confirmed BASA-specific frequency found. Do not extrapolate other operators' dispatch counts.

## Targeted operator and local research (2026-11-26)

User confirmed BASA website API supplies route descriptions only, no additional timetable data. Ministerial resolution search and realtime measurement are parked. No verified R24/R25 headways or departure windows found in indexed operator communications or local news.

- Universidad La Gran Colombia transport study, table 35: indexed R24 frequency cells blank; full PDF fetch timed out: https://www.ulagrancolombia.edu.co/sede/armenia/files/editorial/Transporte_publico.pdf
- Calarca road works report (2025-10-03), BASA detours from Carrera 25 to Carrera 27: https://quindionoticias.com/comenzo-la-rehabilitacion-de-la-carrera-25-cierres-viales-y-desvios-durante-los-proximos-seis-meses-en-calarca/ . Current detour status unverified.
- Local reporting (2026-01-21), irregular corridor frequencies, no route-specific values: https://cronicadelquindio.com/quindio/usuarios-cuestionan-alza-del-transporte-intermunicipal-en-el-quindio/
- Official Coopcacique schedules: https://www.coopcacique.com/ — Avenida Colon–Gran Colombia 05:00–21:12 / 3 min; Ruta Terminal 05:10–19:42 / 12 min; Calarca–Aborigenes Armenia 05:40–21:00 / 12 min. Day types and direction not specified. Separate operator; do not use these for BASA. Future expansion candidate.
- BASA contact form https://www.busesarmenia.com.co/contactenos and published contact basa@busesarmenia.com.co; direct timetable inquiry remains an option, not sent.

## Future GTFS-Realtime (parked)

BasaMaps vehicle endpoint https://logirastreo.com/moviles_buses_armenia.php is a candidate for GTFS-RT VehiclePositions. Before implementation verify usage/redistribution permission, timestamps/freshness, stable non-sensitive vehicle identifiers, route mapping (especially shared Expresa identifier), direction and shape matching. TripUpdates require reliable trip assignment and predictions; not established. No polling workflow or realtime implementation now.

## Additional targeted review 2026-12-11

2011 Ficha Básica Municipal, printed p.96, indexed table: the 80 ordinary / 55 holiday Calarcá dispatches follow COOBURQUIN's Circasia row, not BUSES ARMENIA's La Tebaida row. Do not assign those counts to BASA. Direct PDF page image was unavailable for verification; retain this as a text-extract reading, not definitive row-span validation. Source: https://observatorio.quindio.gov.co/images/fichas_basicas_municipales/Armenia_FBM_2011.pdf#page=96 . COOMOCAL's own current website identifies a separate 19-seat microbus service on Calarcá–Armenia terminal (https://coomocalcalarca.com/vehiculos/); not BASA. Rome2Rio's line 50 timetable cannot be identified as R24 or R25. No new verified BASA headway or dispatch window found. Independently audit both operator circuits, preserving their distinct shapes and reporting accepted routing coverage and candidate stop passages. Keep frequency and service-day fields unknown.

## Frequency follow-up — 2026-12-11

No BASA-specific R24 or R25 headway or dispatch window established. Do not copy other operators' schedules. The 2016 Calarcá territorial sheet (https://quindio.gov.co/home/docs/items/item_189/2017/Diagn%C3%B3stico_cultural_Municipios_2016/Ficha_Quindio_Calarca_2016_63130.pdf#page=4) explicitly attributes the 6-minute, 05:00–21:00 corridor service to Tax Páramo, not BASA. Ficha Básica Municipal 2014 p.92 (https://observatorio.quindio.gov.co/images/fichas_basicas_municipales/Armenia/Fichas/Armenia_FBM_2014_.pdf#page=92; page image checked) names Cootrafun's 3-minute 05:30–21:32 service and Tax Páramo's separate services. Coopcacique's official website lists its own Terminal and Aborígenes routes, 12-minute intervals. SETP's official transition network identifies route 50 as La Patria–SENA Agropecuario–La Patria (https://www.armeniaamable.gov.co/index.php/setp); Rome2Rio's line 50 schedule is not evidence for R24/R25.

The 2024 mobility plan (https://www.armenia.gov.co/wp-content/uploads/2024/02/1Plan_de_Movilidad_Sostenible_y_Segura.pdf) model report printed pp.30–32 describes 24 FOV count locations, nine monitored 06:00–21:00 and fifteen 16:00–20:00; recorded time, route, direction and occupancy. Afternoon network peak 17:15–18:15. These are survey hours, not operating windows. Table 18 (printed p.54) specifies route-dependent intervals, not numeric values. Table 38 (printed p.103) identifies exact model input files RutasArmenia.rts and RutasArmeniaS.dbd, inside MT4p_Armenia.zip (manual printed pp.99–101). Public download not found. PDF text index accessible; direct screenshot request failed. Request route table with interval in minutes, direction and scenario, and raw FOV observations for both route IDs from SETTA / Centro de Extensión Facultad de Ingeniería, Universidad del Quindío. The university confirms the field frequency measurements and delivery in December 2024 (https://www.uniquindio.edu.co/noticias/publicaciones/4671/la-universidad-del-quindio-le-apuesta-a-un-plan-maestro-de-movilidad-sostenible-en-armenia/).

R24 geometry accepted, 19.739 km / 26.84 min raw GraphHopper; commercial 20 km/h scenario 60 min. R25 99.34% reference coverage, 27.458 km original length, approximately 83 min at 20 km/h, terminal approach not accepted. The 600/240 calibration demand ratio is not a departure ratio unless load and measurement assumptions are independently established. No fleet count or weekday/weekend service data for these routes. Keep generator hold; no realtime polling or contact sent.

## Alternative evidence, without the unavailable model files

- Historical transport study, table 16.1.2 (https://es.scribd.com/document/1029904734/Resumen-Armenia, citing the 2005 Plan Vial): BASA routes 24 and 25 both dispatch from Calle 35 between Carreras 23 and 24, Calarcá. Table 16.1.3 explicitly states that its 5/10/15-minute values were assumed by road category due to missing observations; they are NOT route-specific headways. This corroborates the historical dispatch location, not the current terminal maneuver.
- Undated passenger review mirrored at https://cl.theinformationspot.com/c/armenia/servicio-de-transporte/buses-armenia-sa explicitly names both 24 and 25, reports operation around 07:00, roughly 15-passenger vehicles and irregular bunching of same-route departures in Calarcá. Anecdotal only; no verified headway, capacity or schedule. Do not copy reviewer identity or treat the complaint as a measured interval.
- 2019 Procuraduría opinion, case 63002333000201600296-02 (63226), https://www.arielapp.co/es/biblioteca/documento/pgn-accion-de-reparacion-directa-no-se-acredito-existencia-de-falla-en-la-vigila-1eed3bb6: names historical permits for other operators (Res. 301/302 of 13 April 2005, Coopcacique/Coomocal), but supplies no BASA R24/R25 headway. National terminal-dispatch dataset https://www.datos.gov.co/Transporte/Operaci-n-de-pasajeros-y-despacho-de-veh-culos-en-/eh75-8ah6 describes terminal movements; not a substitute for the two urban-style circuits starting outside the terminal.

No new exact frequencies or full work windows established. For a future explicitly approved editor-only scenario, compare R24 12 min / 60-min cycle (5 buses) and R25 20 min / 83-min provisional cycle (5 buses, allowing layover), with a provisional 05:30–21:00 dispatch window. These are engineering assumptions, not measured headways, fleet allocations, or an authorization. Other operators' 12-minute services and corridor operating hours are context only. Weekday-only research scope remains; weekends/holidays and peak differences not established. Do not implement or release without explicit approval and resolution of R25 geometry. No realtime collection started.

## Approved editor scenario — 2026-12-11

User approved R24 12-minute headway / 60-minute cycle and R25 20-minute headway / 83-minute cycle; both 05:30–21:00, five vehicles as a planning scenario. Weekday-only draft calendar excluding Colombian holidays remains unchanged; no evidence for weekend/holiday schedules or peak variation. These are assumptions, not authorized or observed services. GTFS frequency bounds are shifted to the first modeled candidate stop. R24 and R25 are separately admitted only after complete geometry and stop QA. R25: the user accepted an approximately 3 m endpoint displacement, not a confirmed detour. The editor-only terminal alternative via Carrera 22/Calle 35 is tested against an explicit local maximum 180 m additional distance, 80 m source deviation, 95% aligned road samples, two agreeing router requests, correct junction order, and no reverse/off-network/conditional conflict; full circuit QA still required. Do not present this as a verified BASA route or release as production data.
