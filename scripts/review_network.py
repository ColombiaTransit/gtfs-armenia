"""Audit all BASA source routes and stop candidates without asserting boarding.

Historical schedules, route descriptions and existing source geometry stay
separate. No source vehicle positions, no invented stop points.
"""
import csv,json,math
from collections import defaultdict,Counter
from pathlib import Path
from shapely.geometry import LineString,Point
from pyproj import Transformer

ROOT=Path(__file__).resolve().parents[1]
T=Transformer.from_crs(4326,32618,always_xy=True)

def shape_coords(rows,rid):
    rows=list(rows)
    if rid=="R28":
        cuts=[i for i in range(1,len(rows)) if int(rows[i]["id"])-int(rows[i-1]["id"])!=1]
        if cuts!=[328]:
            raise ValueError(f"R28 source blocks changed: {cuts}")
        rows=rows[328:]
    coords=[]
    for r in reversed(rows):
        p=(float(r["cy"]),float(r["cx"]))
        if not (-76.2<=p[0]<=-75.3 and 3.9<=p[1]<=5.0):
            raise ValueError(f"Out-of-region shape coordinate: {rid}")
        if not coords or p!=coords[-1]:coords.append(p)
    return coords

def stop_passages(line_xy,point,radius=30):
    """Separate nearby passages on different parts of a route."""
    hits=[];along=0
    for i,(a,b) in enumerate(zip(line_xy,line_xy[1:])):
        seg=LineString([a,b])
        d=seg.distance(point)
        if d<=radius:hits.append((i,d,along+seg.project(point)))
        along+=seg.length
    groups=[]
    for h in hits:
        if not groups or h[0]!=groups[-1][-1][0]+1:groups.append([])
        groups[-1].append(h)
    # The start/end seam of a closed circuit is a distinct boarding issue;
    # retain both visits for review rather than silently selecting one.
    return sorted([min(g,key=lambda h:(h[1],h[2])) for g in groups],key=lambda h:h[2])

def r9_stop_selection(line_xy,point,passages):
    """Editor-only side-of-road hypothesis on an out-and-back circuit.

    Require exactly two opposing passages, a distinct right-side candidate
    within 12 m, an opposite left-side passage at least 5 m farther away,
    and exclude terminal/seam ambiguity. Never claim operator membership.
    """
    if len(passages)==1:return passages[0],"unique_proximity_candidate"
    if len(passages)!=2:return None,"multiple_passages_review"
    line=LineString(line_xy)
    samples=[]
    for hit in passages:
        _,dist,d=hit
        if d<30 or line.length-d<30:return None,"terminal_ambiguity"
        a,b=line.interpolate(d-8),line.interpolate(d+8)
        q=line.interpolate(d);dx,dy=b.x-a.x,b.y-a.y
        mag=math.hypot(dx,dy)
        if mag<8:return None,"unclear_local_direction"
        side=(dx*(point.y-q.y)-dy*(point.x-q.x))/mag
        samples.append((hit,side,(dx/mag,dy/mag)))
    x,y=sorted(samples,key=lambda v:v[1])
    dot=sum(a*b for a,b in zip(x[2],y[2]))
    if dot<=-.85 and -12<=x[1]<=-2 and y[1]>=2 and x[0][1]<=12 and y[0][1]-x[0][1]>=5:
        return x[0],"right_side_opposing_passage_candidate"
    return None,"multiple_passages_review"

def stop_nodes(osm):
    nodes={}
    for e in osm["elements"]:
        tags=e.get("tags",{})
        if e["type"]=="node" and "lat" in e and "lon" in e and (tags.get("highway")=="bus_stop" or (tags.get("public_transport")=="platform" and tags.get("bus")=="yes")) and "jeep" not in tags.get("name","").lower():
            nodes[e["id"]]=e
    return nodes

def load_stop_inventory(data):
    if (data/"osm.json").is_file():
        return stop_nodes(json.loads((data/"osm.json").read_text())), {"source":"private_overpass"}
    if (data/"stop-candidates.json").is_file():
        d=json.loads((data/"stop-candidates.json").read_text())
        if d["source"]!="previous_review_candidate_subset":raise ValueError("Unexpected stop snapshot provenance")
        return {x["id"]:x for x in d["nodes"]},{k:v for k,v in d.items() if k!="nodes"}
    return {},{"source":"unavailable"}

def write(path,rows,fields):
    with path.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)

