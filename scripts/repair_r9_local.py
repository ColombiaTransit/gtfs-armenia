"""R9 local remediation: preserve the pinned operator circuit, test only failed chunks.

GraphHopper alignment is a geometry hypothesis, not proof of actual operation.
Road-direction evidence is reported independently from router acceptance.
"""
import json,math,hashlib,os,argparse
from collections import Counter
from pathlib import Path
import requests
from shapely.geometry import LineString,Point
from shapely.ops import substring
from shapely.strtree import STRtree
from review_r9 import xy,ll,chunk
from repair_long_segments import SOURCE_SHA,route_url,samples
from review_network import ROOT,shape_coords
from private_overpass import query_overpass

def road_index(elements):
    roads=[];meta=[]
    for e in elements:
        t=e.get("tags",{})
        if e["type"]!="way" or t.get("highway") in ("footway","path","cycleway","steps","construction","proposed","pedestrian","platform") or not t.get("highway"):continue
        access=next((t[k] for k in ("bus","psv","motor_vehicle","vehicle","access") if k in t),"yes")
        if access in ("no","private"):continue
        cs=[xy((p["lon"],p["lat"])) for p in e.get("geometry",[]) if p and "lon" in p and "lat" in p]
        if len(cs)<2:continue
        line=LineString(cs)
        if line.length<1:continue
        one=next((t[k] for k in ("oneway:bus","oneway:psv","oneway") if k in t),None)
        if one is None and (t.get("junction")=="roundabout" or t.get("highway")=="motorway"):one="yes"
        sign=1 if one in ("yes","1","true") else -1 if one=="-1" else 0
        conditional=one in ("reversible","alternating") or any("conditional" in k or k.startswith(("busway","lanes:bus","lanes:psv")) for k in t)
        roads.append(line);meta.append({"way":e["id"],"name":t.get("name",""),"sign":sign,"conditional":conditional})
    if not roads:raise ValueError("No roads")
    return roads,meta,STRtree(roads)

def tangent(line,d,delta=5):
    a=line.interpolate(max(0,d-delta));b=line.interpolate(min(line.length,d+delta))
    x,y=b.x-a.x,b.y-a.y;n=math.hypot(x,y)
    return (x/n,y/n) if n>.1 else None

def road_direction(line,index):
    if index is None:return []
    roads,meta,tree=index;rows=[]
    for d in range(10,int(line.length),20):
        p=line.interpolate(d);v=tangent(line,d)
        if not v:continue
        candidates=[]
        for i in tree.query(p,predicate="dwithin",distance=12):
            i=int(i);road=roads[i];rv=tangent(road,road.project(p))
            if not rv:continue
            dot=v[0]*rv[0]+v[1]*rv[1]
            if abs(dot)<.85:continue
            m=meta[i];status="conditional" if m["conditional"] else "two_way_or_unknown" if not m["sign"] else "forward" if dot*m["sign"]>0 else "reverse"
            candidates.append((p.distance(road),i,status))
        candidates.sort()
        nearest=int(tree.nearest(p))
        status="off_network" if p.distance(roads[nearest])>30 else "no_aligned_match"
        i=nearest
        if candidates and candidates[0][0]<=8:
            dist,i,status=candidates[0]
            if any(x[0]<=dist+4 and x[2]!=status for x in candidates[1:]):status="ambiguous"
        rows.append({"local_m":d,"point":ll(p),"status":status,"nearest_road_m":round(p.distance(roads[nearest]),2),**meta[i]})
    return rows

