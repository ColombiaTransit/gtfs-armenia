# Armenia: BASA passenger app and GTFS-Realtime research

Research date: 2026-12-27. Scope: BASA, Cooburquin, TUCM (TINTO);
static release version 20261222, valid 2026-12-22 through 2027-03-21.
**Result: a changing passenger-facing JSON GPS source confirmed; no native
GTFS-RT feed or production redistribution agreement confirmed.** This is
research, not a feed or a deployment.

## 1. Application and sources

User-supplied XAPK: Buses Armenia S.A. Maps 2.0.0 (APKPure), Android
package `com.ionicframework.myapp931341`, version code 10111, Ionic/Angular/
Capacitor. SHA-256 of XAPK:
`ccadfd1637cab9e476eeead8136198823d04692b70c369e5ced5dd14ac08c00a`;
inner APK:
`37e223b93bb589ad2c1ae94f245b72fd0507a0bfebcb6f98b32edc775b7f9e5a`.
The analysis refers to this artifact, not necessarily the latest store binary.
The map bundle `assets/public/8492.2a5743c237b6aae4.js` exposes the
following passenger map GET requests without session or authentication headers.
Read-only tests used the same public interface; no login, account functions,
POST requests or tracking of individual vehicles beyond the two aggregate
samples. No application bundles or raw GPS responses are committed.

| Source | Response on 27 Dec | Purpose |
| --- | --- | --- |
| `https://logirastreo.com/moviles_buses_armenia.php?unique=<epoch-ms>` | 200 JSON, 194 records, 61,910 bytes | Fleet positions |
| `https://logirastreo.com/rutas_buses_armenia.php?unique=<epoch-ms>` | 200 JSON, 23,364 records, 3,221,478 bytes | Route points |
| `https://www.busesarmenia.com.co/grivera/get-data.php` | 200 JSON, 21 rows, 3,002 bytes | Route catalog and message flags |

The client's map refresh interval is 30 seconds; that is not proof of GPS
reporting frequency or permission to poll continuously. The timestamp query
parameter appears to be cache-busting. A separate account bundle includes
login and passenger-data submission; those are explicitly out of scope.

