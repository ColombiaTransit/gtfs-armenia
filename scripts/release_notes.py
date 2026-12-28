"""Check the built feed and print the release notes in Markdown."""
import csv
import io
import json
import sys
import zipfile
from collections import defaultdict
from pathlib import Path


def main(directory):
    notices = json.loads((directory / "validation/report.json").read_text())["notices"]
    count = lambda level: sum(n.get("totalNotices", 0) for n in notices if n.get("severity") == level)
    if count("ERROR"):
        raise SystemExit("Validator errors; refusing release")
    with zipfile.ZipFile(directory / "gtfs-armenia.zip") as z:
        rows = lambda name: list(csv.DictReader(io.StringIO(z.read(name + ".txt").decode())))
        routes, stops, info, trips, bands = rows("routes"), rows("stops"), rows("feed_info")[0], rows("trips"), rows("frequencies")
        agency = {a["agency_id"]: a["agency_name"] for a in rows("agency")}
    day = lambda d: f"{d[:4]}-{d[4:6]}-{d[6:]}"
    trip = {t["trip_id"]: t for t in trips}
    minutes = defaultdict(set)
    for f in bands:
        t = trip[f["trip_id"]]
        minutes[t["route_id"], t["service_id"]].add(int(f["headway_secs"]) // 60)
    cell = lambda v: "/".join(map(str, sorted(v))) + " min" if v else "no service"
    print("""GTFS feed for the urban buses of Armenia, Quindío: the routes of BASA, Cooburquin and TUCM, which run together as TINTO. It includes their routes to Calarcá, Circasia, La Tebaida and El Caimo. Unofficial: made by ColombiaTransit, not by the city or the operators.

**Most stops and all passing times are estimates.** Armenia publishes no stop locations or timetable. The headways of BASA and Cooburquin are averages from a municipal study of 2023.

**Download:** https://github.com/ColombiaTransit/gtfs-armenia/releases/latest/download/gtfs-armenia.zip

| Operator | Route | Weekdays | Saturday | Sunday and public holidays |
|---|---|---|---|---|""")
    for r in routes:
        cells = " | ".join(cell(minutes[r["route_id"], s]) for s in ("weekday", "saturday", "sunday"))
        print(f"| {agency[r['agency_id']]} | {(r['route_short_name'] + ' ' + r['route_long_name']).strip()} | {cells} |")
    print(f"""
Valid from {day(info['feed_start_date'])} to {day(info['feed_end_date'])}. {len(stops)} stops. MobilityData validator: errors 0, warnings {count('WARNING')}.

## From published sources

- **BASA routes:** the lines from the route map of the operator. Fourteen lines were drawn backwards there and have been turned round, so that buses follow the one-way streets.
- **Cooburquin routes:** the street lists and maps on the website of the operator ([city](https://www.cooburquin.com/tabla.html), [Calarcá and Circasia](https://www.cooburquin.com/tabla_rutas_calarca_circasia.html)), traced over OpenStreetMap streets.
- **TUCM headways and hours on weekdays:** the [route page of the operator](https://tucm.com.co/rutas/), read in December 2026.
- **Detours near Coliseo del Café:** Carrera 19 is closed to buses for the construction of an underpass, planned until August 2027. The feed follows the [detours of the city](https://www.armenia.gov.co/conozca-los-cambios-en-las-rutas-de-bus-por-cierre-total-en-sector-del-coliseo) of 10 August 2026.

- **Fares inside the municipality:** COP 3,500, and COP 3,600 on Sundays and public holidays, from 2 January 2027 ([Decreto 380 de 2026](https://www.alerta.com.co/bolsillo/armenia-aumento-tarifas-taxi-bus-enero-2027-257253), read in the press). Until then COP 3,200 and 3,300.

## Assumptions

- **Fares:** every boarding pays again, because no transfer discount was found. El Caimo (BASA 2) is taken to have the municipal fare.
- **Headways of Cooburquin and most BASA routes:** the departures per day in the mobility plan of 2023, spread evenly between 05:30 and 21:30. In reality buses run more often in the rush hour and less often in the evening. The plan gives Cooburquin separate numbers for Saturdays and holidays. For BASA it gives one number, so Saturday is the same as a weekday and Sunday has half the service.
- **BASA 33, Cooburquin 21 and Cooburquin 30:** 45, 71 and 14 departures per day according to the bus terminal in 2021, on all days, spread evenly from 05:30 to 21:30. A bus to Circasia that leaves only every 69 minutes can be far from the time in a journey planner.
- **BASA 24 and 25:** no source gives a headway. The values of 12 and 20 minutes are estimates.
- **Expresa routes of BASA:** the 23 departures in the plan are split equally between Simón Bolívar and Gibraltar, from 05:15 to 17:45.
- **Expresa of Cooburquin:** it uses the line of the BASA Expresa Simón Bolívar, because the operator describes nearly the same streets.
- **TUCM lines:** traced along the landmarks in a route description of 2012, with the end points of today. The streets in between may differ. Route 34 was extended to Entre Verdes.
- **TUCM on Saturdays and Sundays:** the weekday headway, adjusted with the number of departures in the plan of 2023. The hours are those of a weekday.
- **Bus stops:** the feed uses the stops in OpenStreetMap where they exist. Some others stand next to a landmark that the municipal stop inventory mentions. The rest were placed near street crossings, about every 310 metres in town and 900 metres on main roads.
- **Travel times:** the round trip times in the plan of 2023, or an average of 16 to 22 km/h where it has none.

**Not included:**
- **BASA Portugalito.** It has only four departures a day and the departure times are not known. A guess could leave passengers waiting for hours.
- **Extra trips to SENA Agropecuario, Pantanillo and San Juan**, because their times and streets are not known, and other companies between Armenia and nearby towns.
- **Fares of the routes to other municipalities:** BASA 24, 25 and 33 and Cooburquin 21 and 30.

Corrections are welcome as an [issue](https://github.com/ColombiaTransit/gtfs-armenia/issues), in Spanish or English. [PROVENANCE.md](https://github.com/ColombiaTransit/gtfs-armenia/blob/main/data/PROVENANCE.md) describes how the data was made.

Lines, stops and stop names contain data © OpenStreetMap contributors, available under the [ODbL](https://www.openstreetmap.org/copyright).

> **En español:** feed no oficial de las rutas de BASA, Cooburquin y TUCM (TINTO). Armenia no publica la ubicación de los paraderos ni los horarios. La mayoría de los paraderos y todas las horas de paso son aproximados. Las frecuencias de BASA y Cooburquin son promedios de un estudio municipal de 2023.""")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
