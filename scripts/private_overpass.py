"""Private Overpass client; organization API_OVERPASS only."""
import os,time
from urllib.parse import urlsplit
import requests

def query_overpass(query):
    base=os.environ.get("API_OVERPASS","").strip().rstrip("/")
    if urlsplit(base).scheme!="https":
        raise RuntimeError("API_OVERPASS must be configured as HTTPS")
    url=base if base.endswith("/interpreter") else base+"/interpreter"
    headers={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36","Accept":"application/json","Content-Type":"application/x-www-form-urlencoded"}
    # Both methods are read-only Overpass queries. Never use a public fallback.
    for attempt in range(4):
        method="GET" if attempt%2 else "POST"
        try:
            kwargs={"params" if method=="GET" else "data":{"data":query}}
            r=requests.request(method,url,headers=headers,timeout=(15,210),allow_redirects=False,**kwargs)
            print(f"Overpass {method} attempt {attempt+1}: HTTP {r.status_code} {r.headers.get('Content-Type','unknown')}",flush=True)
            if r.status_code in (401,403) or 300<=r.status_code<400:
                raise RuntimeError("Private Overpass access failure; no public fallback")
            if r.status_code==200:
                try:d=r.json()
                except ValueError:d=None
                if isinstance(d,dict) and isinstance(d.get("elements"),list) and d["elements"] and not d.get("remark"):
                    return d
        except requests.RequestException as e:
            print("Private Overpass request failed:",type(e).__name__,flush=True)
        if attempt<3:time.sleep(2**attempt)
    raise RuntimeError("Private Overpass returned no complete JSON after four attempts")
