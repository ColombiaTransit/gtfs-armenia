"""R9: connect residual spans to previously routed neighbors on legal carriageways.

The prior OSM snapshot and reference are pinned. A local fix requires routing,
geometry alignment, and continuity; proximity alone never selects a road.
"""
import argparse,json,math,os,hashlib
from collections import Counter
from pathlib import Path
import requests
from shapely.geometry import LineString,Point
from shapely.ops import substring
from review_r9 import xy,ll
from repair_long_segments import SOURCE_SHA,route_url,samples
from repair_r9_local import road_index,road_direction,tangent,metrics
from review_network import ROOT,shape_coords

def grouped(rows):
    groups=[]
    for i,r in enumerate(rows):
        if r["accepted"]:continue
        if not groups or groups[-1][-1]+1!=i:groups.append([])
        groups[-1].append(i)
    return groups

def legal_candidates(ref,d,index,max_distance=35):
    roads,meta,tree=index;p=ref.interpolate(d);v=tangent(ref,d,10)
    if not v:return []
    candidates=[]
    for i in tree.query(p,predicate="dwithin",distance=max_distance):
        i=int(i);road=roads[i];m=meta[i];at=road.project(p);rv=tangent(road,at,8)
        if not rv or m["conditional"]:continue
        dot=sum(a*b for a,b in zip(v,rv))
        if abs(dot)<.85 or (m["sign"] and m["sign"]*dot<.85):continue
        anchor=road.interpolate(at)
        candidates.append({"point":ll(anchor),"way":m["way"],"name":m["name"],"distance_m":round(p.distance(anchor),2),"heading":round(math.degrees(math.atan2(*v))%360,2)})
    return sorted(candidates,key=lambda x:x["distance_m"])

def route_request(session,url,profile,points,headings=None):
    p={"profile":profile,"points":points,"points_encoded":False,"instructions":False,"calc_points":True,"details":["street_name","road_class"]}
    if headings is not None:p.update({"ch.disable":True,"headings":headings,"heading_penalty":300})
    try:
        r=session.post(url,json=p,timeout=(8,40),allow_redirects=False)
        if r.status_code!=200:return None,{"reason":"HTTP_"+str(r.status_code)}
        result=r.json()["paths"][0]
        cs=[c[:2] for c in result["points"]["coordinates"]]
        return cs,{"seconds":float(result["time"])/1000,"details":result.get("details",{})}
    except (requests.RequestException,ValueError,TypeError,KeyError,IndexError):
        return None,{"reason":"routing_or_response_failure"}

def seam(a,b):return Point(xy(a)).distance(Point(xy(b)))

def evaluate(ref,cs,result,left,right,index):
    try:
        qa=metrics(ref,cs,result["seconds"])
        actual=LineString([xy(p) for p in cs])
        # Do not create straight bridges across neighboring carriageways.
        qa["left_seam_m"]=round(seam(left,cs[0]),2)
        qa["right_seam_m"]=round(seam(cs[-1],right),2)
        directions=Counter(x["status"] for x in road_direction(actual,index))
        qa["routed_direction_counts"]=dict(directions)
        qa["accepted"]=qa["accepted"] and max(qa["left_seam_m"],qa["right_seam_m"])<=5 and not directions["reverse"] and not directions["off_network"] and not directions["conditional"]
        return qa
    except (ValueError,TypeError,KeyError,ZeroDivisionError):
        return {"accepted":False,"reason":"invalid_candidate"}

def solve_group(session,url,profile,ref,left,right,index):
    headings=[]
    for s in (0,ref.length):
        v=tangent(ref,s,12)
        headings.append(math.degrees(math.atan2(*v))%360)
    via=[]
    for f in (.25,.5,.75):
        c=legal_candidates(ref,ref.length*f,index)
        via.append(c)
    # First try the exact already-routed endpoints; then add legal
    # carriageway candidates. No arbitrary new terminal or shortcut.
    attempts=[("neighbor_endpoints",[left,right],headings),
              ("neighbor_endpoints_plain",[left,right],None)]
    for rank in (0,1):
        chosen=[c[min(rank,len(c)-1)] for c in via if c]
        if chosen:
            attempts.append(("legal_vias_"+str(rank),[left]+[c["point"] for c in chosen]+[right],None))
    if via[1]:
        for c in via[1][:3]:
            attempts.append(("midpoint_way_"+str(c["way"]),[left,c["point"],right],None))
    diagnostics=[]
    for name,points,h in attempts:
        cs,result=route_request(session,url,profile,points,h)
        qa=evaluate(ref,cs,result,left,right,index) if cs else {"accepted":False,**result}
        diagnostics.append({"mode":name,**qa})
        if qa["accepted"]:
            return cs,{"accepted":True,"method":name,"qa":qa,"attempts":diagnostics,"via_candidates":via}
    return None,{"accepted":False,"attempts":diagnostics,"via_candidates":via}