def audit(root=ROOT,out=None):
    out=out or root/"research-output"/"network-qa"
    out.mkdir(parents=True,exist_ok=True)
    data=root/"data"
    catalog=json.loads((data/"routes.json").read_text())
    raw=defaultdict(list)
    for x in json.loads((data/"shapes.json").read_text()):raw[x["ruta"]].append(x)
    nodes,stop_source=load_stop_inventory(data)
    osm_available=stop_source["source"]!="unavailable"
    pts={k:Point(T.transform(x["lon"],x["lat"])) for k,x in nodes.items()}
    with (root/"research/basa-operating-parameters-2023.csv").open() as f:
        hist={r["route_id"]:r for r in csv.DictReader(f)}
    summary=[];passrows=[];features=[];jumps=[]
    for r in catalog:
        rid=r["ruta"];sid=r["polyPasa"]
        row={"route_id":rid,"source_status":r["estado"],"shape_key":sid,"source_points":len(raw[sid]),"shape_points":0,"length_km":None,"largest_segment_m":None,"start_end_gap_m":None,"historical_length_km":None,"length_difference_pct":None,"nearby_locations":0,"unique_passage_locations":0,"ambiguous_locations":0,"largest_gap_m":None,"geometry_review":"missing_shape","verified_operational_stops":0}
        summary.append(row)
        try:coords=shape_coords(raw[sid],rid)
        except (ValueError,TypeError,KeyError) as e:
            row["geometry_review"]=str(e);continue
        if len(coords)<2:continue
        xy=[T.transform(*p) for p in coords];line=LineString(xy)
        if line.length<=0:continue
        ds=[math.dist(a,b) for a,b in zip(xy,xy[1:])]
        length=line.length/1000
        row.update(shape_points=len(coords),length_km=round(length,3),largest_segment_m=round(max(ds),1),start_end_gap_m=round(math.dist(xy[0],xy[-1]),1),geometry_review="candidate")
        if rid in hist:
            target=float(hist[rid]["length_km"])
            row.update(historical_length_km=target,length_difference_pct=round((length/target-1)*100,1))
        if max(ds)>1000:row["geometry_review"]="long_segment_review"
        elif row["length_difference_pct"] is not None and abs(row["length_difference_pct"])>25:row["geometry_review"]="historical_length_mismatch"
        for i,d in enumerate(ds):
            if d>300:
                j={"route_id":rid,"segment_index":i,"length_m":round(d,1),"start_lon":coords[i][0],"start_lat":coords[i][1],"end_lon":coords[i+1][0],"end_lat":coords[i+1][1]}
                jumps.append(j)
                features.append({"type":"Feature","properties":{**j,"layer":"long_source_segment"},"geometry":{"type":"LineString","coordinates":[coords[i],coords[i+1]]}})
        positions=[]
        for k,pt in pts.items():
            if line.distance(pt)>30:continue
            pp=stop_passages(xy,pt)
            if not pp:continue
            row["nearby_locations"]+=1
            if len(pp)==1:
                row["unique_passage_locations"]+=1;positions.append(pp[0][2])
            else:row["ambiguous_locations"]+=1
            for i,d,s in pp:
                p={"route_id":rid,"osm_stop_id":k,"name":nodes[k].get("tags",{}).get("name",""),"pass_count":len(pp),"segment_index":i,"distance_m":round(d,2),"chainage_m":round(s,2),"latitude":nodes[k]["lat"],"longitude":nodes[k]["lon"],"classification":"unique_proximity_candidate" if len(pp)==1 else "multiple_passages_review","verified":False}
                passrows.append(p)
                features.append({"type":"Feature","properties":{**p,"layer":"stop_candidate"},"geometry":{"type":"Point","coordinates":[p["longitude"],p["latitude"]]}})
        if osm_available:
            positions=[0]+sorted(positions)+[line.length]
            row["largest_gap_m"]=round(max(b-a for a,b in zip(positions,positions[1:])),1)
        else:
            for k in ("nearby_locations","unique_passage_locations","ambiguous_locations"):
                row[k]=None
    write(out/"route-qa.csv",summary,list(summary[0]))
    write(out/"stop-passages.csv",passrows,["route_id","osm_stop_id","name","pass_count","segment_index","distance_m","chainage_m","latitude","longitude","classification","verified"])
    write(out/"long-segments.csv",jumps,["route_id","segment_index","length_m","start_lon","start_lat","end_lon","end_lat"])
    (out/"network-review.geojson").write_text(json.dumps({"type":"FeatureCollection","features":features},ensure_ascii=False))
    result={"scope":"BASA only; proximity candidates, not verified boarding","route_count":len(summary),"active_catalog_routes":sum(r["source_status"]=="Activo" for r in summary),"osm_available":stop_source["source"]=="private_overpass","stop_source":stop_source,"physical_osm_candidates":len(nodes) if osm_available else None,"geometry_review_counts":dict(Counter(r["geometry_review"] for r in summary)),"routes":summary}
    (out/"network-qa.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print("NETWORK_QA",json.dumps(result,ensure_ascii=False))
    return result

if __name__=="__main__":audit()