def metrics(ref,cs,seconds):
    actual=LineString([xy(p) for p in cs])
    snap=max(ref.interpolate(0).distance(actual.interpolate(0)),ref.interpolate(ref.length).distance(actual.interpolate(actual.length)))
    deviation=max(max(p.distance(actual) for p in samples(ref,10)),max(p.distance(ref) for p in samples(actual,10)))
    ratio=actual.length/ref.length
    chain=[ref.project(p) for p in samples(actual,10)]
    backward=max([0]+[a-b for a,b in zip(chain,chain[1:])])
    ok=snap<=25 and deviation<=50 and .85<=ratio<=1.15 and backward<=40 and 3<=ref.length/seconds*3.6<=80
    return {"accepted":ok,"snap_m":round(snap,2),"deviation_m":round(deviation,2),"length_ratio":round(ratio,4),"backward_step_m":round(backward,2),"seconds":round(seconds,2)}

def endpoint_probe(session,url,profile,ref,mode):
    # Avoid snapping interpolated via points to the wrong carriageway on a
    # divided road. Compare a local two-endpoint path to the same reference.
    pts=[ref.interpolate(0),ref.interpolate(ref.length)]
    bearings=[tangent(ref,0,12),tangent(ref,ref.length,12)]
    payload={"profile":profile,"points":[ll(p) for p in pts],"points_encoded":False,"instructions":False,"calc_points":True}
    if mode=="directed":
        payload.update({"ch.disable":True,"headings":[math.degrees(math.atan2(*v))%360 for v in bearings],"heading_penalty":300})
    try:
        r=session.post(url,json=payload,timeout=(8,30),allow_redirects=False)
        if r.status_code!=200:return {"accepted":False,"reason":"HTTP_"+str(r.status_code)},None
        p=r.json()["paths"][0];cs=[c[:2] for c in p["points"]["coordinates"]]
        qa=metrics(ref,cs,float(p["time"])/1000)
        return qa,cs
    except (requests.RequestException,ValueError,TypeError,KeyError,IndexError,ZeroDivisionError):
        return {"accepted":False,"reason":"routing_or_response_failure"},None

