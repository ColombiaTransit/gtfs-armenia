"""Targeted GraphHopper repair candidates for the long source segments of R33/R35.

No source geometry is overwritten. A route is eligible for the editor override
only if every segment over 500m passes the same conservative checks.
"""
import json,math,os,hashlib
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit,urlunsplit
import requests
from shapely.geometry import LineString
from review_network import ROOT,T,shape_coords

TARGETS=("R33","R35")
THRESHOLD=500

def metric(coords):return [T.transform(*p) for p in coords]
def route_url(base):
    p=urlsplit(base)
    if p.scheme not in ("http","https") or not p.netloc or p.username or p.password:
        raise ValueError("Invalid GRAPHHOPPER_URL")
    path=p.path.rstrip("/")
    if path.endswith(("/route","/info")):path=path.rsplit("/",1)[0]
    return urlunsplit((p.scheme,p.netloc,path+"/route",p.query,""))

def samples(line,step=10):
    n=max(1,math.ceil(line.length/step))
    return [line.interpolate(line.length*i/n) for i in range(n+1)]

def assess(a,b,coords):
    ref=LineString(metric([a,b]))
    actual=LineString(metric(coords))
    ratio=actual.length/ref.length
    first=ref.interpolate(0).distance(actual.interpolate(0))
    last=ref.interpolate(ref.length).distance(actual.interpolate(actual.length))
    off=max(p.distance(ref) for p in samples(actual))
    back=max(p.distance(actual) for p in samples(ref))
    return {"accepted":max(first,last)<=20 and .95<=ratio<=1.6 and max(off,back)<=100,
            "source_m":round(ref.length,2),"routed_m":round(actual.length,2),
            "length_ratio":round(ratio,4),"start_snap_m":round(first,2),
            "end_snap_m":round(last,2),"max_deviation_m":round(max(off,back),2)}

def heading(a,b):
    x,y=metric([a,b]);return math.degrees(math.atan2(y[0]-x[0],y[1]-x[1]))%360

def probe(session,url,coords,i,profile):
    a,b=coords[i],coords[i+1]
    # Adjacent source segments give direction context; do not constrain
    # intermediate points to a straight chord across an unmapped bend.
    pre=coords[max(0,i-1)];post=coords[min(len(coords)-1,i+2)]
    payload={"profile":profile,"points":[a,b],"points_encoded":False,"instructions":False,"calc_points":True,
             "ch.disable":True,"headings":[heading(pre,a) if pre!=a else heading(a,b),heading(b,post) if post!=b else heading(a,b)]}
    try:
        r=session.post(url,json=payload,timeout=(10,60),allow_redirects=False)
        if r.status_code!=200:return None,{"accepted":False,"reason":"HTTP_"+str(r.status_code)}
        p=r.json()["paths"][0]
        routed=[tuple(c[:2]) for c in p["points"]["coordinates"]]
        if len(routed)<2:return None,{"accepted":False,"reason":"empty_geometry"}
        qa=assess(a,b,routed)
        qa["drive_seconds"]=round(float(p["time"])/1000,1)
        if not qa["accepted"]:return None,qa
        # Keep original source endpoints, including exact adjoining segments.
        out=[a]
        for c in routed+[b]:
            if c!=out[-1]:out.append(c)
        return out,qa
    except (requests.RequestException,ValueError,TypeError,KeyError,IndexError):
        return None,{"accepted":False,"reason":"routing_or_response_failure"}

def main():
    rawfile=ROOT/"data/shapes.json"
    raw=defaultdict(list)
    for x in json.loads(rawfile.read_text()):raw[x["ruta"]].append(x)
    out=ROOT/"research-output/targeted-repairs";out.mkdir(parents=True,exist_ok=True)
    session=requests.Session()
    session.headers.update({"Accept":"application/json","User-Agent":"ColombiaTransit Armenia targeted geometry review"})
    cid=os.getenv("CF_ACCESS_CLIENT_ID");secret=os.getenv("CF_ACCESS_CLIENT_SECRET")
    if cid and secret:session.headers.update({"CF-Access-Client-Id":cid,"CF-Access-Client-Secret":secret})
    url=route_url(os.environ.get("GRAPHHOPPER_URL",""))
    profile=os.environ.get("GRAPHHOPPER_PROFILE","bus")
    report={"source_sha256":hashlib.sha256(rawfile.read_bytes()).hexdigest(),"status":"editor_candidates_only","routes":[]}
    features=[]
    for rid in TARGETS:
        coords=shape_coords(raw[rid[1:]],rid)
        if len(coords)<2:raise ValueError("Missing source shape "+rid)
        xy=metric(coords);long=[i for i,(a,b) in enumerate(zip(xy,xy[1:])) if math.dist(a,b)>THRESHOLD]
        new=[coords[0]];rows=[]
        for i in range(len(coords)-1):
            if i in long:
                replacement,qa=probe(session,url,coords,i,profile)
                rows.append({"segment_index":i,**qa})
                if replacement:
                    new.extend(replacement[1:])
                    features.append({"type":"Feature","properties":{"route_id":rid,"segment_index":i,"layer":"accepted_segment_candidate"},"geometry":{"type":"LineString","coordinates":replacement}})
                    continue
            new.append(coords[i+1])
        accepted=bool(long) and all(x["accepted"] for x in rows)
        report["routes"].append({"route_id":rid,"accepted":accepted,"source_length_m":round(LineString(xy).length,2),
             "candidate_length_m":round(LineString(metric(new)).length,2),"segments":rows})
        features.append({"type":"Feature","properties":{"route_id":rid,"layer":"source_shape"},"geometry":{"type":"LineString","coordinates":coords}})
        if accepted:features.append({"type":"Feature","properties":{"route_id":rid,"layer":"editor_override_candidate"},"geometry":{"type":"LineString","coordinates":new}})
    (out/"report.json").write_text(json.dumps(report,indent=2))
    (out/"repairs.geojson").write_text(json.dumps({"type":"FeatureCollection","features":features}))
    print("TARGETED_REPAIR",json.dumps(report))
if __name__=="__main__":main()
