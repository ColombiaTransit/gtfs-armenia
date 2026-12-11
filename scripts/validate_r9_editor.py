"""Validate pinned R9 assembled geometry and build editor-only timing scenario."""
import argparse,json,math,hashlib,os
from collections import Counter
from pathlib import Path
import requests
from shapely.geometry import LineString,Point
from shapely.ops import substring
from review_network import ROOT,shape_coords,load_stop_inventory,stop_passages,r9_stop_selection
from review_r9 import xy,ll
from repair_long_segments import SOURCE_SHA,route_url,samples
from repair_r9_local import road_index,road_direction
from repair_r9_carriageway import route_request
from review_r9_cases import compare,bearing

def stitch(pieces,source_length):
    coords=[];cursor=0.;gaps=[]
    for f in sorted(pieces,key=lambda f:f["properties"]["start_m"]):
        p=f["properties"];a,b=p["start_m"],p["end_m"]
        if abs(a-cursor)>.03 or b<=a:raise ValueError("Noncontiguous source partition")
        cs=[tuple(q) for q in f["geometry"]["coordinates"]]
        if len(cs)<2:raise ValueError("Empty piece")
        if coords:
            gap=math.dist(xy(coords[-1]),xy(cs[0]));gaps.append(gap)
            if gap>1:raise ValueError("Seam exceeds 1 m")
            # Submeter numerical joins only. No connecting a different road.
            if gap<.001:cs=cs[1:]
        coords.extend(cs);cursor=b
    if abs(cursor-source_length)>.03:raise ValueError("Incomplete source partition")
    return coords,gaps

