"""R24/R25 staged reconstruction using the R9 method, never infer a timetable.

Preserve accepted intervals unless the independent road-direction audit
contradicts them. Split only rejected spans, then repair residual groups and
seams with wider local context. Keep two route identities and distinct ends.
"""
import argparse,json,math,hashlib,os
from collections import Counter
from pathlib import Path
import requests
from shapely.geometry import LineString,Point
from shapely.ops import substring
from review_network import ROOT,shape_coords,load_stop_inventory,stop_passages,r9_stop_selection
from review_r9 import xy,ll
from repair_long_segments import SOURCE_SHA,route_url
from repair_r9_local import road_index,road_direction,endpoint_probe,repair_interval
from repair_r9_carriageway import grouped,solve_group,seam,route_request,legal_candidates
from review_r9_cases import validate,compare,bearing,cut_anchor
from finalize_r9_residuals import assemble
from validate_r9_editor import timing
from private_overpass import query_overpass

def feature(rid,layer,cs,**p):
    return {"type":"Feature","properties":{"route_id":rid,"layer":layer,**p},"geometry":{"type":"LineString","coordinates":cs}}

def route_line(cs):return LineString([xy(p) for p in cs])
def coord(g):return [ll(Point(p)) for p in g.coords]
def direction_conflicts(cs,index):
    return [r for r in road_direction(route_line(cs),index) if r["status"] in ("reverse","off_network","conditional")]

def local_qa(qa,cs,index):
    if not qa.get("accepted") or not cs:return qa
    conflicts=direction_conflicts(cs,index)
    return {**qa,"accepted":not conflicts,"direction_conflicts":conflicts}

def context_candidate(session,url,profile,ref,base,a,b,index,limit=50):
    """Use actual neighbor geometry for anchor positions, not invented bridges."""
    def anchor(d):
        if abs(d)<.02:return ll(ref.interpolate(0))
        if abs(d-ref.length)<.02:return ll(ref.interpolate(ref.length))
        for x,y,cs in base:
            if x-.02<=d<=y+.02:return cut_anchor(ref,cs,min(y,max(x,d)))
        raise ValueError("No accepted context anchor")
    try:left,right=anchor(a),anchor(b)
    except ValueError as e:return None,{"reason":str(e)}
    part=substring(ref,a,b)
    attempts=[];valid=[]
    heads=[bearing(part,0),bearing(part,part.length)]
    alternatives=[("directed",[left,right],heads),("plain",[left,right],None)]
    for frac in (.25,.5,.75):
        c=legal_candidates(part,part.length*frac,index)
        if c:alternatives.append(("via_"+str(c[0]["way"]),[left,c[0]["point"],right],None))
    for mode,points,h in alternatives:
        cs,r=route_request(session,url,profile,points,h)
        qa={"accepted":False,**r}
        if cs:
            try:qa,g=validate(part,cs,left,right,index,limit,r["seconds"])
            except (ValueError,TypeError,KeyError,ZeroDivisionError):qa={"accepted":False,"reason":"invalid_candidate"}
        attempts.append({"mode":mode,**qa})
        if qa["accepted"]:valid.append((mode,qa,cs,g))
        if qa["accepted"] and qa["deviation_m"]<=50:
            return cs,{"accepted":True,"mode":mode,"qa":qa,"attempts":attempts}
    # R9-style context exception: only if actual mapped road alignment is
    # very strong and two requests agree. Not independent operational evidence.
    for mode,qa,cs,g in valid:
        if qa["aligned_pct"]>=90 and any(m!=mode and compare(g,h)<=10 for m,q,c,h in valid):
            return cs,{"accepted":True,"mode":mode,"qa":qa,"attempts":attempts,"exception":"two agreeing routes; strong mapped direction evidence"}
    return None,{"accepted":False,"attempts":attempts}

