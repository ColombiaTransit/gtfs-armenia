"""Finish the four identified R24/R25 cases on the pinned corrected source order."""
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
from repair_r9_carriageway import seam
from validate_r9_editor import timing

# Fixed windows for the observed failure modes, not a global tolerance change.
CASES={
 "R24":[("Curva del Periodista",[(2585.84,3624.65),(2500,3694.06)],60),
        ("Florida bridge return",[(16812.67,17357.38),(16692.67,17500)],60)],
 "R25":[("Calle 20 seam",[(21850,22750),(21600,22900)],50),
        ("Calarca terminal approach",[(26012.60,None),(25800,None),(25400,None)],80)]
}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--prior",type=Path,required=True);p.add_argument("--stops",type=Path,required=True);a=p.parse_args()
    prior=json.loads((a.prior/"report.json").read_text())
    src=ROOT/"data/shapes.json";assert hashlib.sha256(src.read_bytes()).hexdigest()==prior["source_sha256"]==SOURCE_SHA
    source=json.loads(src.read_text());raw=(a.prior/"roads.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest()==prior["road_snapshot_sha256"]
    roads,normalization=ordinary_bus_lanes(json.loads(raw)["elements"]);index=road_index(roads)
    features=json.loads((a.prior/"review.geojson").read_text())["features"]
    nodes,provenance=load_stop_inventory(a.stops)
    session=requests.Session();session.headers.update({"Accept":"application/json","User-Agent":"ColombiaTransit Calarca final four cases"})
    cid=os.getenv("CF_ACCESS_CLIENT_ID");secret=os.getenv("CF_ACCESS_CLIENT_SECRET")
    if cid and secret:session.headers.update({"CF-Access-Client-Id":cid,"CF-Access-Client-Secret":secret})
    url=route_url(os.environ["GRAPHHOPPER_URL"]);profile=os.getenv("GRAPHHOPPER_PROFILE","bus")
    out=ROOT/"research-output/calarca-final";out.mkdir(parents=True,exist_ok=True)
    results=[];geo=[]
    for old in prior["routes"]:
        rid=old["route_id"];assert old["source_orientation"]=="original_archive_order_alternative"
        ref=route_line(shape_coords([x for x in source if str(x["ruta"])==rid[1:]],rid)[::-1])
        base=[(f["properties"]["start_m"],f["properties"]["end_m"],f["geometry"]["coordinates"]) for f in features if f["properties"].get("route_id")==rid and f["properties"].get("layer")=="assembled_piece"]
        patches=[];cases=[]
        for name,windows,limit in CASES[rid]:
            row={"case":name,"status":"unresolved","max_case_deviation_m":limit,"attempts":[]}
            for start,end in windows:
                end=ref.length if end is None else end
                cs,res=context_candidate(session,url,profile,ref,base,start,end,index,limit)
                row["attempts"].append({"window":[start,end],**res})
                if cs:
                    patches.append((start,end,cs));row.update(status="editor_candidate",start_m=start,end_m=end,qa=res["qa"])
                    geo.append(feature(rid,"final_case_candidate",cs,case=name,**res["qa"]))
                    break
            cases.append(row);print("CALARCA_FINAL_CASE",json.dumps({"route_id":rid,**{k:v for k,v in row.items() if k!="attempts"}}),flush=True)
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
        print("CALARCA_FINAL_SUMMARY",json.dumps({k:v for k,v in report.items() if k not in ("cases","seams","stop_candidates","timing_chunks")}),flush=True)
        (out/"report.json").write_text(json.dumps({"source_sha256":SOURCE_SHA,"prior_run":48855267279,"road_snapshot_sha256":hashlib.sha256(raw).hexdigest(),"routes":results},indent=2))
        (out/"review.geojson").write_text(json.dumps({"type":"FeatureCollection","features":geo}))
if __name__=="__main__":main()
