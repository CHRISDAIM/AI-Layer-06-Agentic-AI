"""Bounded review-only agent for the Environment Agency flood-monitoring API."""
import argparse
import json
import re
import sqlite3
from datetime import datetime, timezone
from hashlib import sha256
from math import isfinite
from urllib.request import build_opener, HTTPRedirectHandler, Request

ROOT='https://environment.data.gov.uk/flood-monitoring/'
TOOLS={'warnings':'id/floods','levels':'id/stations/1029TH/measures',
       'stations':'id/stations?parameter=level&_limit=8'}
MAX=2_000_000

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def fetch(tool):
    url=ROOT+TOOLS[tool]
    with build_opener(NoRedirect()).open(Request(url,headers={'User-Agent':'FloodWatchPortfolio/1.0','Accept':'application/json'}),timeout=15) as r:
        raw=r.read(MAX+1)
    if len(raw)>MAX:
        raise ValueError('Feed exceeded byte budget')
    payload=json.loads(raw)
    rows=payload.get('items')
    if not isinstance(rows,list) or not all(isinstance(row,dict) for row in rows):
        raise ValueError('Invalid feed schema')
    return rows

def age(now,value):
    try:
        t=datetime.fromisoformat(value.replace('Z','+00:00'))
        if t.tzinfo is None: return None
        return (now-t).total_seconds()/3600
    except (AttributeError,TypeError,ValueError):
        return None

def trusted_id(value):
    if isinstance(value,dict): value=value.get('@id','')
    return value if isinstance(value,str) and re.fullmatch(r'https?://environment\.data\.gov\.uk/flood-monitoring/[\w./-]{1,240}',value) and '..' not in value else ''

def run(fetcher,db,now):
    db.execute('CREATE TABLE IF NOT EXISTS seen (key TEXT PRIMARY KEY)')
    trace=[]; notes=[]; candidates=[]; tool_rows={}
    def call(tool,why):
        assert tool not in tool_rows and len(trace)<3
        try:
            rows=fetcher(tool)
            trace.append(dict(tool=tool,status='ok',count=len(rows),why=why,source=ROOT+TOOLS[tool]))
        except (OSError,ValueError,TypeError,KeyError,AttributeError):
            rows=None
            trace.append(dict(tool=tool,status='unavailable',why=why,source=ROOT+TOOLS[tool]))
        tool_rows[tool]=rows
        return rows
    w=call('warnings','Check official alert status before deciding what evidence to collect.')
    if w is None:
        notes.append('Warning feed unavailable; active status is unknown.')
    else:
        for row in w:
            sev=row.get('severityLevel')
            key=trusted_id(row.get('@id')) or trusted_id(row.get('floodAreaID'))
            stamp=row.get('timeMessageChanged') or row.get('timeRaised')
            hours=age(now,stamp)
            if type(sev) is int and sev in (1,2,3) and key:
                candidates.append(dict(severity=sev,source=key,source_timestamp=stamp if isinstance(stamp,str) and re.fullmatch(r'[0-9T:Z.+-]{10,40}',stamp) else None,version=sha256(str(stamp).encode()).hexdigest()[:16],timestamp_review=hours is None or hours>24 or hours<0))
            elif sev!=4:
                notes.append('At least one warning row could not be classified.')
        notes.append('No active warnings returned; this is not an all-clear.' if not candidates else 'Active official warning rows require operator review.')
    l=call('levels','Collect context for the warning review.' if candidates else 'Check whether separate telemetry is available.')
    recent=[]
    for row in l or []:
        reading=row.get('latestReading')
        if not isinstance(reading,dict) or row.get('parameter')!='level': continue
        hours=age(now,reading.get('dateTime'))
        value=reading.get('value')
        source=trusted_id(reading.get('measure'))
        if source and hours is not None and 0<=hours<=6 and type(value) in (int,float) and isfinite(value):
            unit=row.get('unitName')
            recent.append(dict(source=source,source_timestamp=reading['dateTime'],value=value,
                               unit=unit if unit in ('m','mASD','mAOD') else 'unverified'))
    station_count=None
    if not recent:
        s=call('stations','Read station metadata only because fresh readings were unavailable or stale.')
        station_count=len(s) if s is not None else None
        notes.append('No validated recent readings; station metadata is not evidence of river conditions.')
    else:
        notes.append('Recent readings are contextual only and not spatially matched to warning areas.')
    drafted=[]
    for x in sorted(candidates,key=lambda r:(r['severity'],r['source'])):
        key=sha256(json.dumps([x['source'],x['severity'],x['version']],sort_keys=True).encode()).hexdigest()
        n=db.execute('INSERT OR IGNORE INTO seen VALUES (?)',(key,)).rowcount
        drafted.append(dict(x,new=bool(n)))
    db.commit()
    return dict(status='human review only',as_of=now.isoformat(),warnings=drafted,fresh_measurements=recent,notes=sorted(set(notes)),tool_trace=trace,station_count=station_count,external_actions=0)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--state',default='floodwatch.sqlite')
    p.add_argument('--record',help='Write an immutable replay capture to this new path')
    p.add_argument('--replay',help='Replay capture at its original clock without network')
    args=p.parse_args(); now=datetime.now(timezone.utc)
    if args.replay:
        with open(args.replay) as f: snap=json.load(f)
        now=datetime.fromisoformat(snap['as_of'])
        def fn(t):
            rows=snap['feeds'].get(t)
            if rows is None: raise OSError('Captured failure')
            return rows
    else:
        feeds={}
        def fn(t):
            feeds[t]=None
            rows=fetch(t)
            # Persist only structured fields used by the agent.
            fields={'warnings':('@id','floodAreaID','severityLevel','timeRaised','timeMessageChanged'),'levels':('latestReading','parameter','unitName'),'stations':()}[t]
            feeds[t]=[{k:x[k] for k in fields if k in x} for x in rows]
            return feeds[t]
    with sqlite3.connect(args.state) as db:
        output=run(fn,db,now)
    if args.record and not args.replay:
        with open(args.record,'x') as f: json.dump(dict(as_of=now.isoformat(),feeds=feeds),f,indent=2)
    print(json.dumps(output,indent=2))
if __name__=='__main__': main()
