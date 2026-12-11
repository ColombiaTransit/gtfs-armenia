"""Resolve R25 terminal via verified shared street nodes; retain accepted R24."""
import argparse,hashlib,json,math,os
from collections import Counter
from pathlib import Path
import requests
from shapely.geometry import LineString,Point
from review_network import ROOT,shape_coords,load_stop_inventory,stop_passages,r9_stop_selection
from review_r9 import xy,ll
from repair_long_segments import SOURCE_SHA,route_url
from repair_r9_local import road_index,road_direction
from repair_calarca_local import context_candidate,route_line,feature,direction_conflicts
from review_calarca_orientation import ordinary_bus_lanes
from finalize_r9_residuals import assemble
from repair_r9_carriageway import seam,route_request
from review_r9_cases import validate,bearing,cut_anchor,compare
from shapely.ops import substring
from private_overpass import query_overpass
from validate_r9_editor import timing

# These nodes belong to the named intersecting OSM ways in the pinned
# road snapshot. Verify the node membership before routing; never bypass
# GraphHopper restrictions or construct a straight connector.
JUNCTIONS=[(3003932735,(1319134293,1319134292)),
           (3003932733,(1319134292,1319134503))]
def junction_points(elements):
    ways={w["id"]:w for w in elements if w["type"]=="way"}
    points=[]
    for node,ids in JUNCTIONS:
        values=[]
        for wid in ids:
            w=ways[wid];i=w["nodes"].index(node);p=w["geometry"][i]
            values.append([p["lon"],p["lat"]])
        if seam(*values)>.1:raise ValueError("Shared junction coordinates differ")
        points.append(values[0])
    return points

