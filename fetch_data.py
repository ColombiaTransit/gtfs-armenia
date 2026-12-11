import json
import os
from pathlib import Path
import urllib.request
import urllib.parse
import requests

p=Path(__file__).resolve().parent/'data'
p.mkdir(exist_ok=True)
query='[out:json][timeout:180];(nwr["highway"="bus_stop"](4.35,-75.85,4.65,-75.58);nwr["public_transport"="platform"](4.35,-75.85,4.65,-75.58););out body;'
sources={'routes.json':'https://www.busesarmenia.com.co/grivera/get-data.php','shapes.json':'https://logirastreo.com/rutas_buses_armenia.php'}
for name,url in sources.items():
    if (p/name).exists(): continue
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'ColombiaTransit GTFS research/0.1','Accept':'application/json'}),timeout=240) as r:
        data=json.load(r)
    if not data: raise ValueError(name+' empty')
    (p/name).write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
if not (p/'osm.json').exists():
    endpoint=os.environ.get('API_OVERPASS','').strip()
    if not endpoint: raise SystemExit('Missing organization variable API_OVERPASS; public fallback disabled')
    if not endpoint.startswith('https://'): raise SystemExit('API_OVERPASS must use HTTPS')
    endpoint=endpoint.rstrip('/')
    # Same private endpoint convention as Yopal and San Gil.
    if not endpoint.endswith('/interpreter'):
        endpoint += '/interpreter'
    headers={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36','Accept':'application/json','Content-Type':'application/x-www-form-urlencoded'}
    cid, secret = os.environ.get('CF_ACCESS_CLIENT_ID'), os.environ.get('CF_ACCESS_CLIENT_SECRET')
    print('Private Overpass config: API_OVERPASS set; CF_ACCESS_CLIENT_ID present:',bool(cid),'; CF_ACCESS_CLIENT_SECRET present:',bool(secret))
    # An HTML response can also be the Overpass web root, not necessarily
    # an authentication error. Probe only the same configured private host.
    parts=urllib.parse.urlsplit(endpoint)
    candidates=[endpoint]
    if parts.path=='/interpreter':
        candidates.append(urllib.parse.urlunsplit(parts._replace(path='/api/interpreter')))
    print('Private Overpass endpoint path:',parts.path)
    if cid and secret:
        headers.update({'CF-Access-Client-Id':cid,'CF-Access-Client-Secret':secret})
    try:
        data=None
        for url in candidates:
            response=requests.post(url,data={'data':query},headers=headers,timeout=(15,240),allow_redirects=False)
            print('Private Overpass response:',urllib.parse.urlsplit(url).path,response.status_code,response.headers.get('Content-Type','unknown'))
            if response.status_code in (401,403) or 300<=response.status_code<400:
                raise SystemExit('Private Overpass authentication/access or redirect failure; no public fallback')
            if response.status_code!=200:
                if response.status_code==404:continue
                raise SystemExit(f'Private Overpass HTTP {response.status_code}')
            try:
                data=response.json()
                break
            except ValueError:
                continue
        if data is None:raise SystemExit('Private Overpass returned no JSON from configured API path(s)')
    except requests.RequestException as exc:
        raise SystemExit(f'Private Overpass request failed ({type(exc).__name__})') from None
    if not isinstance(data,dict) or not data.get('elements') or data.get('remark'):
        raise SystemExit('Private Overpass returned empty or incomplete data')
    (p/'osm.json').write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
    print(f'Private Overpass: {len(data["elements"])} elements fetched')