def audit_route(rid,ref,prior,features,index,session,url,profile,nodes,provenance):
    geo=[feature(rid,"source",coord(ref))];rows=[];n=len(prior["chunks"])
    def probe(part,mode):
        qa,cs=endpoint_probe(session,url,profile,part,mode)
        return local_qa(qa,cs,index),cs
    for i,old in enumerate(prior["chunks"]):
        a,b=ref.length*i/n,ref.length*(i+1)/n
        assert abs(a-old["start_m"])<.02 and abs(b-old["end_m"])<.02
        hits=[f for f in features if f["properties"].get("route_id")==rid and f["properties"].get("layer")=="routed_chunk" and abs(f["properties"]["start_m"]-a)<.02]
        cs=hits[0]["geometry"]["coordinates"] if len(hits)==1 else None
        qa=local_qa(old,cs,index)
        if cs and qa["accepted"]:leaves=[{"start_m":a,"end_m":b,"accepted":True,"mode":"pinned_previous_result","qa":qa,"coords":cs}]
        else:leaves=repair_interval(ref,a,b,probe)
        rows.extend({"parent_chunk":i+1,**r} for r in leaves)
    local_m=sum(r["end_m"]-r["start_m"] for r in rows if r["accepted"])
    base=[(r["start_m"],r["end_m"],r["coords"]) for r in rows if r["accepted"]]
    groups=grouped(rows);patches=[];cases=[]
    for group in groups:
        i,j=group[0],group[-1];a,b=rows[i]["start_m"],rows[j]["end_m"]
        part=substring(ref,a,b);samples=road_direction(part,index)
        row={"first_interval":i,"last_interval":j,"start_m":round(a,2),"end_m":round(b,2),"length_m":round(b-a,2),"source_direction_counts":dict(Counter(s["status"] for s in samples)),"source_road_names":sorted({s["name"] for s in samples if s["name"]}),"status":"unresolved","attempts":[]}
        cs=None
        if i>0 and j+1<len(rows):
            cs,result=solve_group(session,url,profile,part,rows[i-1]["coords"][-1],rows[j+1]["coords"][0],index)
            row["attempts"].append({"window":[a,b],"kind":"neighbor_endpoints",**result})
            if cs:patches.append((a,b,cs));row.update(status="editor_candidate",method="neighbor_endpoints")
        if not cs:
            # Try bounded context first; do not extend into a different failed
            # group or a previously chosen patch. Retain separate endpoints.
            lower=rows[i-1]["start_m"] if i else 0
            upper=rows[j+1]["end_m"] if j+1<len(rows) else ref.length
            for margin in (90,180,300):
                x=max(lower,a-margin);y=min(upper,b+margin)
                if any(x<v-.02 and y>u+.02 for u,v,_ in patches):continue
                if x==a and a>0 or y==b and b<ref.length:continue
                cs,res=context_candidate(session,url,profile,ref,base,x,y,index,50)
                row["attempts"].append({"window":[x,y],"kind":"context",**res})
                if cs:patches.append((x,y,cs));row.update(status="editor_candidate",method="context",context_start_m=x,context_end_m=y);break
        cases.append(row)
        geo.append(feature(rid,"residual_reference",coord(part),**{k:v for k,v in row.items() if k!="attempts"}))
        if cs:geo.append(feature(rid,"group_candidate",cs,first_interval=i,last_interval=j))
        print("CALARCA_CASE",json.dumps({"route_id":rid,**{k:v for k,v in row.items() if k!="attempts"}}),flush=True)
    seg,missing,seams=assemble(ref,base,patches)
    # Address inherited seams individually using context on each side.
    seam_repairs=[]
    for s in seams:
        if s["gap_m"]<=1:continue
        d=s["chainage_m"];record={**s,"status":"unresolved","attempts":[]}
        for margin in (60,120,180):
            a=max(0,d-margin);b=min(ref.length,d+margin)
            if any(a<y-.02 and b>x+.02 for x,y,_ in patches):continue
            if any(a<y-.02 and b>x+.02 for x,y in missing):continue
            cs,res=context_candidate(session,url,profile,ref,base,a,b,index,50)
            record["attempts"].append({"window":[a,b],**res})
            if cs:patches.append((a,b,cs));record["status"]="editor_candidate";break
        seam_repairs.append(record)
    seg,missing,seams=assemble(ref,base,patches)
    covered=sum(b-a for a,b,_ in seg)
    for a,b,cs in seg:geo.append(feature(rid,"assembled_piece",cs,start_m=round(a,2),end_m=round(b,2)))
    final={"geometry_accepted":False,"reason":"missing_intervals_or_seams"}
    stops=[];times=[]
    if not missing and max((s["gap_m"] for s in seams),default=0)<=1:
        coords=[]
        for a,b,cs in seg:
            if coords and seam(coords[-1],cs[0])<.001:coords.extend(cs[1:])
            else:coords.extend(cs)
        actual=route_line(coords)
        counts=Counter(r["status"] for r in road_direction(actual,index))
        conflicts=direction_conflicts(coords,index)
        reversals=[]
        for d in range(10,int(actual.length)-10,10):
            a,b,c=(actual.interpolate(x) for x in (d-10,d,d+10))
            u=(b.x-a.x,b.y-a.y);v=(c.x-b.x,c.y-b.y)
            if math.hypot(*u)>3 and math.hypot(*v)>3 and sum(x*y for x,y in zip(u,v))/(math.hypot(*u)*math.hypot(*v))<-.95:reversals.append(d)
        endpoint=max(Point(ref.coords[0]).distance(Point(actual.coords[0])),Point(ref.coords[-1]).distance(Point(actual.coords[-1])))
        ok=not conflicts and not reversals and endpoint<=25 and .85<=actual.length/ref.length<=1.15
        final={"geometry_accepted":ok,"length_km":round(actual.length/1000,3),"endpoint_deviation_m":round(endpoint,2),"direction_counts":dict(counts),"direction_conflicts":conflicts,"sharp_reversals":reversals,"commercial_20_kmh_scenario_minutes":math.ceil(actual.length/1000/20*60)}
        geo.append(feature(rid,"full_editor_candidate",coords,geometry_accepted=ok))
        for k,node in nodes.items():
            p=Point(xy((node["lon"],node["lat"])))
            if actual.distance(p)>30:continue
            pp=stop_passages(list(actual.coords),p)
            if not pp:continue
            hit,kind=r9_stop_selection(list(actual.coords),p,pp)
            stops.append({"osm_id":k,"classification":kind,"selected_chainage_m":round(hit[2],2) if hit else None,"verified":False,"passages":[{"chainage_m":round(s,2),"distance_m":round(d,2)} for _,d,s in pp]})
        if ok:
            times=timing(session,url,profile,actual)
            final.update(timing_chunks_total=len(times),timing_chunks_accepted=sum(r["accepted"] for r in times),graphhopper_running_minutes=round(sum(r["seconds"] for r in times)/60,2) if all(r["accepted"] for r in times) else None)
    report={"route_id":rid,"source_length_m":round(ref.length,2),"prior_coverage_pct":prior["accepted_reference_pct"],"local_coverage_pct":round(local_m/ref.length*100,2),"residual_groups":len(groups),"groups_repaired":sum(c["status"]=="editor_candidate" for c in cases),"assembled_coverage_pct":round(covered/ref.length*100,2),"unresolved_reference_m":round(ref.length-covered,2),"missing_intervals":missing,"seams_over_1m":sum(s["gap_m"]>1 for s in seams),"max_seam_m":max((s["gap_m"] for s in seams),default=None),"final":final,"stop_counts":dict(Counter(r["classification"] for r in stops)),"stop_source":provenance,"frequency_verified":False,"eligible_for_gtfs":False,"cases":cases,"seams":seams,"seam_repairs":seam_repairs,"stop_candidates":stops,"timing_chunks":times,"intervals":[{k:v for k,v in r.items() if k!="coords"} for r in rows]}
    print("CALARCA_LOCAL_SUMMARY",json.dumps({k:v for k,v in report.items() if k not in ("cases","seams","seam_repairs","stop_candidates","timing_chunks","intervals")}),flush=True)
    return report,geo

