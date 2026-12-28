# Where the data comes from

Made on 22 December 2026 from:

- **BASA:** the route lines on the map of the operator, as corrected in prerelease `v0.1.0-alpha.1`.
- **Cooburquin:** the street list and map of every route on https://www.cooburquin.com/tabla.html, and the street lists of routes 21 and 30 on https://www.cooburquin.com/tabla_rutas_calarca_circasia.html.
- **TUCM:** end points, headways and hours on https://tucm.com.co/rutas/, and the landmarks per route in a TINTO publication of 2012.
- **Plan Maestro de Movilidad Sostenible y Segura (2023):** departures, round trip times and the list of bus stops.
- **Ficha Básica Municipal 2022:** departures from the bus terminal in 2021, for BASA 33 and Cooburquin 21 and 30.
- **Alcaldía de Armenia:** the detours since 10 August 2026.
- **OpenStreetMap:** streets, crossings, landmarks and bus stops.

| File | Contents |
|---|---|
| `routes.csv` | Routes, operator, number and name. BASA routes have the colour of the operator's map |
| `stops.csv` | Stops. `osm-…` is a stop in OpenStreetMap, `i-…` stands at a landmark from the municipal inventory, `e-…` is an estimate |
| `patterns.csv` | Stop order per pattern, with the distance along the line in metres, the run time in seconds and the headsign from that stop |
| `shapes.csv` | Route lines |
| `service.csv` | Service hours and headway per pattern and day type |
| `fares.csv` | Fare per boarding inside the municipality, from the date of each decree, with the source. Add a row for a new decree |

## How it was made

- **BASA lines:** every route is one loop from its first stop. The headsign changes at the far end.
- **BASA directions:** the operator's map draws 1, 2, 4, 5, 6, 7, 18, 31, 32, 35, 36, 37 and both Expresa routes against almost every one-way street. These were turned round. The order of streets then agrees with the itineraries that the city published in August 2026. All BASA lines except 9, 24 and 25 were then matched to the streets again.
- **BASA 33 and 35:** 33 uses the line of route 9 on Avenida El Edén. On 35, the way back through the centre was moved from Carrera 18 to Carrera 19, as in the itinerary of the city.
- **Cooburquin lines:** the maps were placed on OpenStreetMap by matching their streets, with a mean error of 7 to 13 metres. Each direction was then traced along its own colour, with respect for one-way streets, and compared with the street list. Both variants of route 16 use the map of route 10 in the north, where their own maps stop. The Expresa uses the line of the BASA Expresa Simón Bolívar.
- **Detours:** no line uses Carrera 19 between Calle 2 and Calle 5 Norte. The itineraries of the city were applied to BASA 36, Cooburquin 10, 14, 16, 23 and 38 and TUCM 20. The other routes in the announcement already ran along the streets it lists. Cooburquin 10 and 16 now turn round at the hospital instead of the university, which they still pass.
- **TUCM lines:** the shortest path along the landmarks, with a preference for streets where BASA or Cooburquin also runs.
- **Check of the lengths:** the plan gives kilometres and departures per day, so the length of a round trip. The traced lines are close to it for most routes, for example 15.9 against 16.1 km for 16 Villa Liliana and 23.2 against 23.9 km for TUCM 22E. Cooburquin 11, 12, 15 and 17 are clearly shorter than in the plan, and TUCM 34 is longer because of its new end point.
- **Stops:** existing stops within 18 metres on the right-hand side of the road come first, then landmarks from the inventory. Gaps were filled just before a crossing: 210 to 470 metres apart in town and 500 to 1500 metres on main roads. Routes on the same street share their stops.
- **Names:** the crossing, or the street with the nearest neighbourhood. A landmark is in brackets when it is within 85 metres.
- **Run times:** the round trip time in the plan, split by length. Main roads count as 1.7 times faster than city streets. Speeds are kept above 12 km/h, which changes Cooburquin 11, 15 and 17. BASA 9, 24, 25 and 33 use 22, 16, 17 and 21 km/h. Cooburquin 21 and 30 use 17 and 20 km/h.
- **Headways:** see the [release notes](https://github.com/ColombiaTransit/gtfs-armenia/releases/latest).

Older scripts and data are in the repository history up to commit `947449e`.
