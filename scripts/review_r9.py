"""R9: review archived BASA circuit against bus routing, never shorten to historical length."""
import json,math,hashlib,os
from collections import Counter
from pathlib import Path
import requests
from shapely.geometry import LineString,Point
from shapely.ops import substring
from shapely.strtree import STRtree
from pyproj import Transformer
from review_network import ROOT,T,shape_coords,stop_passages,load_stop_inventory
from repair_long_segments import route_url,samples,SOURCE_SHA
INV=Transformer.from_crs(32618,4326,always_xy=True)

def xy(c):return T.transform(*c)
def ll(p):return list(INV.transform(p.x,p.y))

def seam_returns(line,coords):
    """Interior visits to source start, clustered along the circuit."""
    p=Point(xy(coords[0]));positions=[];along=0
    for a,b in zip(coords,coords[1:]):
        s=LineString([xy(a),xy(b)])
        if s.distance(p)<=50 and 1000<along+s.project(p)<line.length-1000:
            positions.append(along+s.project(p))
        along+=s.length
    groups=[]
    for v in positions:
        if not groups or v-groups[-1][-1]>150:groups.append([])
        groups[-1].append(v)
    return [round(sum(g)/len(g),1) for g in groups]

def repeated_corridors(line):
    """Length samples with another distant chainage, distinguish reverse and same direction."""
    segs=[];chain=[0.]
    for a,b in zip(line.coords,list(line.coords)[1:]):
        s=LineString([a,b]);segs.append(s);chain.append(chain[-1]+s.length)
    tree=STRtree(segs);counts=Counter();n=0
    for d in range(25,int(line.length),50):
        p=line.interpolate(d);a=line.interpolate(d-10);b=line.interpolate(d+10)
        v=(b.x-a.x,b.y-a.y);norm=math.hypot(*v)
        if norm<1:continue
        n+=1;kinds=set()
        for i in tree.query(p,predicate="dwithin",distance=12):
            i=int(i);s=segs[i];pos=chain[i]+s.project(p)
            if abs(pos-d)<500:continue
            u,w=s.coords;dot=(v[0]*(w[0]-u[0])+v[1]*(w[1]-u[1]))/(norm*s.length)
            if dot>.9:kinds.add("same_direction")
            if dot<-.9:kinds.add("opposite_direction")
        for k in kinds:counts[k]+=1
    return {"samples":n,**{k:round(counts[k]/max(n,1)*100,1) for k in ("same_direction","opposite_direction")}}

def chunk(session,url,profile,ref):
    points=samples(ref,100)
    headings=[]
    for i,p in enumerate(points):
        a=points[max(0,i-1)];b=points[min(len(points)-1,i+1)]
        headings.append(math.degrees(math.atan2(b.x-a.x,b.y-a.y))%360)
    payload={"profile":profile,"points":[ll(p) for p in points],"points_encoded":False,"instructions":False,"calc_points":True,"ch.disable":True,"pass_through":True,"headings":headings}
    try:
        r=session.post(url,json=payload,timeout=(10,60),allow_redirects=False)
        if r.status_code!=200:return {"accepted":False,"reason":"HTTP_"+str(r.status_code)},None
        p=r.json()["paths"][0]
        cs=[c[:2] for c in p["points"]["coordinates"]]
        actual=LineString([xy(c) for c in cs])
        snap=max(ref.interpolate(0).distance(actual.interpolate(0)),ref.interpolate(ref.length).distance(actual.interpolate(actual.length)))
        deviation=max(max(p.distance(actual) for p in samples(ref,20)),max(p.distance(ref) for p in samples(actual,20)))
        ratio=actual.length/ref.length;sec=float(p["time"])/1000
        # Order check: nearest projections must not reverse materially.
        along=[ref.project(p) for p in samples(actual,20)]
        backward=max((a-b for a,b in zip(along,along[1:])),default=0)
        ok=snap<=25 and deviation<=50 and .85<=ratio<=1.15 and backward<=40 and 3<=ref.length/sec*3.6<=80
        return {"accepted":ok,"snap_m":round(snap,2),"deviation_m":round(deviation,2),"length_ratio":round(ratio,4),"backward_step_m":round(backward,2),"seconds":round(sec,2)},cs
    except (requests.RequestException,ValueError,TypeError,KeyError,IndexError,ZeroDivisionError):
        return {"accepted":False,"reason":"routing_or_response_failure"},None