def main():
    p=argparse.ArgumentParser();p.add_argument("--prior",type=Path,required=True);p.add_argument("--stops",type=Path,required=True);a=p.parse_args()
    prior=json.loads((a.prior/"report.json").read_text());features=json.loads((a.prior/"review.geojson").read_text())["features"]
    src=ROOT/"data/shapes.json";assert hashlib.sha256(src.read_bytes()).hexdigest()==prior["source_sha256"]==SOURCE_SHA
    source=json.loads(src.read_text());refs={rid:route_line(shape_coords([x for x in source if str(x["ruta"])==rid[1:]],rid)) for rid in ("R24","R25")}
    points=[ll(Point(p)) for ref in refs.values() for p in ref.coords]
    bbox=(min(p[1] for p in points)-.006,min(p[0] for p in points)-.006,max(p[1] for p in points)+.006,max(p[0] for p in points)+.006)
    raw=query_overpass('[out:json][timeout:120];way["highway"]('+','.join(f"{v:.6f}" for v in bbox)+');out geom;')
    index=road_index(raw["elements"])
    out=ROOT/"research-output/calarca-local";out.mkdir(parents=True,exist_ok=True)
    (out/"roads.json").write_text(json.dumps(raw))
    nodes,provenance=load_stop_inventory(a.stops)
    session=requests.Session();session.headers.update({"Accept":"application/json","User-Agent":"ColombiaTransit R24 R25 local reconstruction"})
    cid=os.getenv("CF_ACCESS_CLIENT_ID");secret=os.getenv("CF_ACCESS_CLIENT_SECRET")
    if cid and secret:session.headers.update({"CF-Access-Client-Id":cid,"CF-Access-Client-Secret":secret})
    url=route_url(os.environ["GRAPHHOPPER_URL"]);profile=os.getenv("GRAPHHOPPER_PROFILE","bus")
    results=[];geo=[]
    for old in prior["routes"]:
        rid=old["route_id"];r,g=audit_route(rid,refs[rid],old,features,index,session,url,profile,nodes,provenance)
        results.append(r);geo.extend(g)
        (out/"report.json").write_text(json.dumps({"source_sha256":SOURCE_SHA,"prior_run":48835149415,"routes":results},indent=2))
        (out/"review.geojson").write_text(json.dumps({"type":"FeatureCollection","features":geo}))
if __name__=="__main__":main()
