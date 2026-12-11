"""Finalize pinned R25 editor geometry, separating router spurs from source turn.

The source-supported reversal is retained as an explicit unverified turn
hypothesis; it is not evidence that a bus can legally turn at that point.
"""
import argparse,json,math,hashlib,os
from pathlib import Path
from collections import Counter
import requests
from shapely.geometry import LineString,Point
from shapely.ops import substring
from review_network import ROOT,shape_coords,load_stop_inventory,stop_passages,r9_stop_selection
from review_r9 import xy,ll
from repair_long_segments import SOURCE_SHA,route_url,samples
from repair_r9_local import road_index,road_direction
from review_calarca_orientation import ordinary_bus_lanes
from review_r9_cases import compare
from validate_r9_editor import timing

def line(cs):return LineString([xy(c) for c in cs])
def reversals(g):
    result=[]
    for d in range(10,int(g.length)-10,10):
        a,b,c=(g.interpolate(x) for x in (d-10,d,d+10))
        u=(b.x-a.x,b.y-a.y);v=(c.x-b.x,c.y-b.y)
        if math.hypot(*u)>3 and math.hypot(*v)>3 and sum(x*y for x,y in zip(u,v))/(math.hypot(*u)*math.hypot(*v))<-.95:result.append(d)
    return result

def remove_spur(cs,anchor,ref,window):
    # Exact repeated vertex and small out-and-back excursion only; check
    # source coverage locally before changing the geometry.
    hits=[i for i,c in enumerate(cs) if math.dist(xy(c),xy(anchor))<.001]
    if len(hits)!=2:raise ValueError("Unexpected spur anchor multiplicity")
    i,j=hits
    spur=line(cs[i:j+1])
    if not 10<=spur.length<=100:raise ValueError("Unexpected spur length")
    before=line(cs)
    after=cs[:i+1]+cs[j+1:]
    new=line(after);part=substring(ref,*window)
    dev=max(p.distance(new) for p in samples(part,5))
    if dev>50:raise ValueError("Spur deletion loses source coverage")
    return after,{"anchor":anchor,"removed_m":round(before.length-new.length,2),"source_window_m":window,"source_max_deviation_after_m":round(dev,2)}