def terminal(session,url,profile,ref,base,index,elements):
    vias=junction_points(elements);end=ref.length;right=ll(ref.interpolate(end))
    attempts=[]
    w=next(w for w in elements if w["type"]=="way" and w["id"]==1319134503)
    direct_line=route_line([[p["lon"],p["lat"]] for p in w["geometry"]])
    middle=ll(direct_line.interpolate(direct_line.length*.5))
    # Preserve upstream accepted geometry with ordered context anchors.
    # A wider window retains the original 15% length-ratio criterion.
    def anchor(d):
        return next(cut_anchor(ref,cs,d) for a,b,cs in base if a<=d<=b)
    for start in (27277.10,27220.,27140.,27096.45,26200.,26050.,25800.):
        try:
            if start==27277.10:
                left=next(cs[-1] for a,b,cs in base if abs(b-start)<.02)
            else:left=anchor(start)
            context=[anchor(d) for d in range(math.ceil((start+40)/100)*100,27200,100)]
        except (ValueError,StopIteration):continue
        part=substring(ref,start,end)
        for variant,tail,limit in (("direct_Carrera23",vias+[middle],50),("detour",vias,80)):
            good=[]
            points=[left,*context,*tail,right]
            for mode,heads in (("plain",None),("directed",[bearing(part,0)]+[bearing(ref,ref.project(Point(xy(v)))) for v in points[1:-1]]+[bearing(part,part.length)])):
                cs,r=route_request(session,url,profile,points,heads)
                qa={"accepted":False,**r}
                if cs:
                    qa,g=validate(part,cs,left,right,index,limit,r["seconds"])
                    offsets=[g.distance(Point(xy(v))) for v in points[1:-1]]
                    pos=[g.project(Point(xy(v))) for v in points[1:-1]]
                    qa.update(via_offsets_m=[round(d,2) for d in offsets],street_details=r.get("details",{}))
                    # Explicit single-case exception to the local length ratio:
                    # the observed 180.64 m terminal reference has a legal
                    # router alternative of about 346 m. All other checks stay.
                    if variant=="detour" and start==27277.10:
                        count=qa["road_counts"]
                        extra=g.length-part.length
                        qa["extra_length_m"]=round(extra,2)
                        qa["terminal_length_exception"]=True
                        qa["accepted"]=(0<=extra<=180 and qa["deviation_m"]<=80
                            and qa["aligned_pct"]>=95 and qa["backward_step_m"]<=40
                            and not any(count.get(k,0) for k in ("reverse","off_network","conditional"))
                            and 3<=g.length/r["seconds"]*3.6<=80)
                    qa["accepted"]=qa["accepted"] and max(offsets,default=0)<=5 and all(x<y for x,y in zip(pos,pos[1:])) and qa["left_seam_m"]<=1 and qa["right_seam_m"]<=5
                    streets={x[2] for x in r.get("details",{}).get("street_name",[])}
                    if variant=="detour":
                        qa["accepted"]=qa["accepted"] and qa["aligned_pct"]>=90 and "Carrera 22" in streets and "Calle 35" in streets
                    else:
                        qa["accepted"]=qa["accepted"] and "Carrera 23" in streets
                    if qa["accepted"]:good.append((cs,qa,g))
                attempts.append({"window":[start,end],"variant":variant,"mode":mode,**qa})
            if len(good)==2 and compare(good[0][2],good[1][2])<=10:
                cs,qa,g=good[0]
                return (start,end,cs),{"status":"editor_candidate","variant":variant,"qa":qa,"attempts":attempts,"junctions":vias,"note":"A detour is a router-supported editor hypothesis, not a confirmed current BASA itinerary."}
    return None,{"status":"unresolved","attempts":attempts,"junctions":vias}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--prior",type=Path,required=True);p.add_argument("--orientation",type=Path,required=True);p.add_argument("--stops",type=Path,required=True);a=p.parse_args()
    prior=json.loads((a.prior/"report.json").read_text())
    src=ROOT/"data/shapes.json";assert hashlib.sha256(src.read_bytes()).hexdigest()==prior["source_sha256"]==SOURCE_SHA
    source=json.loads(src.read_text());raw=(a.orientation/"roads.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest()==prior["road_snapshot_sha256"]
    roads,normalization=ordinary_bus_lanes(json.loads(raw)["elements"]);index=road_index(roads)
    features=json.loads((a.prior/"review.geojson").read_text())["features"]
    nodes,provenance=load_stop_inventory(a.stops)
    session=requests.Session();session.headers.update({"Accept":"application/json","User-Agent":"ColombiaTransit Calarca final four cases"})
    cid=os.getenv("CF_ACCESS_CLIENT_ID");secret=os.getenv("CF_ACCESS_CLIENT_SECRET")
    if cid and secret:session.headers.update({"CF-Access-Client-Id":cid,"CF-Access-Client-Secret":secret})
    url=route_url(os.environ["GRAPHHOPPER_URL"]);profile=os.getenv("GRAPHHOPPER_PROFILE","bus")
    out=ROOT/"research-output/calarca-terminal";out.mkdir(parents=True,exist_ok=True)
    results=[];geo=[]
    # Restriction relations are diagnostic, not permission to override routing.
    try:
        q='[out:json][timeout:60];way(id:1319134503)->.w;node(id:3003932733)->.n;(rel(bw.w)["type"="restriction"];rel(bn.n)["type"="restriction"];.w;);out body;'
        data=query_overpass(q)
        (out/"turn-restrictions.json").write_text(json.dumps(data))
    except RuntimeError as e:
        (out/"turn-restrictions.json").write_text(json.dumps({"status":"unavailable","reason":str(e)}))
    for old in prior["routes"]:
        rid=old["route_id"]
        if rid=="R24":
            assert old["final"]["geometry_accepted"]
            results.append(old);geo.extend(f for f in features if f["properties"].get("route_id")==rid)
            continue
        ref=route_line(shape_coords([x for x in source if str(x["ruta"])==rid[1:]],rid)[::-1])
        base=[(f["properties"]["start_m"],f["properties"]["end_m"],f["geometry"]["coordinates"]) for f in features if f["properties"].get("route_id")==rid and f["properties"].get("layer")=="assembled_piece"]
        patches=[];cases=[]
        patch,row=terminal(session,url,profile,ref,base,index,roads)
        if patch:
            patches.append(patch)
            geo.append(feature(rid,"terminal_candidate",patch[2],**row["qa"]))
        cases.append(row);print("R25_TERMINAL_CASE",json.dumps({k:v for k,v in row.items() if k!="attempts"}),flush=True)
        seg,missing,seams=assemble(ref,base,patches)
        for start,end,cs in seg:geo.append(feature(rid,"assembled_piece",cs,start_m=round(start,2),end_m=round(end,2)))
        covered=sum(b-a for a,b,_ in seg)
        final={"geometry_accepted":False,"reason":"missing_intervals_or_seams"}
        stops=[];times=[]
        if not missing and max((s["gap_m"] for s in seams),default=0)<=1:
            coords=[]
            for start,end,cs in seg:
                coords.extend(cs[1:] if coords and seam(coords[-1],cs[0])<.001 else cs)
            actual=route_line(coords)
            counts=Counter(r["status"] for r in road_direction(actual,index))
            conflicts=direction_conflicts(coords,index);reversals=[]
            for d in range(10,int(actual.length)-10,10):
                a0,b0,c0=(actual.interpolate(x) for x in (d-10,d,d+10))
                u=(b0.x-a0.x,b0.y-a0.y);v=(c0.x-b0.x,c0.y-b0.y)
                if math.hypot(*u)>3 and math.hypot(*v)>3 and sum(x*y for x,y in zip(u,v))/(math.hypot(*u)*math.hypot(*v))<-.95:reversals.append(d)
            endpoint=max(Point(ref.coords[0]).distance(Point(actual.coords[0])),Point(ref.coords[-1]).distance(Point(actual.coords[-1])))
            ok=not conflicts and not reversals and endpoint<=25 and .85<=actual.length/ref.length<=1.15
            final={"geometry_accepted":ok,"length_km":round(actual.length/1000,3),"endpoint_deviation_m":round(endpoint,2),"direction_counts":dict(counts),"direction_conflicts":conflicts,"sharp_reversals":reversals,"commercial_20_kmh_scenario_minutes":math.ceil(actual.length/1000/20*60)}
            geo.append(feature(rid,"full_editor_candidate",coords,geometry_accepted=ok))
            for k,node in nodes.items():
                pt=Point(xy((node["lon"],node["lat"])))
                if actual.distance(pt)>30:continue
                pp=stop_passages(list(actual.coords),pt)
                if not pp:continue
                hit,kind=r9_stop_selection(list(actual.coords),pt,pp)
                stops.append({"osm_id":k,"classification":kind,"selected_chainage_m":round(hit[2],2) if hit else None,"verified":False,"passages":[{"chainage_m":round(s,2),"distance_m":round(d,2)} for _,d,s in pp]})
            if ok:
                times=timing(session,url,profile,actual)
                final.update(timing_chunks_total=len(times),timing_chunks_accepted=sum(r["accepted"] for r in times),graphhopper_running_minutes=round(sum(r["seconds"] for r in times)/60,2) if all(r["accepted"] for r in times) else None)
        report={"route_id":rid,"source_length_m":round(ref.length,2),"prior_coverage_pct":old["assembled_coverage_pct"],"assembled_coverage_pct":round(covered/ref.length*100,2),"missing_intervals":missing,"unresolved_reference_m":round(ref.length-covered,2),"seams_over_1m":sum(s["gap_m"]>1 for s in seams),"max_seam_m":max((s["gap_m"] for s in seams),default=None),"final":final,"stop_counts":dict(Counter(r["classification"] for r in stops)),"stop_source":provenance,"frequency_verified":False,"eligible_for_gtfs":False,"cases":cases,"seams":seams,"stop_candidates":stops,"timing_chunks":times}
        results.append(report)
        print("R25_TERMINAL_SUMMARY",json.dumps({k:v for k,v in report.items() if k not in ("cases","seams","stop_candidates","timing_chunks")}),flush=True)
        (out/"report.json").write_text(json.dumps({"source_sha256":SOURCE_SHA,"prior_run":48855991758,"road_snapshot_sha256":hashlib.sha256(raw).hexdigest(),"routes":results},indent=2))
        (out/"review.geojson").write_text(json.dumps({"type":"FeatureCollection","features":geo}))
if __name__=="__main__":main()
