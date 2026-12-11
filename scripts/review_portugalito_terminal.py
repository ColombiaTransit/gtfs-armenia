"""Portugalito: audit the La Bascula junction and terminal without inventing dispatches."""
import argparse,json,math,hashlib
from pathlib import Path
from collections import Counter
from shapely.geometry import LineString,Point
from shapely.ops import substring
from review_r9 import xy,ll
from review_network import load_stop_inventory,stop_passages,r9_stop_selection
from private_overpass import query_overpass

def load(p):return json.loads(p.read_text())
def way_line(w):return LineString([xy((v["lon"],v["lat"])) for v in w["geometry"]])
def point(e):
    v=e.get("center",e)
    return Point(xy((v["lon"],v["lat"])))
def geometry(p):return {"type":"Point","coordinates":ll(p)}
def feature(layer,p,**props):return {"type":"Feature","properties":{"layer":layer,**props},"geometry":geometry(p)}
def distance_on(g,a,b):return abs(g.project(a)-g.project(b))

def junction(roads,ids,node):
    byid={r["id"]:r for r in roads}
    positions=[]
    for k in ids:
        w=byid[k]
        i=w["nodes"].index(node);v=w["geometry"][i]
        positions.append(Point(xy((v["lon"],v["lat"]))))
    if max(p.distance(positions[0]) for p in positions)>.1:raise ValueError("Inconsistent OSM shared node")
    return positions[0]

