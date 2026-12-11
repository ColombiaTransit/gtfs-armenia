"""R24/R25 independent geometry and stop review, no inferred headways."""
import argparse,hashlib,json,math,os
from pathlib import Path
from collections import Counter
import requests
from shapely.geometry import LineString,Point
from shapely.ops import substring
from review_network import ROOT,shape_coords,load_stop_inventory,stop_passages,r9_stop_selection
from review_r9 import xy,ll,chunk
from repair_long_segments import SOURCE_SHA,route_url
from repair_r9_local import endpoint_probe

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--stops",type=Path,required=True)
    a=p.parse_args()
    src=ROOT/"data/shapes.json"
    assert hashlib.sha256(src.read_bytes()).hexdigest()==SOURCE_SHA
    source=json.loads(src.read_text())
    nodes,provenance=load_stop_inventory(a.stops)
    session=requests.Session()
    session.headers.update({"Accept":"application/json","User-Agent":"ColombiaTransit Calarca geometry review"})
    cid=os.getenv("CF_ACCESS_CLIENT_ID");secret=os.getenv("CF_ACCESS_CLIENT_SECRET")
    if cid and secret:session.headers.update({"CF-Access-Client-Id":cid,"CF-Access-Client-Secret":secret})
    url=route_url(os.environ["GRAPHHOPPER_URL"]);profile=os.getenv("GRAPHHOPPER_PROFILE","bus")
    results=[];features=[]
    for rid,key in (("R24","24"),("R25","25")):
        cs=shape_coords([r for r in source if str(r["ruta"])==key],rid)
        ref=LineString([xy(p) for p in cs])
        features.append({"type":"Feature","properties":{"route_id":rid,"layer":"source"},"geometry":{"type":"LineString","coordinates":cs}})
        rows=[]
        n=math.ceil(ref.length/1500)
        for i in range(n):
            lo,hi=ref.length*i/n,ref.length*(i+1)/n
            part=substring(ref,lo,hi)
            qa,route=chunk(session,url,profile,part)
            mode="directed_vias"
            if not qa["accepted"]:
                for candidate in ("directed","plain"):
                    q,c=endpoint_probe(session,url,profile,part,candidate)
                    if q["accepted"]:qa,route,mode=q,c,candidate;break
            row={"start_m":round(lo,2),"end_m":round(hi,2),"mode":mode,**qa}
            rows.append(row)
            if route:features.append({"type":"Feature","properties":{"route_id":rid,"layer":"routed_chunk",**row},"geometry":{"type":"LineString","coordinates":route}})
        matches=[]
        for k,node in nodes.items():
            pt=Point(xy((node["lon"],node["lat"])))
            if ref.distance(pt)>30:continue
            pp=stop_passages(list(ref.coords),pt)
            if not pp:continue
            hit,kind=r9_stop_selection(list(ref.coords),pt,pp)
            row={"osm_id":k,"classification":kind,"selected_chainage_m":round(hit[2],2) if hit else None,"passages":[{"chainage_m":round(s,2),"distance_m":round(d,2)} for _,d,s in pp],"verified":False}
            matches.append(row)
            features.append({"type":"Feature","properties":{"route_id":rid,"layer":"stop_candidate",**row},"geometry":{"type":"Point","coordinates":ll(pt)}})
        accepted=[r for r in rows if r["accepted"]]
        result={"route_id":rid,"source_length_km":round(ref.length/1000,3),"source_end_gap_m":round(Point(ref.coords[0]).distance(Point(ref.coords[-1])),2),"max_source_segment_m":round(max(math.dist(x,y) for x,y in zip(ref.coords,list(ref.coords)[1:])),2),"chunks_total":n,"chunks_accepted":len(accepted),"accepted_reference_pct":round(100*len(accepted)/n,2),"graphhopper_running_minutes":round(sum(r["seconds"] for r in accepted)/60,2) if len(accepted)==n else None,"commercial_20_kmh_scenario_minutes":math.ceil(ref.length/1000/20*60),"stop_counts":dict(Counter(r["classification"] for r in matches)),"stop_source":provenance,"frequency_verified":False,"eligible_for_gtfs":False,"chunks":rows,"stop_candidates":matches}
        results.append(result)
        print("CALARCA_REVIEW",json.dumps({k:v for k,v in result.items() if k not in ("chunks","stop_candidates")}),flush=True)
    out=ROOT/"research-output/calarca-review";out.mkdir(parents=True,exist_ok=True)
    (out/"report.json").write_text(json.dumps({"source_sha256":SOURCE_SHA,"routes":results},indent=2))
    (out/"review.geojson").write_text(json.dumps({"type":"FeatureCollection","features":features}))
if __name__=="__main__":main()