def main():
    p=argparse.ArgumentParser();p.add_argument("--prior",type=Path,required=True);a=p.parse_args()
    prior=json.loads((a.prior/"report.json").read_text())
    features=json.loads((a.prior/"review.geojson").read_text())["features"]
    data=json.loads((a.prior/"roads.json").read_text())
    assert prior["source_sha256"]==SOURCE_SHA and prior["unresolved_intervals"]==26 and prior["road_direction_source"]=="private_overpass"
    src=ROOT/"data/shapes.json";assert hashlib.sha256(src.read_bytes()).hexdigest()==SOURCE_SHA
    coords=shape_coords([x for x in json.loads(src.read_text()) if str(x["ruta"])=="9"],"R9")
    ref=LineString([xy(c) for c in coords]);index=road_index(data["elements"])
    rows=prior["intervals"];paths={}
    for i,r in enumerate(rows):
        if not r["accepted"]:continue
        hits=[f for f in features if f["properties"]["layer"]=="routed_candidate" and abs(f["properties"]["start_m"]-r["start_m"])<.001]
        assert len(hits)==1
        paths[i]=hits[0]["geometry"]["coordinates"]
    session=requests.Session();session.headers.update({"Accept":"application/json","User-Agent":"ColombiaTransit R9 carriageway review"})
    cid=os.getenv("CF_ACCESS_CLIENT_ID");secret=os.getenv("CF_ACCESS_CLIENT_SECRET")
    if cid and secret:session.headers.update({"CF-Access-Client-Id":cid,"CF-Access-Client-Secret":secret})
    url=route_url(os.environ["GRAPHHOPPER_URL"]);profile=os.getenv("GRAPHHOPPER_PROFILE","bus")
    out=ROOT/"research-output/r9-carriageway";out.mkdir(parents=True,exist_ok=True)
    results=[];newpaths={};geo=[]
    for g in grouped(rows):
        i,j=g[0],g[-1];lo,hi=rows[i]["start_m"],rows[j]["end_m"]
        part=substring(ref,lo,hi)
        result={"first_interval":i,"last_interval":j,"start_m":lo,"end_m":hi,"length_m":round(hi-lo,2)}
        if i-1 not in paths or j+1 not in paths:
            cs=None;result.update(accepted=False,reason="no_two_routed_neighbors")
        else:
            cs,qa=solve_group(session,url,profile,part,paths[i-1][-1],paths[j+1][0],index)
            result.update(qa)
        results.append(result)
        if cs:newpaths[i]=(j,cs)
        geo.append({"type":"Feature","properties":{"layer":"residual_reference","accepted":result["accepted"],"start_m":lo,"end_m":hi},"geometry":{"type":"LineString","coordinates":[ll(Point(x)) for x in part.coords]}})
        if cs:geo.append({"type":"Feature","properties":{"layer":"carriageway_candidate","start_m":lo,"end_m":hi},"geometry":{"type":"LineString","coordinates":cs}})
        print("R9_CARRIAGEWAY_GROUP",json.dumps({k:v for k,v in result.items() if k not in ("attempts","via_candidates")}),flush=True)
    # Measure every seam, including seams inherited from the earlier pass.
    pieces=[];i=0
    while i<len(rows):
        if i in newpaths:
            j,cs=newpaths[i];pieces.append((rows[i]["start_m"],rows[j]["end_m"],cs));i=j+1
        elif i in paths:
            pieces.append((rows[i]["start_m"],rows[i]["end_m"],paths[i]));i+=1
        else:i+=1
    seams=[]
    for (a,b,cs),(c,d,ds) in zip(pieces,pieces[1:]):
        if abs(b-c)<.01:
            dist=seam(cs[-1],ds[0])
            seams.append({"chainage_m":round(b,2),"gap_m":round(dist,2)})
            if dist>5:geo.append({"type":"Feature","properties":{"layer":"seam_review","chainage_m":round(b,2),"gap_m":round(dist,2)},"geometry":{"type":"LineString","coordinates":[cs[-1],ds[0]]}})
    recovered=sum(r["end_m"]-r["start_m"] for r in results if r["accepted"])
    accepted=prior["accepted_m"]+recovered
    report={"route_id":"R9","source_sha256":SOURCE_SHA,"prior_run":48782309868,"prior_accepted_m":prior["accepted_m"],"new_accepted_m":round(recovered,2),"accepted_m":round(accepted,2),"accepted_pct":round(accepted/ref.length*100,2),"unresolved_m":round(ref.length-accepted,2),"groups_total":len(results),"groups_accepted":sum(r["accepted"] for r in results),"seams_over_5m":sum(s["gap_m"]>5 for s in seams),"max_seam_m":max((s["gap_m"] for s in seams),default=None),"full_circuit_accepted":False,"note":"No continuous GTFS override yet; all inherited seams and road restrictions must be checked.","groups":results,"seams":seams}
    (out/"report.json").write_text(json.dumps(report,indent=2))
    (out/"review.geojson").write_text(json.dumps({"type":"FeatureCollection","features":geo}))
    print("R9_CARRIAGEWAY_SUMMARY",json.dumps({k:v for k,v in report.items() if k not in ("groups","seams")}))
if __name__=="__main__":main()