def terminal_candidates(roads,nodes,terminal,route):
    # Explicitly mapped turn features or physical intersections; a mid-road
    # reversal alone is not proof of a usable bus turnaround.
    eligible=[w for w in roads if w.get("type")=="way" and len(w.get("geometry",[]))>=2 and w.get("tags",{}).get("highway") in ("primary","secondary","tertiary","unclassified","residential","service","track")]
    rows=[];byid={w["id"]:w for w in eligible}
    named=byid.get(29230366)
    if not named:return rows
    nline=way_line(named)
    for n in nodes:
        tags=n.get("tags",{})
        if n.get("type")!="node" or tags.get("highway") not in ("turning_circle","turning_loop","bus_stop") and tags.get("public_transport") not in ("platform","stop_position"):continue
        p=point(n)
        if p.distance(terminal)>2000 or p.distance(nline)>30:continue
        rows.append({"osm_node":n["id"],"kind":tags.get("highway",tags.get("public_transport")),"tags":tags,"point":ll(p),"distance_to_provisional_terminal_m":round(p.distance(terminal),1),"mapped_way_distance_m":round(p.distance(nline),1)})
    for n,v in zip(named["nodes"],named["geometry"]):
        p=Point(xy((v["lon"],v["lat"])))
        if p.distance(terminal)>2000:continue
        adjoining=[w for w in eligible if w["id"]!=named["id"] and n in w.get("nodes",[])]
        if adjoining or n in (named["nodes"][0],named["nodes"][-1]):
            rows.append({"osm_node":n,"kind":"road_junction" if adjoining else "mapped_road_end","point":ll(p),"distance_to_provisional_terminal_m":round(p.distance(terminal),1),"adjoining_ways":[{"id":w["id"],"tags":w["tags"]} for w in adjoining]})
    return sorted(rows,key=lambda x:x["distance_to_provisional_terminal_m"])

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--prior",type=Path,required=True)
    p.add_argument("--stops",type=Path,required=True)
    args=p.parse_args()
    prior=load(args.prior/"report.json")
    assert prior["distance_km"]==40.749 and not prior["bascula_resolved"]
    roads=load(args.prior/"osm-roads.json")
    route=load(args.prior/"candidate.geojson")["features"][0]
    coords=route["geometry"]["coordinates"]
    line=LineString([xy(c) for c in coords])
    anchors=prior["anchors"]
    terminal=Point(xy(anchors["Portugalito"]["point_lon_lat"]))
    # The archived routing reverses at the provisional rural endpoint.
    # Split by nearest source vertex to the rural endpoint, not global
    # projection of the two coincident rural legs.
    k=min(range(len(coords)),key=lambda i:Point(xy(coords[i])).distance(terminal))
    assert 0<k<len(coords)-1
    outbound=LineString([xy(c) for c in coords[:k+1]])
    inbound=LineString([xy(c) for c in coords[k:]])
    j=junction(roads,[816871809,816871808,29230366,1352074762],321509732)
    caimo=Point(xy(anchors["El_Caimo"]["point_lon_lat"]))
    # CRQ longitude is readable, latitude is malformed. Do not repair it.
    crq_lon=-(75+45/60+40.3/3600)
    lon_difference=abs(ll(j)[0]-crq_lon)*111000*math.cos(math.radians(ll(j)[1]))
    report={"route_id":"R-PORTUGALITO","prior_run":48802080054,"source_artifact":16531545136,"status":"research_only","distance_km":prior["distance_km"],"raw_routing_minutes":prior["travel_minutes"],"historical_cycle_minutes":120,"historical_daily_runs":4,"departure_times_verified":False,
        "bascula":{"status":"corroborated_junction_candidate_not_verified_scale","osm_node":321509732,"osm_ways":[816871809,816871808,29230366,1352074762],"point":ll(j),"outbound_offset_m":round(outbound.distance(j),2),"inbound_offset_m":round(inbound.distance(j),2),"outbound_distance_from_el_caimo_m":round(distance_on(outbound,caimo,j),1),"crq_longitude_difference_m":round(lon_difference,1),"source":"PNN Reserva La Maria access description; CRQ longitude only; shared OSM node"},
        "terminal":{"status":"unverified_midroad_reversal","point":ll(terminal),"mapped_locality_osm_node":703492500,"road_osm_way":29230366,"turn_index":k,"outbound_length_km":round(outbound.length/1000,3),"inbound_length_km":round(inbound.length/1000,3)}}
    out=Path("research-output/portugalito-terminal");out.mkdir(parents=True,exist_ok=True)
    geo=[route,feature("bascula_junction_candidate",j,osm_node=321509732),feature("provisional_midroad_terminal",terminal)]
    try:
        # Private Overpass only; include known way/locality so empty tagged
        # turning results can be distinguished from query failure.
        d=query_overpass('[out:json][timeout:60];(node(id:703492500);way(id:29230366);way["highway"](around:2000,4.4112706,-75.7724232);node["highway"~"turning_circle|turning_loop|bus_stop"](around:2000,4.4112706,-75.7724232);node["public_transport"](around:2000,4.4112706,-75.7724232););out body geom;')
        (out/"terminal-osm.json").write_text(json.dumps(d,ensure_ascii=False))
        c=terminal_candidates(d["elements"],d["elements"],terminal,line)
        report["terminal"]["inventory_source"]="private_overpass"
    except (RuntimeError,ValueError,KeyError) as e:
        c=terminal_candidates(roads,[],terminal,line)
        report["terminal"]["inventory_source"]="prior_road_snapshot_only"
    report["terminal"]["candidates"]=c
    for v in c:geo.append(feature("terminal_review_candidate",Point(xy(v["point"])),**{k:x for k,x in v.items() if k!="point"}))
    nodes,source=load_stop_inventory(args.stops)
    report["stop_source"]=source
    matches=[]
    for k,n in nodes.items():
        p=Point(xy((n["lon"],n["lat"])))
        if line.distance(p)>30:continue
        pp=stop_passages(list(line.coords),p)
        if not pp:continue
        hit,kind=r9_stop_selection(list(line.coords),p,pp)
        row={"osm_id":k,"name":n.get("tags",{}).get("name",""),"passages":[{"chainage_m":round(s,1),"distance_m":round(d,1)} for _,d,s in pp],"classification":kind,"selected_chainage_m":round(hit[2],1) if hit else None,"verified":False}
        matches.append(row);geo.append(feature("stop_review_candidate",p,**row))
    report["stop_candidates"]=matches
    report["stop_candidate_counts"]=dict(Counter(x["classification"] for x in matches))
    report["eligible_for_gtfs"]=False
    report["blockers"]=["Exact terminal turn and access unverified","La Bascula scale location not independently confirmed","Four daily dispatch times and service days unknown"]
    (out/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    (out/"review.geojson").write_text(json.dumps({"type":"FeatureCollection","features":geo},ensure_ascii=False))
    print("PORTUGALITO_REVIEW",json.dumps({k:v for k,v in report.items() if k!="stop_candidates"},ensure_ascii=False))
if __name__=="__main__":main()