def classify_source_turn(actual,ref,d,elements,index):
    # Only the single identified source reversal is eligible for this
    # exception; the raw archive itself has a near-180 degree turnaround.
    p=actual.interpolate(d)
    source_turn=ref.interpolate(15665)
    a,c=ref.interpolate(15655),ref.interpolate(15675)
    u=(source_turn.x-a.x,source_turn.y-a.y);v=(c.x-source_turn.x,c.y-source_turn.y)
    dot=sum(x*y for x,y in zip(u,v))/(math.hypot(*u)*math.hypot(*v))
    w=next(w for w in elements if w["type"]=="way" and w["id"]==208057820)
    tags=w.get("tags",{})
    road=line([[q["lon"],q["lat"]] for q in w["geometry"]])
    local=substring(actual,d-35,d+35)
    counts=Counter(x["status"] for x in road_direction(local,index))
    offset=p.distance(source_turn)
    allowed=(abs(d-16040)<=10 and offset<=10 and dot<-.95 and tags.get("oneway")=="no"
             and all(tags.get(k,"yes") not in ("no","private") for k in ("access","vehicle","motor_vehicle","bus","psv"))
             and not any("conditional" in k for k in tags)
             and max(q.distance(road) for q in samples(local,5))<=3
             and not any(counts[k] for k in ("reverse","off_network","conditional")))
    return {"chainage_m":d,"point":ll(p),"source_chainage_m":15665,"source_offset_m":round(offset,2),"source_turn_dot":round(dot,4),"osm_way":w["id"],"road_tags":tags,"source_supported":allowed,"maneuver_verified":False,"note":"Preserved source-matching reversal on mapped two-way road. Exact physical turn and legal permission not independently established; editor only."}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--prior",type=Path,required=True);p.add_argument("--orientation",type=Path,required=True);p.add_argument("--stops",type=Path,required=True);a=p.parse_args()
    prior=json.loads((a.prior/"report.json").read_text())
    src=ROOT/"data/shapes.json"
    assert hashlib.sha256(src.read_bytes()).hexdigest()==prior["source_sha256"]==SOURCE_SHA
    source=json.loads(src.read_text());raw=(a.orientation/"roads.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest()==prior["road_snapshot_sha256"]
    roads,_=ordinary_bus_lanes(json.loads(raw)["elements"]);index=road_index(roads)
    features=json.loads((a.prior/"review.geojson").read_text())["features"]
    old=next(r for r in prior["routes"] if r["route_id"]=="R25")
    assert old["assembled_coverage_pct"]==100 and not old["missing_intervals"] and old["seams_over_1m"]==0
    cs=next(f["geometry"]["coordinates"] for f in features if f["properties"].get("route_id")=="R25" and f["properties"]["layer"]=="full_editor_candidate")
    ref=line(shape_coords([x for x in source if str(x["ruta"])=="25"],"R25")[::-1])
    original=line(cs);assert reversals(original)==[16040,25970,26600]
    repairs=[]
    for anchor,window in (([-75.64966,4.539957],(24900,25500)),([-75.64708,4.535525],(25500,26012))):
        cs,r=remove_spur(cs,anchor,ref,window);repairs.append(r)
    actual=line(cs)
    counts=Counter(x["status"] for x in road_direction(actual,index))
    conflicts=[x for x in road_direction(actual,index) if x["status"] in ("reverse","off_network","conditional")]
    turns=[classify_source_turn(actual,ref,d,roads,index) for d in reversals(actual)]
    unexplained=[t["chainage_m"] for t in turns if not t["source_supported"]]
    endpoint=max(Point(ref.coords[0]).distance(Point(actual.coords[0])),Point(ref.coords[-1]).distance(Point(actual.coords[-1])))
    max_segment=max(math.dist(a,b) for a,b in zip(actual.coords,list(actual.coords)[1:]))
    ok=not conflicts and not unexplained and endpoint<=25 and .85<=actual.length/ref.length<=1.15 and max_segment<=1000
    nodes,provenance=load_stop_inventory(a.stops);stops=[]
    for k,node in nodes.items():
        pt=Point(xy((node["lon"],node["lat"])))
        if actual.distance(pt)>30:continue
        pp=stop_passages(list(actual.coords),pt)
        if not pp:continue
        hit,kind=r9_stop_selection(list(actual.coords),pt,pp)
        stops.append({"osm_id":k,"classification":kind,"selected_chainage_m":round(hit[2],2) if hit else None,"verified":False,"passages":[{"chainage_m":round(s,2),"distance_m":round(d,2)} for _,d,s in pp]})
    session=requests.Session();session.headers.update({"Accept":"application/json","User-Agent":"ColombiaTransit R25 final editor review"})
    cid=os.getenv("CF_ACCESS_CLIENT_ID");secret=os.getenv("CF_ACCESS_CLIENT_SECRET")
    if cid and secret:session.headers.update({"CF-Access-Client-Id":cid,"CF-Access-Client-Secret":secret})
    times=timing(session,route_url(os.environ["GRAPHHOPPER_URL"]),os.getenv("GRAPHHOPPER_PROFILE","bus"),actual) if ok else []
    final={"geometry_accepted":ok,"editor_only":True,"length_km":round(actual.length/1000,3),"endpoint_deviation_m":round(endpoint,2),"max_segment_m":round(max_segment,2),"direction_counts":dict(counts),"direction_conflicts":conflicts,"sharp_reversals":unexplained,"source_supported_reversals":[t for t in turns if t["source_supported"]],"commercial_20_kmh_scenario_minutes":math.ceil(actual.length/1000/20*60),"timing_chunks_total":len(times),"timing_chunks_accepted":sum(t["accepted"] for t in times),"graphhopper_running_minutes":round(sum(t["seconds"] for t in times)/60,2) if times and all(t["accepted"] for t in times) else None}
    report={**old,"final":final,"spur_repairs":repairs,"stop_candidates":stops,"stop_counts":dict(Counter(s["classification"] for s in stops)),"stop_source":provenance,"timing_chunks":times,"frequency_verified":False,"eligible_for_gtfs":False}
    out=ROOT/"research-output/calarca-reversals";out.mkdir(parents=True,exist_ok=True)
    (out/"report.json").write_text(json.dumps({**prior,"prior_run":48859050834,"routes":[next(r for r in prior["routes"] if r["route_id"]=="R24"),report]},indent=2))
    (out/"review.geojson").write_text(json.dumps({"type":"FeatureCollection","features":[f for f in features if f["properties"].get("route_id")=="R24"]+[{"type":"Feature","properties":{"route_id":"R25","layer":"full_editor_candidate","geometry_accepted":ok,"editor_only":True},"geometry":{"type":"LineString","coordinates":cs}}]}))
    print("R25_REVERSAL_FINAL",json.dumps({"final":final,"spur_repairs":repairs,"stop_counts":report["stop_counts"]}),flush=True)
if __name__=="__main__":main()
