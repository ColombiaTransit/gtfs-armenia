"""R9: explicit case register, pinned evidence and local reconstructions.

Cases are identified by the original interval indices, not by a generic
network-wide tolerance. Export candidates for editor review, not production
GTFS. The official detour is a separate alternative to the archived circuit.
"""
import argparse,json,math,hashlib,os
from collections import Counter
from pathlib import Path
import requests
from shapely.geometry import LineString,Point
from shapely.ops import substring
from review_r9 import xy,ll
from repair_long_segments import SOURCE_SHA,route_url,samples
from repair_r9_local import road_index,road_direction,tangent
from repair_r9_carriageway import route_request,legal_candidates,seam
from review_network import ROOT,shape_coords

# First interval index, case-specific context (m), rationale, local maximum
# geometric deviation. The extra allowance is explicitly limited to these
# sparse/incorrect original paths and requires corroborating road alignment.
CASES={
 2:(180,"Glorieta Carlos Londoño / airport approach: wrong carriageway",60),
 8:(200,"Avenida El Edén: lateral displacement from divided road",85),
 18:(180,"Glorieta Nicolás Macías / Avenida Montecarlo: reverse carriageway",70),
 23:(200,"Glorieta Augusto Ramírez Gaviria: short chord and ring mismatch",60),
 27:(180,"Carrera 19A / 20A: wrong-way urban streets",80),
 31:(0,"Calle 5 Norte east-to-west: conflict with published outbound detour",50),
 33:(0,"Calle 5 Norte / Carrera 19: same detour conflict",50),
 47:(180,"Glorieta Pedro Alcántara Herrán / Avenida Las Palmas",55),
 51:(200,"Calle 23 / Carrera 20 / Carrera 19A: wrong-way streets",80),
 59:(180,"Calle 30 / Carrera 31: reverse carriageway and junction",55),
 61:(200,"Glorieta Nicolás Macías / Avenida Montecarlo return",60),
 70:(200,"Avenida El Edén return: original trace uses opposite carriageway",70),
 77:(220,"Glorieta Carlos Londoño return: wrong direction around ring",60),
 83:(200,"Airport terminal: separate actual end, not forced circular join",50),
}

def bearing(line,d):
    v=tangent(line,d,12)
    return math.degrees(math.atan2(*v))%360 if v else 0

def compare(ref,actual):
    return max(max(p.distance(actual) for p in samples(ref,10)),max(p.distance(ref) for p in samples(actual,10)))

def validate(ref,cs,left,right,index,max_dev,seconds):
    line=LineString([xy(p) for p in cs])
    counts=Counter(x["status"] for x in road_direction(line,index))
    matched=counts["forward"]+counts["two_way_or_unknown"]
    total=sum(counts.values())
    qa={"deviation_m":round(compare(ref,line),2),"length_ratio":round(line.length/ref.length,4),
        "left_seam_m":round(seam(left,cs[0]),2),"right_seam_m":round(seam(right,cs[-1]),2),
        "road_counts":dict(counts),"aligned_pct":round(100*matched/max(1,total),1),
        "seconds":round(seconds,2)}
    chain=[ref.project(p) for p in samples(line,10)]
    qa["backward_step_m"]=round(max([0]+[a-b for a,b in zip(chain,chain[1:])]),2)
    qa["accepted"]=qa["deviation_m"]<=max_dev and .85<=qa["length_ratio"]<=1.15 and max(qa["left_seam_m"],qa["right_seam_m"])<=5 and qa["backward_step_m"]<=40 and 3<=ref.length/seconds*3.6<=80 and qa["aligned_pct"]>=80 and not any(counts[k] for k in ("reverse","off_network","conditional"))
    return qa,line

def cut_anchor(ref,path,pos):
    p=ref.interpolate(pos);line=LineString([xy(x) for x in path])
    q=line.interpolate(line.project(p))
    if p.distance(q)>25:raise ValueError("context anchor too distant")
    return ll(q)

def node_crossings(elements,name1,name2):
    def nodes_for(name):
        return {n:(p["lon"],p["lat"]) for e in elements if e.get("type")=="way" and e.get("tags",{}).get("name","").casefold()==name.casefold() for n,p in zip(e.get("nodes",[]),e.get("geometry",[]))}
    a,b=nodes_for(name1),nodes_for(name2)
    return [a[k] for k in a.keys()&b.keys()]