Store and operator sources:
[Google Play](https://play.google.com/store/apps/details?id=com.ionicframework.myapp931341),
[BASA](https://www.busesarmenia.com.co/),
[Cooburquin](https://www.cooburquin.com/tabla.html),
[TUCM route information](https://tucm.com.co/rutas/).
Existing [Cooburquin/TUCM research](cooburquin-and-tucm.md) describes the
two other operators; none of their GPS endpoints were independently verified.
The [municipal SETP technology update](https://armenia.gov.co/fondo-tarifario-e-instalacion-de-tecnologia-avances-del-setp)
describes the technology and control-center rollout. It is not proof of a
public citywide GTFS-RT service. Ask AMABLE/SETTA and the three operators
whether they have a common fleet interface, stable vehicle/trip identifiers,
service information and terms for redistribution.

## 2. VehiclePositions

Two successful reads completed at 08:19:59 and 08:20:44 UTC (03:19:59 and
03:20:44 COT, Sunday). GPS timestamps lack an explicit timezone; interpreting
them as America/Bogota is consistent with both samples but needs confirmation.
Thresholds are evaluated against each response completion time.

| Metric | First sample | Repeat |
| --- | ---: | ---: |
| Rows | 194 | 194 |
| GPS age 0–90 seconds | 15 | 20 |
| GPS age 0–300 seconds | 31 | 37 |
| GPS age 0–900 seconds | 101 | 106 |
| GPS age 0–3600 seconds | 144 | 144 |
| GPS age 0–86400 seconds | 149 | 149 |
| Unassigned (SIN RUTA) | 188 | 188 |
| Assigned | 6 | 6 |
| Assigned and GPS age <=90 seconds | 0 | 0 |
| Assigned and ignition on | 0 | 0 |
| Ignition on (all records) | 7 | 7 |

20 timestamps advanced; 6 coordinate pairs changed among 194 matched unique
source keys. This verifies updating telemetry, not buses operating a scheduled
passenger trip. Nighttime results must not be extrapolated to service hours.
All records had estadoMovil=1, including unassigned and stale vehicles;
this flag cannot on its own establish operational service. There were 189
distinct movil values for 194 rows. Obtain a stable, authorized public vehicle
ID before publishing; do not expose plates, descriptive addresses or odometers.
The transient key used for comparison is not in the output.

Field mapping candidates: latitud/longitud to position, velocidad (client
displays km/h) to m/s, direccion (compass code) to bearing only with verified
mapping, fecha_gps to measurement timestamp once timezone is confirmed, ruta
to route_id where unambiguous. Other source fields include movil, placa,
posicion, kilometros, ignicion, odometro, evento and estadoMovil. The app
filters by the selected rutaPasa and estadoMovil=1. A production adapter must
independently reject invalid coordinates, future/stale fixes, unassigned
vehicles, unknown routes and ambiguous associations. A 90-second age gate
is a proposed operational threshold, not a measured SLA.

## 3. Static GTFS association and TripUpdates

43 current static routes: BASA 20, Cooburquin 17, TUCM 6; 195 trips and
195 frequency rows, all exact_times=0. The catalog has 21 active labels,
20 of which map by label/geometry group to all 20 BASA static routes
(46.5% of the citywide static route inventory). This is a label crosswalk,
not validation of route geometry or active service.

- 18 numbered labels R1, R2, R3, R4, R5, R6, R7, R9, R18, R24, R25,
  R28, R31, R32, R33, R35, R36, R37 map to basa-number.
- R-EXPRESA / Expresa maps to basa-expresa-simon-bolivar;
  R-EXP-GIB / Expresa Gib maps to basa-expresa-gibraltar.
  Both share RUTA_EXPRESA in telemetry: route selection alone cannot determine
  which branch a vehicle serves. Do not assign a variant until independently
  resolved, e.g. reliable geometry and direction or operator assignment.
  See [existing variant research](expresa-variants.md).
- R-PORTUGALITO is in the app but not the published static feed
  (see [Portugalito research](portugalito.md)); corresponding geometry not found.
- 38 geometry groups contain all 20 mapped legacy groups, 17 SETP-labelled
  groups and one group 88 with a single point. Do not treat prospective SETP
  or group 88 as operating routes. Route coordinates are cx/cy; google is
  serialized map-constructor text, never execute it. No geometry equivalence
  test or shape replacement was performed. The official static detours
  must be respected in any later shape matching; see section 4.

No trip_id, trip start time, stop_id, stop sequence or predicted stop arrival
was present in the observed telemetry/catalog. The app estimates time using
straight-line passenger-to-bus distance divided by current speed, not network
travel time or stop arrival prediction. No native TripUpdates endpoint found.
Static frequency templates with exact_times=0 cannot simply be treated as
individual scheduled departures. A valid frequency-based trip instance needs
verified identity and start_date/start_time, and stop updates need direction,
progress along the correct shape, a defensible stop association and ETA
validation. Until then do not publish fabricated trips, ETAs or delays.
Cooburquin and TUCM (23 static routes) remain unverified.

## 4. Alerts

The route catalog contains mensaje and mensaje_txt. The app displays text
only when mensaje == "Si" on the selected route. All 21 flags were "No";
two rows contained disabled text. Neither timestamps nor an explicit
validity interval was observed. Do not convert disabled messages into Alerts,
invent their dates, or expose stale text. A confirmed active message could
be mapped to its route with text after a rights/validity check.

Separate official [Coliseo del Café detour notice](https://www.armenia.gov.co/conozca-los-cambios-en-las-rutas-de-bus-por-cierre-total-en-sector-del-coliseo)
lists affected routes 2, 4, 5, 6, 7, 9, 10, 14, 16, 20, 23, 31, 32, 35, 36, 38.
See [detour research](detours-2026.md) for effective dates, current static
geometry changes and expected reopening. These detours are already reflected
in the static release; not evidence of a current app alert. Confirm ongoing
conditions before publishing an official-source alert.

## 5. Reproducibility and next steps

The [aggregate audit](basa-realtime-audit-2026-12-27.json) is generated offline,
with no plates, raw coordinates, message text or passenger data. The
[Python audit](tools/audit_basa_realtime.py) uses only the standard library.
With separately authorized local captures named vehicles.json,
vehicles-repeat.json, routes.json, catalog.json and release.zip:

```sh
python research/tools/audit_basa_realtime.py /path/to/private/captures \
  --first-at 2026-12-27T08:19:59.257932Z \
  --repeat-at 2026-12-27T08:20:44.166432Z
python -m unittest discover -s research/tools -p test_basa_realtime.py -v
```

The example times are for this specific sample; use actual capture times
for any later audit. Raw snapshots are not included. Do not infer a production
refresh interval from two observations.

1. Verify route assignment, freshness and direction during operating hours
   with a bounded authorized sample. Compare route geometry against static
   shapes including detours; quantify route coverage.
2. Ask BASA/Logirastreo and AMABLE for access terms, permitted reuse/polling,
   a stable public vehicle ID, explicit timezone and operational status.
3. Build a private VehiclePositions prototype only after these checks; use
   [GTFS-RT best practices](https://gtfs.org/documentation/realtime/realtime-best-practices/)
   and validate against the exact published feed. No deployment or scheduler
   is enabled by this PR.
4. Work on TripUpdates only with validated trip instances and stop predictions.
   Alerts: test an enabled message or obtain an authoritative event feed.
5. Seek fleet data for Cooburquin and TUCM before claiming citywide coverage.

No static GTFS tables, release generation or production feed changed.