def main():
    source=ROOT/"data/shapes.json"
    assert hashlib.sha256(source.read_bytes()).hexdigest()==SOURCE_SHA
    rows=[x for x in json.loads(source.read_text()) if str(x["ruta"])=="9"]
    coords=shape_coords(rows,"R9");line=LineString([xy(c) for c in coords])
    out=ROOT/"research-output/r9";out.mkdir(parents=True,exist_ok=True)
    report={"source_sha256":SOURCE_SHA,"route_id":"R9","source_length_m":round(line.length,2),"historical_km":32,"historical_cycle_min":96,"historical_fleet":8,"historical_headway_min":12,"historical_speed_kmh":20,"seam_m":round(Point(line.coords[0]).distance(Point(line.coords[-1])),2),"interior_start_returns_m":seam_returns(line,coords),"repeated_corridors":repeated_corridors(line),"source_start":coords[0],"source_end":coords[-1],"northmost":max(coords,key=lambda p:p[1]),"southmost":min(coords,key=lambda p:p[1]),"sampled_circuit":[{"km":round(d/1000,1),"point":ll(line.interpolate(d))} for d in range(0,int(line.length),2500)],"chunks":[]}
    features=[{"type":"Feature","properties":{"layer":"source_circuit"},"geometry":{"type":"LineString","coordinates":coords}}]
    session=requests.Session();session.headers.update({"Accept":"application/json","User-Agent":"ColombiaTransit R9 bus audit"})
    cid=os.getenv("CF_ACCESS_CLIENT_ID");secret=os.getenv("CF_ACCESS_CLIENT_SECRET")
    if cid and secret:session.headers.update({"CF-Access-Client-Id":cid,"CF-Access-Client-Secret":secret})
    url=route_url(os.environ["GRAPHHOPPER_URL"]);profile=os.getenv("GRAPHHOPPER_PROFILE","bus")
    n=math.ceil(line.length/1500)
    for i in range(n):
        a,b=line.length*i/n,line.length*(i+1)/n
        ref=substring(line,a,b);qa,cs=chunk(session,url,profile,ref)
        row={"start_m":round(a,2),"end_m":round(b,2),**qa}
        report["chunks"].append(row)
        features.append({"type":"Feature","properties":{"layer":"reference_chunk",**row},"geometry":{"type":"LineString","coordinates":[ll(Point(p)) for p in ref.coords]}})
        if cs:features.append({"type":"Feature","properties":{"layer":"routed_chunk",**row},"geometry":{"type":"LineString","coordinates":cs}})
    accepted=[r for r in report["chunks"] if r["accepted"]]
    report["accepted_chunks"]=len(accepted);report["total_chunks"]=n
    report["accepted_reference_m"]=round(sum(r["end_m"]-r["start_m"] for r in accepted),2)
    report["graphhopper_running_minutes"]=round(sum(r["seconds"] for r in accepted)/60,2) if len(accepted)==n else None
    report["historical_speed_scenario_cycle_minutes"]=math.ceil(line.length/1000/20*60)
    report["fleet_needed_at_12_min"]=math.ceil(report["historical_speed_scenario_cycle_minutes"]/12)
    report["headway_if_8_vehicles"]=math.ceil(report["historical_speed_scenario_cycle_minutes"]/8)
    report["status"]="research_only_no_current_schedule_verified"
    (out/"report.json").write_text(json.dumps(report,indent=2))
    (out/"r9-review.geojson").write_text(json.dumps({"type":"FeatureCollection","features":features}))
    print("R9_REVIEW",json.dumps(report))
if __name__=="__main__":main()