def timing(session,url,profile,ref):
    # Use short chunks, exact routed endpoints, and local orientation.
    n=math.ceil(ref.length/1000);rows=[]
    for i in range(n):
        a,b=ref.length*i/n,ref.length*(i+1)/n
        part=substring(ref,a,b)
        anchors=samples(part,200)
        points=[ll(p) for p in anchors]
        heads=[bearing(part,part.project(p)) for p in anchors]
        cs,r=route_request(session,url,profile,points,heads)
        if not cs:
            rows.append({"start_m":a,"end_m":b,"accepted":False,**r});continue
        actual=LineString([xy(p) for p in cs]);seconds=r["seconds"]
        snap=max(part.interpolate(0).distance(actual.interpolate(0)),part.interpolate(part.length).distance(actual.interpolate(actual.length)))
        deviation=compare(part,actual);ratio=actual.length/part.length
        along=[part.project(p) for p in samples(actual,10)]
        backward=max([0]+[x-y for x,y in zip(along,along[1:])])
        accepted=snap<=10 and deviation<=25 and .90<=ratio<=1.10 and backward<=20 and seconds>0 and 3<=part.length/seconds*3.6<=80
        rows.append({"start_m":a,"end_m":b,"accepted":accepted,"seconds":seconds,"snap_m":round(snap,2),"deviation_m":round(deviation,2),"length_ratio":round(ratio,4),"backward_step_m":round(backward,2)})
    return rows

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--final",type=Path,required=True);p.add_argument("--local",type=Path,required=True)
    args=p.parse_args()
    prior=json.loads((args.final/"report.json").read_text())
    src=ROOT/"data/shapes.json"
    assert hashlib.sha256(src.read_bytes()).hexdigest()==prior["source_sha256"]==SOURCE_SHA
    assert prior["coverage_pct"]==100 and not prior["missing_intervals"] and prior["seams_over_5m"]==0
    assert any(c["case"]=="31+33" and c["status"]=="official_detour_candidate" for c in prior["cases"])
    source=shape_coords([x for x in json.loads(src.read_text()) if str(x["ruta"])=="9"],"R9")
    features=json.loads((args.final/"review.geojson").read_text())["features"]
    coords,gaps=stitch([f for f in features if f["properties"]["layer"]=="assembled_piece"],prior["source_length_m"])
    ref=LineString([xy(p) for p in coords]);original=LineString([xy(p) for p in source])
    ds=[math.dist(xy(a),xy(b)) for a,b in zip(coords,coords[1:])]
    # Remove tiny seam points only if exact duplicates.
    endpoint=max(Point(xy(coords[0])).distance(Point(xy(source[0]))),Point(xy(coords[-1])).distance(Point(xy(source[-1]))))
    roads=road_index(json.loads((args.local/"roads.json").read_text())["elements"])
    directions=road_direction(ref,roads)
    counts=Counter(x["status"] for x in directions)
    # A mapped reverse-direction sample needs review, not automatic acceptance.
    suspicious=[x for x in directions if x["status"] in ("reverse","off_network","conditional")]
    # Check sharp local reversals at 10 m sampling (not normal turns).
    reversals=[]
    for d in range(10,int(ref.length)-10,10):
        a,b,c=(ref.interpolate(x) for x in (d-10,d,d+10))
        u=(b.x-a.x,b.y-a.y);v=(c.x-b.x,c.y-b.y)
        if math.hypot(*u)>3 and math.hypot(*v)>3:
            dot=sum(x*y for x,y in zip(u,v))/(math.hypot(*u)*math.hypot(*v))
            if dot<-.95:reversals.append({"chainage_m":d,"point":ll(b)})
    session=requests.Session();session.headers.update({"Accept":"application/json","User-Agent":"ColombiaTransit R9 end-to-end QA"})
    cid=os.getenv("CF_ACCESS_CLIENT_ID");secret=os.getenv("CF_ACCESS_CLIENT_SECRET")
    if cid and secret:session.headers.update({"CF-Access-Client-Id":cid,"CF-Access-Client-Secret":secret})
    url=route_url(os.environ["GRAPHHOPPER_URL"]);profile=os.getenv("GRAPHHOPPER_PROFILE","bus")
    times=timing(session,url,profile,ref)
    accepted=[x for x in times if x["accepted"]]
    all_times=len(accepted)==len(times)
    routed_seconds=sum(x["seconds"] for x in accepted) if all_times else None
    # Commercial speed scenario includes normal service slowing/dwell.
    cycle=max(math.ceil(ref.length/1000/20*60),math.ceil(routed_seconds/60) if routed_seconds is not None else 0)
    headway=math.ceil(cycle/8)
    nodes,stop_source=load_stop_inventory(ROOT/"data")
    stops=[]
    for k,node in nodes.items():
        p=Point(xy((node["lon"],node["lat"])))
        pp=stop_passages(list(ref.coords),p) if ref.distance(p)<=30 else []
        if pp:
            hit,classification=r9_stop_selection(list(ref.coords),p,pp)
            stops.append({"osm_id":k,"classification":classification,"selected":None if hit is None else {"chainage_m":round(hit[2],2),"distance_m":round(hit[1],2)},"passages":[{"chainage_m":round(s,2),"distance_m":round(d,2)} for _,d,s in pp]})
    unique=[x for x in stops if x["selected"] is not None]
    # A continuous candidate is eligible only with no unresolved direction
    # conflicts or sharp reversals, and at least two unique stop candidates.
    geom_ok=endpoint<=20 and max(ds)<=1000 and .85<=ref.length/original.length<=1.15 and not suspicious and not reversals
    out=ROOT/"research-output/r9-editor";out.mkdir(parents=True,exist_ok=True)
    report={"route_id":"R9","source_sha256":SOURCE_SHA,"prior_run":48791131655,"variant":"published_August_2026_detour_current_validity_unverified","editor_only":True,"geometry_accepted":geom_ok,"eligible":geom_ok and len(unique)>=2,"length_km":round(ref.length/1000,4),"source_length_km":round(original.length/1000,4),"max_seam_m":round(max(gaps,default=0),3),"max_segment_m":round(max(ds),2),"endpoint_deviation_m":round(endpoint,2),"direction_counts":dict(counts),"direction_conflicts":suspicious,"sharp_reversals":reversals,"timing_chunks_accepted":len(accepted),"timing_chunks_total":len(times),"graphhopper_running_seconds":routed_seconds,"commercial_speed_kmh":20,"cycle_minutes":cycle,"headway_minutes":headway,"headway_basis":"Historical 8 vehicles retained as hypothetical scenario; current fleet not verified","alternate_headway_minutes":12,"alternate_fleet_needed":math.ceil(cycle/12),"window":["06:00:00","19:00:00"],"window_basis":"Historical register, current operation unverified","stop_source":stop_source,"unique_stop_candidates":sum(x["classification"]=="unique_proximity_candidate" for x in unique),"directional_stop_candidates":sum(x["classification"]=="right_side_opposing_passage_candidate" for x in unique),"selected_stop_candidates":len(unique),"ambiguous_stop_candidates":len(stops)-len(unique),"stops":stops,"timing_chunks":times}
    (out/"report.json").write_text(json.dumps(report,indent=2))
    (out/"shape.geojson").write_text(json.dumps({"type":"Feature","properties":{"route_id":"R9","editor_only":True},"geometry":{"type":"LineString","coordinates":coords}}))
    print("R9_EDITOR_SUMMARY",json.dumps({k:v for k,v in report.items() if k not in ("stops","timing_chunks","direction_conflicts","sharp_reversals")}),flush=True)
    print("R9_EDITOR_CONFLICTS",json.dumps({"direction":suspicious,"sharp_reversals":reversals}),flush=True)
if __name__=="__main__":main()
