"""Finish six explicitly identified R9 cases, then assemble an editor candidate.

Use pinned local, carriageway and individual-case artifacts. The published
Calle 10 Norte diversion is a separately labelled route alternative. Do not
silently publish it as the current operator route.
"""
import argparse,json,math,hashlib,os
from collections import Counter
from pathlib import Path
import requests
from shapely.geometry import LineString,Point
from shapely.ops import substring
from review_r9 import xy,ll
from repair_long_segments import SOURCE_SHA,route_url,samples
from repair_r9_local import road_index,road_direction
from repair_r9_carriageway import route_request,seam
from review_r9_cases import validate,compare,bearing,cut_anchor,node_crossings
from review_network import ROOT,shape_coords

def load(folder,name):return json.loads((folder/name).read_text())
def line(cs):return LineString([xy(p) for p in cs])
def coordinates(g):return [ll(Point(p)) for p in g.coords]

def feature(layer,cs,**kw):
    return {"type":"Feature","properties":{"layer":layer,**kw},"geometry":{"type":"LineString","coordinates":cs}}

def routed_pieces(rows,features,carriage):
    pieces=[]
    for r in rows:
        if not r["accepted"]:continue
        hits=[f for f in features if f["properties"]["layer"]=="routed_candidate" and abs(f["properties"]["start_m"]-r["start_m"])<.001]
        assert len(hits)==1
        pieces.append((r["start_m"],r["end_m"],hits[0]["geometry"]["coordinates"]))
    for f in carriage:
        p=f["properties"]
        if p["layer"]=="carriageway_candidate":
            pieces.append((p["start_m"],p["end_m"],f["geometry"]["coordinates"]))
    return sorted(pieces,key=lambda p:p[0])

def anchor(ref,pieces,pos):
    for a,b,cs in pieces:
        if a-.01<=pos<=b+.01:
            return cut_anchor(ref,cs,min(b,max(a,pos)))
    raise ValueError("No approved context at chainage "+str(pos))

def try_local(session,url,profile,ref,pieces,index,case,lo,hi,windows,max_dev,terminal=False):
    diagnostics=[]
    for left_m,right_m in windows:
        try:
            left=anchor(ref,pieces,left_m)
            right=ll(ref.interpolate(ref.length)) if terminal else anchor(ref,pieces,right_m)
        except ValueError as e:
            diagnostics.append({"window":[left_m,right_m],"reason":str(e)});continue
        part=substring(ref,left_m,right_m)
        attempts=[]
        for mode in ("directed","plain"):
            heads=[bearing(part,0),bearing(part,part.length)] if mode=="directed" else None
            cs,r=route_request(session,url,profile,[left,right],heads)
            if cs:
                qa,actual=validate(part,cs,left,right,index,max_dev,r["seconds"])
                attempts.append((mode,qa,cs,actual,r))
            else:attempts.append((mode,{"accepted":False,**r},None,None,r))
        diagnostics.append({"window":[left_m,right_m],"attempts":[{"mode":m,**qa} for m,qa,*_ in attempts]})
        for mode,qa,cs,actual,r in attempts:
            if not qa["accepted"]:continue
            agreement=[compare(actual,g) for other,q,_,g,_ in attempts if other!=mode and q["accepted"] and g is not None]
            if qa["deviation_m"]>50 and (qa["aligned_pct"]<90 or not any(d<=10 for d in agreement)):continue
            return {"case":case,"status":"editor_candidate","start_m":left_m,"end_m":right_m,"qa":qa,"agreement_m":[round(d,2) for d in agreement],"road_details":r.get("details",{}),"attempts":diagnostics},cs
    return {"case":case,"status":"unresolved","attempts":diagnostics},None

def named_overlap(cs,result,name):
    g=line(cs);ds=[0.]
    for a,b in zip(g.coords,list(g.coords)[1:]):ds.append(ds[-1]+math.dist(a,b))
    return sum(ds[hi]-ds[lo] for lo,hi,n in result.get("details",{}).get("street_name",[]) if n==name)

