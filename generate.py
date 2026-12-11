"""Research-only BASA GTFS builder; no live API calls."""
import argparse,csv,io,json,math,zipfile,hashlib
from pathlib import Path
from collections import defaultdict
from datetime import date,timedelta
from shapely.geometry import Point,LineString
from pyproj import Transformer
from scripts.review_network import shape_coords, stop_passages, load_stop_inventory, r9_stop_selection
P=Path(__file__).resolve().parent
T=Transformer.from_crs(4326,32618,always_xy=True)
OPS={'R1':(95,11),'R2':(120,10),'R3':(60,3),'R4':(115,14),'R5':(86,5),'R6':(92,5),'R7':(78,3),'R9':(96,8),'R18':(110,11),'R28':(100,10),'R31':(80,2),'R32':(100,5),'R35':(75,13),'R36':(95,12),'R37':(93,7)}
HOLD={'R9':'44.7 km geometry vs historical 32 km; cycle unverified','R24':'Calarca geometry gate pending','R25':'Calarca geometry gate pending','R33':'No frequency; long geometry segment','R-PORTUGALITO':'No shape and special timetable unknown'}
# User-approved provisional equal split of the historical combined Expresa service.
# Cycle time is historical aggregate; departure window is a separate draft-only estimate.
EXPRESA={'R-EXPRESA':0,'R-EXP-GIB':33*60}
EXPRESA_HEADWAY=66*60
EXPRESA_CYCLE=98
EXPRESA_WINDOW=12*3600+30*60
# User-approved editor-only assumptions, not an observed timetable.
CALARCA_OPS={'R24':(60,12,5),'R25':(83,20,5)}
CALARCA_WINDOW=('05:30:00','21:00:00')

def seconds(t):
    h,m,s=map(int,t.split(':'))
    return h*3600+m*60+s

def load(n):return json.loads((P/'data'/n).read_text(encoding='utf-8'))
def hh(s):return f'{s//3600:02}:{s//60%60:02}:{s%60:02}'
def load_overrides(folder):
    if folder is None:return {}
    report=json.loads((folder/'report.json').read_text())
    if report['source_sha256']!=hashlib.sha256((P/'data/shapes.json').read_bytes()).hexdigest():
        raise ValueError('Repair source hash mismatch')
    accepted={r['route_id'] for r in report['routes'] if r['accepted'] and r['segments'] and all(s['accepted'] for s in r['segments'])}
    features=json.loads((folder/'repairs.geojson').read_text())['features']
    result={}
    for f in features:
        p=f['properties'];rid=p['route_id']
        if p['layer']!='editor_override_candidate':continue
        if rid not in accepted or rid not in ('R33','R35') or rid in result:raise ValueError('Invalid repair override')
        result[rid]=[tuple(c) for c in f['geometry']['coordinates']]
    if set(result)!=accepted:raise ValueError('Missing accepted repair geometry')
    return result

def load_r9(folder):
    if folder is None:return None,None
    report=json.loads((folder/'report.json').read_text())
    if report['source_sha256']!=hashlib.sha256((P/'data/shapes.json').read_bytes()).hexdigest():
        raise ValueError('R9 source hash mismatch')
    if not report['eligible']:return None,report
    if not report['geometry_accepted'] or not report['editor_only']:raise ValueError('Invalid R9 approval')
    shape=json.loads((folder/'shape.geojson').read_text())
    if shape['properties']['route_id']!='R9':raise ValueError('Wrong R9 override')
    return [tuple(x) for x in shape['geometry']['coordinates']],report

def load_calarca(folder):
    if folder is None:return {},{}
    report=json.loads((folder/'report.json').read_text())
    if report['source_sha256']!=hashlib.sha256((P/'data/shapes.json').read_bytes()).hexdigest():
        raise ValueError('Calarca source hash mismatch')
    rows={r['route_id']:r for r in report['routes']}
    accepted={rid for rid,r in rows.items() if rid in CALARCA_OPS and r['final']['geometry_accepted'] and r['assembled_coverage_pct']==100 and not r['missing_intervals'] and r['seams_over_1m']==0 and not r['final']['direction_conflicts'] and not r['final']['sharp_reversals']}
    features=json.loads((folder/'review.geojson').read_text())['features']
    result={}
    for f in features:
        p=f['properties'];rid=p['route_id']
        if p['layer']!='full_editor_candidate' or rid not in accepted:continue
        if not p['geometry_accepted'] or rid in result or f['geometry']['type']!='LineString':raise ValueError('Invalid Calarca override')
        result[rid]=[tuple(c) for c in f['geometry']['coordinates']]
    if set(result)!=accepted:raise ValueError('Missing accepted Calarca geometry')
    return result,rows