def repair_interval(line,a,b,probe,depth=0):
    """Split only unresolved spans; returned leaves partition the reference."""
    ref=substring(line,a,b)
    attempts=[]
    for mode in ("directed","plain"):
        qa,cs=probe(ref,mode);attempts.append({"mode":mode,**qa})
        if qa["accepted"]:
            return [{"start_m":a,"end_m":b,"accepted":True,"mode":mode,"qa":qa,"attempts":attempts,"coords":cs}]
    if depth<3:
        mid=(a+b)/2
        return repair_interval(line,a,mid,probe,depth+1)+repair_interval(line,mid,b,probe,depth+1)
    return [{"start_m":a,"end_m":b,"accepted":False,"attempts":attempts,"coords":None}]

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--prior",type=Path,required=True)
    args=parser.parse_args()
    prior=json.loads((args.prior/"report.json").read_text())
    old_features=json.loads((args.prior/"r9-review.geojson").read_text())["features"]
    source=ROOT/"data/shapes.json"
    assert hashlib.sha256(source.read_bytes()).hexdigest()==prior["source_sha256"]==SOURCE_SHA
    assert prior["route_id"]=="R9" and prior["total_chunks"]==30 and prior["accepted_chunks"]==10
    coords=shape_coords([x for x in json.loads(source.read_text()) if str(x["ruta"])=="9"],"R9")
    line=LineString([xy(c) for c in coords]);n=30
    out=ROOT/"research-output/r9-local";out.mkdir(parents=True,exist_ok=True)
    session=requests.Session();session.headers.update({"Accept":"application/json","User-Agent":"ColombiaTransit R9 local audit"})
    cid=os.getenv("CF_ACCESS_CLIENT_ID");secret=os.getenv("CF_ACCESS_CLIENT_SECRET")
    if cid and secret:session.headers.update({"CF-Access-Client-Id":cid,"CF-Access-Client-Secret":secret})
    url=route_url(os.environ["GRAPHHOPPER_URL"]);profile=os.getenv("GRAPHHOPPER_PROFILE","bus")
    probe=lambda ref,mode:endpoint_probe(session,url,profile,ref,mode)
    features=[{"type":"Feature","properties":{"layer":"source_circuit"},"geometry":{"type":"LineString","coordinates":coords}}]
    rows=[]
    for i,old in enumerate(prior["chunks"]):
        a,b=line.length*i/n,line.length*(i+1)/n
        assert abs(a-old["start_m"])<.02 and abs(b-old["end_m"])<.02
        if old["accepted"]:
            matches=[f for f in old_features if f["properties"]["layer"]=="routed_chunk" and abs(f["properties"]["start_m"]-a)<.02]
            assert len(matches)==1
            cs=matches[0]["geometry"]["coordinates"]
            leaves=[{"start_m":a,"end_m":b,"accepted":True,"mode":"pinned_previous_result","qa":old,"coords":cs}]
        else:
            leaves=repair_interval(line,a,b,probe)
        rows.extend({"parent_chunk":i+1,**r} for r in leaves)
        print("R9_PARENT",i+1,"accepted_m",round(sum(r["end_m"]-r["start_m"] for r in leaves if r["accepted"]),1),"of",round(b-a,1),flush=True)
    unresolved=[r for r in rows if not r["accepted"]]
    roads=None;road_status="unavailable"
    if unresolved:
        bbox=(min(p[1] for p in coords)-.005,min(p[0] for p in coords)-.005,max(p[1] for p in coords)+.005,max(p[0] for p in coords)+.005)
        q='[out:json][timeout:120];way["highway"]('+','.join(f"{v:.6f}" for v in bbox)+');out geom;'
        try:
            d=query_overpass(q);roads=road_index(d["elements"]);road_status="private_overpass"
            (out/"roads.json").write_text(json.dumps(d,ensure_ascii=False))
        except (RuntimeError,ValueError,KeyError) as e:
            print("Road direction inventory unavailable:",type(e).__name__)
    for r in rows:
        a,b=r["start_m"],r["end_m"];ref=substring(line,a,b)
        cs=r.pop("coords")
        if not r["accepted"]:
            direction=road_direction(ref,roads)
            r["road_direction_counts"]=dict(Counter(x["status"] for x in direction))
            for x in direction:
                features.append({"type":"Feature","properties":{"layer":"residual_direction_sample","parent_chunk":r["parent_chunk"],"chainage_m":round(a+x["local_m"],2),**{k:v for k,v in x.items() if k!="point"}},"geometry":{"type":"Point","coordinates":x["point"]}})
        props={k:v for k,v in r.items() if k!="attempts"}
        features.append({"type":"Feature","properties":{"layer":"accepted_reference" if r["accepted"] else "unresolved_reference",**props},"geometry":{"type":"LineString","coordinates":[ll(Point(p)) for p in ref.coords]}})
        if cs:features.append({"type":"Feature","properties":{"layer":"routed_candidate",**props},"geometry":{"type":"LineString","coordinates":cs}})
    accepted_m=sum(r["end_m"]-r["start_m"] for r in rows if r["accepted"])
    report={"source_sha256":SOURCE_SHA,"prior_run":48780013710,"route_id":"R9","source_length_m":round(line.length,2),"prior_accepted_m":prior["accepted_reference_m"],"accepted_m":round(accepted_m,2),"accepted_pct":round(accepted_m/line.length*100,2),"unresolved_m":round(line.length-accepted_m,2),"unresolved_intervals":len(unresolved),"road_direction_source":road_status,"residual_direction_counts":dict(sum((Counter(r.get("road_direction_counts",{})) for r in unresolved),Counter())),"full_circuit_accepted":False,"note":"No full-route override: review routed seams, restrictions, and residuals before integration, even if all fragments pass.","intervals":rows}
    (out/"report.json").write_text(json.dumps(report,indent=2))
    (out/"review.geojson").write_text(json.dumps({"type":"FeatureCollection","features":features}))
    print("R9_LOCAL_SUMMARY",json.dumps({k:v for k,v in report.items() if k!="intervals"}))
if __name__=="__main__":main()