def official_detour(session,url,profile,ref,pieces,elements,index):
    # Carrera 19 is mapped as Avenida 19 de Enero at Calle 10 Norte.
    # Shared OSM nodes are real junctions, not geometric-only crossings.
    c14=node_crossings(elements,"Carrera 14","Calle 10 Norte")
    c19=node_crossings(elements,"Avenida 19 de Enero","Calle 10 Norte")
    a,b=19100.,20600.
    left=anchor(ref,pieces,a);right=anchor(ref,pieces,b)
    attempts=[]
    for x in sorted(c14):
        for y in sorted(c19):
            cs,r=route_request(session,url,profile,[left,list(x),list(y),right],None)
            if not cs:attempts.append(r);continue
            g=line(cs);q=[Point(xy(p)) for p in (x,y)]
            offsets=[g.distance(p) for p in q];pos=[g.project(p) for p in q]
            counts=Counter(p["status"] for p in road_direction(g,index))
            match=counts["forward"]+counts["two_way_or_unknown"]
            street_m=named_overlap(cs,r,"Calle 10 Norte")
            qa={"anchors":[x,y],"anchor_offsets_m":[round(d,2) for d in offsets],"left_seam_m":round(seam(left,cs[0]),2),"right_seam_m":round(seam(cs[-1],right),2),"street_m":round(street_m,2),"length_m":round(g.length,2),"road_counts":dict(counts),"road_details":r.get("details",{})}
            ok=max(offsets)<=25 and pos[0]<pos[1] and max(qa["left_seam_m"],qa["right_seam_m"])<=5 and .8<=street_m/q[0].distance(q[1])<=1.3 and .8<=g.length/(b-a)<=1.6 and match/max(1,sum(counts.values()))>=.9 and not any(counts[k] for k in ("reverse","off_network","conditional"))
            attempts.append({**qa,"accepted":ok})
            if ok:return {"case":"31+33","status":"official_detour_candidate","start_m":a,"end_m":b,"qa":qa,"attempts":attempts,"note":"August itinerary; current operation unverified."},cs
    return {"case":"31+33","status":"unresolved","attempts":attempts,"junction_counts":[len(c14),len(c19)]},None

def assemble(ref,base,patches):
    """Cut all pieces at exact source chainages. Reject overlaps and gaps.

    Project only within each local routed piece, not on the full retraced
    circuit. No invented straight connector over a seam.
    """
    patches=sorted(patches,key=lambda p:p[0])
    if any(b>c+.02 for (_,b,_),(c,_,_) in zip(patches,patches[1:])):
        raise ValueError("Overlapping patch windows")
    cuts=sorted(set([0.,ref.length]+[v for a,b,_ in base+patches for v in (a,b)]))
    # Coalesce rounded chainage differences from persisted reports.
    boundaries=[]
    for v in cuts:
        if boundaries and v-boundaries[-1]<=.02:continue
        boundaries.append(v)
    def selected(a,b):
        for seq in (patches,base):
            for x,y,cs in seq:
                if x<=a+.02 and y>=b-.02:return x,y,cs
        return None
    segments=[];missing=[]
    for a,b in zip(boundaries,boundaries[1:]):
        p=selected(a,b)
        if p is None:missing.append([round(a,2),round(b,2)]);continue
        x,y,cs=p;g=line(cs)
        # Exact boundary of replacement uses its actual endpoint. Inside a
        # replacement, monotonic proportional chainage is used solely to
        # partition that same already-routed geometry at bookkeeping cuts.
        if any(p is q for q in patches):
            lo=g.length*max(0,(a-x)/(y-x));hi=g.length*min(1,(b-x)/(y-x))
        else:
            lo=0 if abs(a-x)<.02 else g.project(ref.interpolate(a))
            hi=g.length if abs(b-y)<.02 else g.project(ref.interpolate(b))
        if hi<=lo:missing.append([round(a,2),round(b,2)]);continue
        segments.append((a,b,coordinates(substring(g,lo,hi))))
    seams=[]
    for (a,b,cs),(c,d,ds) in zip(segments,segments[1:]):
        if abs(b-c)<=.02:seams.append({"chainage_m":round(b,2),"gap_m":round(seam(cs[-1],ds[0]),2)})
    return segments,missing,seams