def official_alternative(session,url,profile,ref,paths,rows,elements,index):
    # The published August outbound itinerary uses C14 -> C10N -> C19.
    # October Decree 330 changes C5N traffic but does not publish a new R9
    # itinerary. Keep this as a separate source-based alternative.
    left=paths[30][-1]
    c14=node_crossings(elements,"Carrera 14","Calle 10 Norte")
    c19=node_crossings(elements,"Carrera 19","Calle 10 Norte")
    if not c14 or not c19:return {"status":"unresolved","reason":"official_intersections_not_found"},None
    first=min(c14,key=lambda x:seam(left,x))
    after=LineString([xy(p) for p in paths[35]])
    second=min(c19,key=lambda x:after.distance(Point(xy(x))))
    p=Point(xy(second));pos=after.project(p)
    # Rejoin Carrera 19 after the official intersection when feasible.
    if p.distance(after)>40 or pos+70>after.length:
        return {"status":"unresolved","reason":"rejoin_outside_neighbor","official_anchors":[first,second]},None
    right=ll(after.interpolate(pos+70))
    cs,r=route_request(session,url,profile,[left,list(first),list(second),right],None)
    if not cs:return {"status":"unresolved","official_anchors":[first,second],**r},None
    line=LineString([xy(p) for p in cs])
    counts=Counter(x["status"] for x in road_direction(line,index))
    names=sorted({str(v) for x in r.get("details",{}).get("street_name",[]) for v in x[2:] if v})
    via=[line.project(Point(xy(q))) for q in (first,second)]
    offsets=[line.distance(Point(xy(q))) for q in (first,second)]
    ok=max(offsets)<=25 and via[0]<via[1] and max(seam(left,cs[0]),seam(right,cs[-1]))<=5 and not any(counts[k] for k in ("reverse","off_network","conditional")) and "Calle 10 Norte" in names
    return {"status":"official_detour_candidate" if ok else "unresolved","official_anchors":[first,second],"street_names":names,"length_m":round(line.length,2),"road_counts":dict(counts),"anchor_offsets_m":[round(x,2) for x in offsets],"left_seam_m":round(seam(left,cs[0]),2),"right_seam_m":round(seam(right,cs[-1]),2),"note":"Alternative geometry only; no contemporary confirmation of R9 operation."},cs

