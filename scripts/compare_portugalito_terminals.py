"""Reproduce the Portugalito terminal distance scenarios; no implied turn permission."""
import argparse,hashlib,json
from pathlib import Path
from shapely.geometry import LineString,Point
from review_r9 import xy

def compare_terminals(report,raw):
    if hashlib.sha256(raw).hexdigest()!="81f5722f6963333d9842615eb5a0e40dda69d16475bc2467c64ba738dde85bae":
        raise ValueError("Unexpected terminal OSM snapshot")
    data=json.loads(raw)
    w=next(w for w in data["elements"] if w["type"]=="way" and w["id"]==29230366)
    line=LineString([xy((p["lon"],p["lat"])) for p in w["geometry"]])
    s=line.project(Point(xy(report["terminal"]["point"])))
    b=line.project(Point(xy(report["bascula"]["point"])))
    sign=1 if s>b else -1
    rows=[]
    for c in report["terminal"]["candidates"]:
        q=Point(xy(c["point"]))
        if line.distance(q)>.1:raise ValueError("Candidate not on mapped road")
        d=sign*(line.project(q)-s)
        tags=[x["tags"] for x in c.get("adjoining_ways",[])]
        if d<0:reason="before_provisional_endpoint"
        elif any(t.get("access") in ("private","no") for t in tags):reason="private_or_restricted_access_not_verified"
        elif c["kind"]=="mapped_road_end":reason="no_mapped_turning_facility"
        else:reason="turn_permission_and_geometry_not_verified"
        rows.append({"osm_node":c["osm_node"],"kind":c["kind"],"point":c["point"],"extension_one_way_m":round(d,1),"distance_scenario_km":round(report["distance_km"]+2*d/1000,3),"status":reason,"eligible":False})
    return {"source_artifact":16550516585,"source_run":48834360288,"source_sha256":hashlib.sha256(raw).hexdigest(),"baseline_km":report["distance_km"],"historical_km":43,"note":"Distance scenarios only; no maneuver geometry, access permission or actual terminus established. No change to route or timetable.","cases":rows}
def main():
    p=argparse.ArgumentParser();p.add_argument("--prior",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    result=compare_terminals(json.loads((a.prior/"report.json").read_text()),(a.prior/"terminal-osm.json").read_bytes())
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2))
    print("PORTUGALITO_SCENARIOS",json.dumps(result))
if __name__=="__main__":main()
