"""Check both source orientations against mapped directions and BASA itinerary.

The former blanket reversal of archive rows is not valid for every route.
Use the pinned Calarca road snapshot; treat only ordinary same-direction bus
lane markings as nonconditional. Actual temporal/contraflow tags remain held.
Rebuild the alternative orientation from the original vertices, not by
reversing already-routed paths.
"""
import argparse,json,math,hashlib,os,unicodedata,re
from collections import Counter
from pathlib import Path
import requests
from shapely.geometry import LineString,Point
from shapely.ops import substring
from review_network import ROOT,shape_coords,load_stop_inventory
from review_r9 import chunk
from repair_long_segments import SOURCE_SHA,route_url
from repair_r9_local import road_index,road_direction,endpoint_probe
from repair_calarca_local import audit_route,route_line,feature,coord,local_qa

def ordinary_bus_lanes(elements):
    cleaned=[];counts=Counter()
    for e in elements:
        t=e.get("tags",{})
        # These exact observed tags on explicitly one-way streets describe
        # marked bus lanes, not a time-dependent access rule.
        safe=t.get("oneway") in ("yes","1","true") and not any("conditional" in k or k in ("oneway:bus","oneway:psv") or "opposite" in str(v) for k,v in t.items())
        remove=[k for k,v in t.items() if safe and ((k=="busway:right" and v=="lane") or (k=="lanes:bus" and str(v).isdigit()))]
        if remove:
            counts.update(remove)
            cleaned.append({**e,"tags":{k:v for k,v in t.items() if k not in remove}})
        else:cleaned.append(e)
    return cleaned,dict(counts)

def norm(s):
    s="".join(x for x in unicodedata.normalize("NFKD",s.lower()) if not unicodedata.combining(x))
    return re.sub(r"[^a-z0-9]+"," ",s).strip()

# Distinct urban legs in the user-supplied operator route description.
# Exclude shared rural corridors. Ordered matches provide supporting
# evidence, not proof of every street or junction.
ANCHORS={
 "R24":["Calle 10","Carrera 14","Avenida Simon Bolivar","Calle 9","Carrera 13","Calle 10"],
 "R25":["Avenida Centenario","Calle 2","Carrera 19","Calle 3","Carrera 23","Calle 23","Carrera 19","Calle 50","Carrera 18","Calle 26","Carrera 13","Calle 21","Carrera 11","Calle 20"],
}
def ordered_matches(rows,anchors):
    cursor=-1;hits=[]
    for name in anchors:
        key=norm(name)
        candidates=[(i,r) for i,r in enumerate(rows) if i>cursor and (norm(r["name"])==key or norm(r["name"]).startswith(key+" "))]
        if candidates:
            i,r=candidates[0];cursor=i
            hits.append({"anchor":name,"road_name":r["name"],"chainage_m":r["local_m"]})
    return hits

def orientation_report(ref,index,rid):
    rows=road_direction(ref,index);counts=Counter(r["status"] for r in rows)
    return {"direction_counts":dict(counts),"itinerary_order_matches":ordered_matches(rows,ANCHORS[rid]),"itinerary_anchor_count":len(ANCHORS[rid]),"oneway_forward_share":round(counts["forward"]/max(1,counts["forward"]+counts["reverse"]),4)}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--prior",type=Path,required=True);p.add_argument("--stops",type=Path,required=True);a=p.parse_args()
    prior=json.loads((a.prior/"report.json").read_text())
    src=ROOT/"data/shapes.json";assert hashlib.sha256(src.read_bytes()).hexdigest()==prior["source_sha256"]==SOURCE_SHA
    source=json.loads(src.read_text());raw=(a.prior/"roads.json").read_bytes()
    roads,normalization=ordinary_bus_lanes(json.loads(raw)["elements"]);index=road_index(roads)
    nodes,provenance=load_stop_inventory(a.stops)
    session=requests.Session();session.headers.update({"Accept":"application/json","User-Agent":"ColombiaTransit Calarca orientation audit"})
    cid=os.getenv("CF_ACCESS_CLIENT_ID");secret=os.getenv("CF_ACCESS_CLIENT_SECRET")
    if cid and secret:session.headers.update({"CF-Access-Client-Id":cid,"CF-Access-Client-Secret":secret})
    url=route_url(os.environ["GRAPHHOPPER_URL"]);profile=os.getenv("GRAPHHOPPER_PROFILE","bus")
    out=ROOT/"research-output/calarca-orientation";out.mkdir(parents=True,exist_ok=True)
    (out/"roads.json").write_bytes(raw)
    results=[];geo=[];orientations=[]
    for rid in ("R24","R25"):
        coords=shape_coords([x for x in source if str(x["ruta"])==rid[1:]],rid)
        old=route_line(coords);alt=route_line(coords[::-1])
        o=orientation_report(old,index,rid);v=orientation_report(alt,index,rid)
        choice=v["oneway_forward_share"]>=.90 and v["oneway_forward_share"]-o["oneway_forward_share"]>=.6 and len(v["itinerary_order_matches"])>=len(o["itinerary_order_matches"])
        evidence={"route_id":rid,"previous_order":o,"alternate_order":v,"reverse_selected_for_editor_reconstruction":choice,"note":"No current service or timetable verified; source endpoint order changes only for the alternative."}
        orientations.append(evidence);print("CALARCA_ORIENTATION",json.dumps(evidence),flush=True)
        if not choice:continue
        n=math.ceil(alt.length/1500);rows=[];fs=[]
        for i in range(n):
            lo,hi=alt.length*i/n,alt.length*(i+1)/n;part=substring(alt,lo,hi)
            qa,cs=chunk(session,url,profile,part);qa=local_qa(qa,cs,index)
            if not qa["accepted"]:
                for mode in ("directed","plain"):
                    q,c=endpoint_probe(session,url,profile,part,mode);q=local_qa(q,c,index)
                    if q["accepted"]:qa,cs=q,c;break
            row={"start_m":round(lo,2),"end_m":round(hi,2),**qa}
            rows.append(row)
            if cs:fs.append(feature(rid,"routed_chunk",cs,**row))
        baseline={"route_id":rid,"chunks":rows,"accepted_reference_pct":round(sum(r["accepted"] for r in rows)*100/n,2)}
        print("CALARCA_REVERSED_BASELINE",json.dumps({"route_id":rid,"accepted":sum(r["accepted"] for r in rows),"total":n,"coverage_pct":baseline["accepted_reference_pct"]}),flush=True)
        report,features=audit_route(rid,alt,baseline,fs,index,session,url,profile,nodes,provenance)
        report["source_orientation"]="original_archive_order_alternative"
        results.append(report);geo.extend(features)
        (out/"report.json").write_text(json.dumps({"source_sha256":SOURCE_SHA,"prior_run":48854301748,"road_snapshot_sha256":hashlib.sha256(raw).hexdigest(),"ordinary_bus_lane_tags_normalized":normalization,"orientations":orientations,"routes":results},indent=2))
        (out/"review.geojson").write_text(json.dumps({"type":"FeatureCollection","features":geo}))
    if not results:(out/"report.json").write_text(json.dumps({"source_sha256":SOURCE_SHA,"orientations":orientations,"routes":[]},indent=2))
if __name__=="__main__":main()
