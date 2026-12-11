"""Recover the candidate subset from a previously successful Armenia QA run.

This is NOT a raw Overpass response or a complete stop inventory.
"""
import csv,json,sys,hashlib
from pathlib import Path

def recover(path):
    nodes={}
    with path.open(encoding="utf-8-sig",newline="") as f:
        for r in csv.DictReader(f):
            k=int(r["osm_stop_id"])
            node={"id":k,"lat":float(r["latitude"]),"lon":float(r["longitude"]),"tags":{"name":r["name"]}}
            if k in nodes and nodes[k]!=node:raise ValueError("Inconsistent source coordinates")
            nodes[k]=node
    if not nodes:raise ValueError("No previous candidates")
    return {"source":"previous_review_candidate_subset","source_run":48767149815,"source_artifact":16513648179,"source_date":"2026-12-11","source_csv_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"nodes":list(nodes.values())}

if __name__=="__main__":
    path=Path(sys.argv[1])
    out=Path("data/stop-candidates.json")
    out.write_text(json.dumps(recover(path),ensure_ascii=False,indent=2))
    print("Recovered prior review candidate subset:",len(json.loads(out.read_text())["nodes"]))