def main():
    p=argparse.ArgumentParser()
    for arg in ("local","carriage","individual"):p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args()
    local=load(a.local,"report.json");car=load(a.carriage,"report.json");ind=load(a.individual,"report.json")
    src=ROOT/"data/shapes.json"
    assert hashlib.sha256(src.read_bytes()).hexdigest()==local["source_sha256"]==car["source_sha256"]==ind["source_sha256"]==SOURCE_SHA
    assert {c["case"] for c in ind["cases"] if c["status"]=="unresolved"}=={23,27,31,33,59,83}
    ref=line(shape_coords([x for x in json.loads(src.read_text()) if str(x["ruta"])=="9"],"R9"))
    elements=load(a.local,"roads.json")["elements"];index=road_index(elements)
    base=routed_pieces(local["intervals"],load(a.local,"review.geojson")["features"],load(a.carriage,"review.geojson")["features"])
    old=load(a.individual,"review.geojson")["features"]
    patches=[]
    for f in old:
        prop=f["properties"]
        if prop["layer"]=="case_candidate":patches.append((prop["context_start_m"],prop["context_end_m"],f["geometry"]["coordinates"]))
        elif prop["layer"]=="seam_candidate":patches.append((26699.5,26899.5,f["geometry"]["coordinates"]))
    assert len(patches)==9
    session=requests.Session();session.headers.update({"Accept":"application/json","User-Agent":"ColombiaTransit R9 final residual review"})
    cid=os.getenv("CF_ACCESS_CLIENT_ID");secret=os.getenv("CF_ACCESS_CLIENT_SECRET")
    if cid and secret:session.headers.update({"CF-Access-Client-Id":cid,"CF-Access-Client-Secret":secret})
    url=route_url(os.environ["GRAPHHOPPER_URL"]);profile=os.getenv("GRAPHHOPPER_PROFILE","bus")
    # Explicit context expansions for the three near-boundary ratios and
    # the terminal loop. Windows stop before neighboring corrections.
    specs={23:([(12800,13850),(12600,14000)],60),
           27:([(15450,16450),(15200,16700)],80),
           59:([(30700,31750),(30400,32000)],55),
           83:([(43950,ref.length),(43650,ref.length)],70)}
    results=[];geo=[];new=[]
    for case,(windows,max_dev) in specs.items():
        row,cs=try_local(session,url,profile,ref,base,index,case,0,0,windows,max_dev,case==83)
        results.append(row)
        if cs:
            new.append((row["start_m"],row["end_m"],cs))
            geo.append(feature("case_candidate",cs,case=case,**{k:v for k,v in row.items() if k not in ("case","attempts")}))
        print("R9_FINAL_CASE",json.dumps({k:v for k,v in row.items() if k!="attempts"}),flush=True)
    detour,cs=official_detour(session,url,profile,ref,base,elements,index)
    results.append(detour)
    if cs:
        new.append((detour["start_m"],detour["end_m"],cs))
        geo.append(feature("official_detour_candidate",cs,**{k:v for k,v in detour.items() if k!="attempts"}))
    print("R9_FINAL_CASE",json.dumps({k:v for k,v in detour.items() if k!="attempts"}),flush=True)
    segments,missing,seams=assemble(ref,base,patches+new)
    total=sum(b-a for a,b,_ in segments)
    for a,b,cs in segments:geo.append(feature("assembled_piece",cs,start_m=round(a,2),end_m=round(b,2)))
    report={"route_id":"R9","source_sha256":SOURCE_SHA,"prior_run":48790369225,"source_length_m":round(ref.length,2),"covered_reference_m":round(total,2),"coverage_pct":round(total/ref.length*100,2),"unresolved_reference_m":round(ref.length-total,2),"missing_intervals":missing,"seams_over_5m":sum(s["gap_m"]>5 for s in seams),"max_seam_m":max((s["gap_m"] for s in seams),default=None),"terminal_separate":True,"full_circuit_accepted":False,"note":"No production or current timetable claim. Full-route acceptance requires remaining gaps/seams, turn and route evidence checks.","cases":results,"seams":seams}
    out=ROOT/"research-output/r9-final";out.mkdir(parents=True,exist_ok=True)
    (out/"report.json").write_text(json.dumps(report,indent=2))
    (out/"review.geojson").write_text(json.dumps({"type":"FeatureCollection","features":geo}))
    print("R9_FINAL_SUMMARY",json.dumps({k:v for k,v in report.items() if k not in ("cases","seams")}))
if __name__=="__main__":main()
