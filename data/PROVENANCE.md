# Where the data comes from

Made on 22 December 2026 from:

- **BASA:** the route lines on the map of the operator, as corrected in prerelease `v0.1.0-alpha.1`.
- **Cooburquin:** the street list and map of every route on https://www.cooburquin.com/tabla.html.
- **TUCM:** end points, headways and hours on https://tucm.com.co/rutas/, and the landmarks per route in a TINTO publication of 2012.
- **Plan Maestro de Movilidad Sostenible y Segura (2023):** departures, round trip times and the list of bus stops.
- **OpenStreetMap:** streets, crossings, landmarks and bus stops.

| File | Contents |
|---|---|
| `routes.csv` | Routes, operator, number and name. BASA routes have the colour of the operator's map |
| `stops.csv` | Stops. `osm-…` is a stop in OpenStreetMap, `i-…` stands at a landmark from the municipal inventory, `e-…` is an estimate |
| `patterns.csv` | Stop order per pattern, with the distance along the line in metres, the run time in seconds and the headsign from that stop |
| `shapes.csv` | Route lines |
| `service.csv` | Service hours and headway per pattern and day type |

## How it was made

- **BASA lines:** every route is one loop from its first stop. The headsign changes at the far end.
- **Cooburquin lines:** the maps were placed on OpenStreetMap by matching their streets, with a mean error of 7 to 13 metres. Each direction was then traced along its own colour, with respect for one-way streets, and compared with the street list. Both variants of route 16 use the map of route 10 in the north, where their own maps stop. The Expresa uses the line of the BASA Expresa Simón Bolívar.
- **Carrera 19 between Calle 2 and Calle 2 Norte:** this section is missing in OpenStreetMap. Its line comes from the municipal route data in the earlier version of this repository.
- **TUCM lines:** the shortest path along the landmarks, with a preference for streets where BASA or Cooburquin also runs.
- **Check of the lengths:** the plan gives kilometres and departures per day, so the length of a round trip. The traced lines are close to it for most routes, for example 16.2 against 16.1 km for 16 Villa Liliana and 23.2 against 23.9 km for TUCM 22E. Cooburquin 11, 12, 15 and 17 are clearly shorter than in the plan, and TUCM 34 is longer because of its new end point.
- **Stops:** existing stops within 18 metres on the right-hand side of the road come first, then landmarks from the inventory. Gaps were filled just before a crossing: 210 to 470 metres apart in town and 500 to 1500 metres on main roads. Routes on the same street share their stops.
- **Names:** the crossing, or the street with the nearest neighbourhood. A landmark is in brackets when it is within 85 metres.
- **Run times:** the round trip time in the plan, split by length. Main roads count as 1.7 times faster than city streets. Speeds are kept above 12 km/h, which changes Cooburquin 11, 15 and 17. BASA 9, 24, 25 and 33 use 22, 16, 17 and 21 km/h.
- **Headways:** see the [release notes](https://github.com/ColombiaTransit/gtfs-armenia/releases/latest).

Older scripts and data are in the repository history up to commit `947449e`.