def build(out,start,end,first,last,repair_folder=None,r9_folder=None,calarca_folder=None):
    calarca_shapes,calarca_reports=load_calarca(calarca_folder)
    r9_shape,r9_report=load_r9(r9_folder)
    overrides=load_overrides(repair_folder)
    catalog=load('routes.json'); raw=defaultdict(list)
    for x in load('shapes.json'):raw[x['ruta']].append(x)
    stops,stop_source=load_stop_inventory(P/'data')
    if not stops:raise ValueError('No stop evidence available')
    tables=defaultdict(list); report=[]; used=set()
    def add(f,**kw):tables[f].append(kw)
    add('agency',agency_id='BASA',agency_name='Buses Armenia S.A.',agency_url='https://www.busesarmenia.com.co/',agency_timezone='America/Bogota',agency_lang='es')
    add('calendar',service_id='draft_weekday',monday=1,tuesday=1,wednesday=1,thursday=1,friday=1,saturday=0,sunday=0,start_date=start.strftime('%Y%m%d'),end_date=end.strftime('%Y%m%d'))
    import holidays
    co=holidays.country_holidays('CO',years=range(start.year,end.year+1))
    for d in sorted(co):
        if start<=d<=end and d.weekday()<5:add('calendar_dates',service_id='draft_weekday',date=d.strftime('%Y%m%d'),exception_type=2)
    for r in catalog:
        rid=r['ruta']; sid=r['polyPasa']; info={'route':rid,'source_shape':sid,'status':'held','reason':HOLD.get(rid,'')}
        report.append(info)
        include_r33=rid=='R33' and rid in overrides
        include_r9=rid=='R9' and r9_shape is not None
        if rid=='R9' and r9_report is not None and not include_r9:info['reason']='R9 final geometry or stop QA not passed; see R9 editor report'
        include_calarca=rid in calarca_shapes
        if rid in CALARCA_OPS:
            cycle,headway,buses=CALARCA_OPS[rid]
            info.update(assumed_cycle_minutes=cycle,assumed_headway_minutes=headway,assumed_fleet=buses,assumed_dispatch_window=list(CALARCA_WINDOW),schedule_verified=False,schedule_source='User-approved editor assumption 2026-12-11; weekday only')
        if r['estado']!='Activo' or (rid in HOLD and not include_r33 and not include_r9 and not include_calarca) or (rid not in OPS and rid not in EXPRESA and not include_r33 and not include_calarca) or len(raw[sid])<2:continue
        try:
            coords=shape_coords(raw[sid],rid)
        except (ValueError,TypeError,KeyError) as e:
            info['reason']=str(e);continue
        if rid in overrides:
            fixed=overrides[rid]
            if len(fixed)<2 or fixed[0]!=coords[0] or fixed[-1]!=coords[-1]:raise ValueError('Repair endpoints changed '+rid)
            coords=fixed
            info['geometry_note']='GraphHopper targeted editor repair; not an observed bus trajectory'
        if include_r9:
            coords=r9_shape
            info['geometry_note']='Reconstructed R9 including published August 2026 detour; current validity unverified'
        if include_calarca:
            coords=calarca_shapes[rid]
            info['geometry_note']='Accepted reconstructed editor shape; R25 terminal detour and source-supported turn are routing hypotheses, not verified operation'
            info['source_supported_reversals']=calarca_reports[rid]['final'].get('source_supported_reversals',[])
        if len(coords)<2:
            info['reason']='Insufficient distinct shape coordinates';continue
        if rid=='R28':info['geometry_note']='Second ID block retained; not a verified revision.'
        xy=[T.transform(*v) for v in coords]; line=LineString(xy)
        largest_segment=max(math.dist(a,b) for a,b in zip(xy,xy[1:]))
        info['largest_segment_m']=round(largest_segment,1)
        if largest_segment>1000:
            info['reason']='Unresolved source segment > 1000 m';continue
        matches=[]; ambiguous=0; directional=0
        for k,x in stops.items():
            pt=Point(T.transform(x['lon'],x['lat'])); dist=line.distance(pt)
            if dist<=30:
                passages=stop_passages(xy,pt)
                if include_r9 or include_calarca:
                    selected,classification=r9_stop_selection(xy,pt,passages)
                    if selected is None:ambiguous+=1;continue
                    directional+=int(classification=="right_side_opposing_passage_candidate")
                    _,dist,along=selected
                else:
                    if len(passages)!=1:
                        ambiguous+=1;continue
                    _,dist,along=passages[0]
                matches.append((along,k,dist))
        matches.sort(); info.update(length_km=round(line.length/1000,2),candidate_stops=len(matches),ambiguous_stops_excluded=ambiguous,shape_points=len(coords))
        if include_r9 or include_calarca:info['directional_stop_candidates']=directional
        if len(matches)<2:info['reason']='Fewer than 2 candidate stops';continue
        route_first,route_last=first,last
        if rid=='R3':
            route_first=max(first,'06:00:00');route_last=min(last,'22:00:00')
            info['window_source']='Historical 2012 register; not current verification'
        if rid in EXPRESA:
            cycle=EXPRESA_CYCLE; headway=EXPRESA_HEADWAY
            # Approximate 12.5-hour window from 23 combined programmed departures;
            # use the general assumed opening time and offset the second variant.
            opening=seconds(first)
            closing=min(seconds(last),opening+EXPRESA_WINDOW)
            variant_start=opening+EXPRESA[rid]
            if variant_start>=closing:
                info['reason']='Provisional Expresa service window is too short';continue
            route_first,route_last=hh(variant_start),hh(closing)
            info.update(headway_source='2023 mobility plan: 98 min / 3 vehicles, 33 min combined rounded up; user-approved equal split; not observed',window_source='Draft only: general assumed opening time, approximate 12.5 h duration from 23 combined programmed departures; 33 min offset for second variant, not verified',cycle_source='Historical combined Expresa cycle; assumed for both variants')
        elif include_r9:
            cycle=r9_report['cycle_minutes'];headway=r9_report['headway_minutes']*60
            route_first=max(first,'06:00:00');route_last=min(last,'19:00:00')
            if route_first>=route_last:info['reason']='Invalid R9 editor window';continue
            info.update(headway_source=r9_report['headway_basis'],window_source=r9_report['window_basis'],
                        cycle_source='20 km/h commercial scenario, no shorter than fully aligned GraphHopper running time if available',
                        graphhopper_running_seconds=r9_report['graphhopper_running_seconds'],
                        alternate_headway_minutes=12,alternate_fleet_needed=r9_report['alternate_fleet_needed'])
        elif include_calarca:
            cycle,headway_min,buses=CALARCA_OPS[rid]
            headway=headway_min*60
            route_first=max(first,CALARCA_WINDOW[0]);route_last=min(last,CALARCA_WINDOW[1])
            if route_first>=route_last:info['reason']='Invalid Calarca editor window';continue
            gh=calarca_reports[rid]['final'].get('graphhopper_running_minutes')
            if gh is not None and gh>cycle:info['reason']='Assumed cycle shorter than validated running time';continue
            assert math.ceil(cycle/headway_min)==buses
            info.update(headway_source='User-approved 12/20 min scenario; no observed interval',
                        window_source='User-approved assumed 05:30–21:00 weekday dispatch window',
                        cycle_source='User-approved commercial cycle estimate; not observed',
                        graphhopper_running_minutes=gh,assumed_fleet=buses)
        elif include_r33:
            cycle=math.ceil(line.length/1000/20*60)
            headway=23*60
            info.update(headway_source='Historical 45 daily terminal departures, assumed 17-hour window; 23 min scenario only',
                        window_source='Assumed 05:00–22:00; direction and day-type distribution unverified',
                        cycle_source='20 km/h illustrative commercial speed, rounded up; not observed')
        else:
            cycle,buses=OPS[rid]; headway=math.ceil(cycle/buses)*60
        # Frequency start/end in GTFS refer to departure at the first modeled
        # stop, not the source geometry origin. Preserve estimated dispatch
        # timing by shifting both bounds with the same offset.
        dispatch_offset=round(matches[0][0]/line.length*cycle*60)
        info['dispatch_offset_seconds']=dispatch_offset
        route_first,route_last=hh(seconds(route_first)+dispatch_offset),hh(seconds(route_last)+dispatch_offset)
        add('routes',route_id=rid,agency_id='BASA',route_short_name=rid,route_long_name='',route_type=3,route_color=r['colorPoly'].lstrip('#').upper())
        trip=rid+'_draft'; add('trips',route_id=rid,service_id='draft_weekday',trip_id=trip,shape_id=rid)
        add('frequencies',trip_id=trip,start_time=route_first,end_time=route_last,headway_secs=headway,exact_times=0)
        cumulative=0
        for i,(lon,lat) in enumerate(coords):
            if i:cumulative+=math.dist(xy[i-1],xy[i])
            add('shapes',shape_id=rid,shape_pt_lat=lat,shape_pt_lon=lon,shape_pt_sequence=i+1,shape_dist_traveled=round(cumulative,3))
        prev=0
        for i,(along,k,dist) in enumerate(matches):
            x=stops[k]; used.add(k); sec=max(prev,round((along-matches[0][0])/line.length*cycle*60));prev=sec
            add('stop_times',trip_id=trip,arrival_time=hh(sec),departure_time=hh(sec),stop_id=f'osm_{k}',stop_sequence=i+1,shape_dist_traveled=round(along,3),timepoint=0)
        info.update(status='draft',reason='',headway_seconds=headway,cycle_minutes=cycle,first_departure=route_first,frequency_end_time=route_last)
    for k in sorted(used):
        x=stops[k]; name=x.get('tags',{}).get('name') or f'Paradero OSM {k}'
        if name == 'PARQUE LA CONSTITUCIÓN': name = 'Parque La Constitución'
        add('stops',stop_id=f'osm_{k}',stop_name=name,stop_lat=x['lat'],stop_lon=x['lon'])
    add('feed_info',feed_publisher_name='ColombiaTransit research draft',feed_publisher_url='https://github.com/ColombiaTransit',feed_lang='es',feed_start_date=start.strftime('%Y%m%d'),feed_end_date=end.strftime('%Y%m%d'),feed_version='draft-0.1',feed_contact_url='https://github.com/ColombiaTransit/gtfs-armenia/issues')
    assert tables['trips'] and tables['stops'], 'No eligible draft routes'
    routeids={x['route_id'] for x in tables['routes']}; tripids={x['trip_id'] for x in tables['trips']}; stopids={x['stop_id'] for x in tables['stops']}
    assert all(x['route_id'] in routeids for x in tables['trips'])
    assert all(x['trip_id'] in tripids and x['stop_id'] in stopids for x in tables['stop_times'])
    for trip in tripids:
        rows=[x for x in tables['stop_times'] if x['trip_id']==trip]; assert len(rows)>=2 and all(a['shape_dist_traveled']<=b['shape_dist_traveled'] and a['departure_time']<=b['arrival_time'] for a,b in zip(rows,rows[1:]))
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for name,rows in tables.items():
            if not rows:continue
            b=io.StringIO(); w=csv.DictWriter(b,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows);z.writestr(name+'.txt',b.getvalue())
    result={'draft_only':True,'stop_source':stop_source,'counts':{k:len(v) for k,v in tables.items()},'routes':report,'physical_osm_candidates':len(stops),'basic_checks':'passed'}
    out.with_suffix('.report.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,default=P/'gtfs-armenia-draft.zip');p.add_argument('--start',type=date.fromisoformat,required=True);p.add_argument('--end',type=date.fromisoformat,required=True);p.add_argument('--first',default='05:00:00');p.add_argument('--last',default='22:00:00');p.add_argument('--allow-estimates',action='store_true');p.add_argument('--repair-folder',type=Path);p.add_argument('--r9-folder',type=Path);p.add_argument('--calarca-folder',type=Path);a=p.parse_args()
    if not a.allow_estimates:p.error('Research only: explicitly acknowledge estimated schedules with --allow-estimates')
    if a.end<a.start or a.first>=a.last:p.error('Invalid dates or service window')
    build(a.output,a.start,a.end,a.first,a.last,a.repair_folder,a.r9_folder,a.calarca_folder)
