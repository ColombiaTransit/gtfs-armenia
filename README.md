# GTFS Armenia

GTFS feed for the urban buses of Armenia, Quindío, Colombia: 20 routes of BASA, 17 of Cooburquin and 6 of TUCM. Together they run as TINTO.

**Download:** https://github.com/ColombiaTransit/gtfs-armenia/releases/latest/download/gtfs-armenia.zip

This feed is unofficial. Most stops and all passing times are estimates, and most headways are averages from a municipal study of 2023. The [release notes](https://github.com/ColombiaTransit/gtfs-armenia/releases/latest) list all assumptions.

## Building and releasing

```sh
pip install 'holidays>=0.60,<1'
python scripts/build_gtfs.py
```

This writes `build/gtfs-armenia.zip` from the tables in `data/`. The calendar covers three months from the build date; use `--start` for another date. [PROVENANCE.md](data/PROVENANCE.md) describes every table and how it was made.

*Build and validate GTFS* does the same with tests and the MobilityData validator. *Release GTFS* publishes the feed when the data or scripts change on `main`, and every month to extend the calendar. The download address stays the same.

## Research

- [BASA realtime / GTFS-RT investigation (27 December 2026)](research/basa-realtime-2026-12-27.md) and [aggregate audit](research/basa-realtime-audit-2026-12-27.json)

- [Cooburquin and TUCM routes](research/cooburquin-and-tucm.md) and their [departures and run times in 2023](research/cooburquin-tucm-operating-parameters-2023.csv)
- BASA: [departures and run times in 2023](research/basa-operating-parameters-2023.csv), [headways of 2012](research/basa-frequencies-2012.csv), [Calarcá routes on its website](research/basa-website-route-descriptions.md) and [the two Expresa variants](research/expresa-variants.md)
- [Detours near Coliseo del Café](research/detours-2026.md)
- [Service to nearby towns](research/intermunicipal-services.md), [routes 24 and 25 in the mobility plan](research/mobility-plan-r24-r25.md) and [Portugalito](research/portugalito.md)

These notes mention workflows, scripts and data that are no longer in the repository. They are in the history, up to commit `947449e`, together with the PDFs of the mobility plan.

## Next steps

- Ask AMABLE or SETTA for the stop inventory with coordinates. The plan lists 196 stops in words only.
- Ask BASA and Cooburquin for current headways and hours, first for BASA 24 and 25, and for the departure times of Portugalito.
- Check the TUCM lines against a current map.
- Remove the detours near Coliseo del Café when Carrera 19 opens again, planned for August 2027.
- Replace the routes when the new route network of the SETP starts.