def main():
    p=argparse.ArgumentParser();p.add_argument("--local",type=Path,required=True);p.add_argument("--prior",type=Path,required=True);a=p.parse_args()
    prior=json.loads((a.prior/"report.json").read_text())
    local=json.loads((a.local/"report.json").read_text())
    features=json.loads((a.local/"review.geojson").read_text())["features"]
    newer=json.loads((a.prior/"review.geojson").read_text())["features"]
    roads=json.loads((a.local/"roads.json").read_text())
    src=ROOT/"data/shapes.json";assert hashlib.sha256(src.read_bytes()).hexdigest()==prior["source_sha256"]==local["source_sha256"]==SOURCE_SHA
    assert {g["first_interval"] for g in prior["groups"] if not g["accepted"]}==set(CASES)
    rows=local["intervals"];coords=shape_coords([x for x in json.loads(src.read_text()) if str(x["ruta"])=="9"],"R9");ref=LineString([xy(p) for p in coords]);index=road_index(roads["elements"])
    paths={}
    for i,r in enumerate(rows):
        if r["accepted"]:
            hits=[f for f in features if f["properties"]["layer"]=="routed_candidate" and abs(f["properties"]["start_m"]-r["start_m"])<.001]
            assert len(hits)==1;paths[i]=hits[0]["geometry"]["coordinates"]
    session=requests.Session();session.headers.update({"Accept":"application/json","User-Agent":"ColombiaTransit R9 individual case review"})
    cid=os.getenv("CF_ACCESS_CLIENT_ID");secret=os.getenv("CF_ACCESS_CLIENT_SECRET")
    if cid and secret:session.headers.update({"CF-Access-Client-Id":cid,"CF-Access-Client-Secret":secret})
    url=route_url(os.environ["GRAPHHOPPER_URL"]);profile=os.getenv("GRAPHHOPPER_PROFILE","bus")
    out=ROOT/"research-output/r9-individual";out.mkdir(parents=True,exist_ok=True)
    results=[];geo=[];detour=None
    for g in prior["groups"]:
        if g["accepted"]:continue
        i,j=g["first_interval"],g["last_interval"];lo,hi=g["start_m"],g["end_m"]
        margin,note,max_dev=CASES[i]
        row={"case":i,"start_m":round(lo,2),"end_m":round(hi,2),"length_m":round(hi-lo,2),"description":note,"max_deviation_case_m":max_dev,"status":"unresolved"}
        if i in (31,33):
            if detour is None:
                detour,cs=official_alternative(session,url,profile,ref,paths,rows,roads["elements"],index)
                if cs:geo.append({"type":"Feature","properties":{"layer":"published_detour_alternative",**detour},"geometry":{"type":"LineString","coordinates":cs}})
            row.update(status=detour["status"],official_detour=detour)
        else:
            # Extend inside the preceding/following accepted interval only.
            # The terminal is evaluated against the actual source endpoint;
            # never connect it to the departure point by an invented segment.
            start=max(rows[i-1]["start_m"],lo-margin)
            end=min(rows[j+1]["end_m"],hi+margin) if j+1 in paths else ref.length
            try:
                left=cut_anchor(ref,paths[i-1],start)
                right=cut_anchor(ref,paths[j+1],end) if j+1 in paths else coords[-1]
                part=substring(ref,start,end)
                proposals=[]
                for mode in ("directed","plain","legal_vias"):
                    points=[left,right];heads=[bearing(part,0),bearing(part,part.length)] if mode=="directed" else None
                    if mode=="legal_vias":
                        candidates=legal_candidates(ref,(lo+hi)/2,index,35)
                        if not candidates:continue
                        points=[left,candidates[0]["point"],right]
                    cs,r=route_request(session,url,profile,points,heads)
                    if cs:
                        qa,line=validate(part,cs,left,right,index,max_dev,r["seconds"])
                        proposals.append((mode,qa,cs,line))
                    else:proposals.append((mode,{"accepted":False,**r},None,None))
                row["attempts"]=[{"mode":m,**qa} for m,qa,_,_ in proposals]
                for mode,qa,cs,line in proposals:
                    if not qa["accepted"]:continue
                    other=[(m,compare(line,l)) for m,q,c,l in proposals if m!=mode and l is not None and q["accepted"]]
                    # If outside the former 50m limit, require a second
                    # agreeing route within 10m and strong road matching.
                    if qa["deviation_m"]>50 and (qa["aligned_pct"]<90 or not any(d<=10 for _,d in other)):continue
                    row.update(status="editor_candidate",context_start_m=round(start,2),context_end_m=round(end,2),method=mode,qa=qa,agreement_m=[round(d,2) for _,d in other])
                    geo.append({"type":"Feature","properties":{"layer":"case_candidate",**{k:v for k,v in row.items() if k!="attempts"}},"geometry":{"type":"LineString","coordinates":cs}})
                    break
            except (ValueError,TypeError,KeyError,ZeroDivisionError) as e:
                row["reason"]=type(e).__name__
        results.append(row)
        geo.append({"type":"Feature","properties":{"layer":"case_reference",**{k:v for k,v in row.items() if k not in ("attempts","official_detour")}},"geometry":{"type":"LineString","coordinates":[ll(Point(x)) for x in substring(ref,lo,hi).coords]}})
        print("R9_CASE",json.dumps({k:v for k,v in row.items() if k!="attempts"}),flush=True)
    # Independently review inherited seam at 26.7995 km.
    s=26799.5
    i=next(i for i,r in enumerate(rows) if abs(r["end_m"]-s)<.02)
    a0=max(rows[i]["start_m"],s-100);b0=min(rows[i+1]["end_m"],s+100)
    seam_report={"chainage_m":s,"prior_gap_m":12.57,"status":"unresolved"}
    try:
        left=cut_anchor(ref,paths[i],a0);right=cut_anchor(ref,paths[i+1],b0)
        cs,r=route_request(session,url,profile,[left,right],None)
        if cs:
            qa,_=validate(substring(ref,a0,b0),cs,left,right,index,50,r["seconds"])
            seam_report.update(qa=qa,status="editor_candidate" if qa["accepted"] else "unresolved")
            if qa["accepted"]:geo.append({"type":"Feature","properties":{"layer":"seam_candidate",**seam_report},"geometry":{"type":"LineString","coordinates":cs}})
    except (ValueError,KeyError,TypeError,ZeroDivisionError) as e:seam_report["reason"]=type(e).__name__
    report={"route_id":"R9","source_sha256":SOURCE_SHA,"prior_run":48788768412,"case_count":len(results),"case_status_counts":dict(Counter(r["status"] for r in results)),"candidate_reference_m":round(sum(r["length_m"] for r in results if r["status"]=="editor_candidate"),2),"seam":seam_report,"full_circuit_accepted":False,"note":"Local candidates may overlap context windows; no stitched geometry or GTFS override, and official detour alternatives remain separate.","cases":results}
    (out/"report.json").write_text(json.dumps(report,indent=2))
    (out/"review.geojson").write_text(json.dumps({"type":"FeatureCollection","features":geo}))
    print("R9_CASE_SUMMARY",json.dumps({k:v for k,v in report.items() if k!="cases"}))
if __name__=="__main__":main()
