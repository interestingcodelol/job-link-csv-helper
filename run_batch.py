"""Start one explicitly capped verification batch, then resume downloads without restarting it."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from verifier import identify

ACTOR = 'JcJO2VJyJmlbkLHfO'
API = 'https://api.apify.com/v2'
TERMINAL = {'SUCCEEDED', 'FAILED', 'ABORTED', 'TIMED-OUT'}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise RuntimeError('API redirect refused')

def request(path, method='GET', data=None):
    token = os.environ.get('APIFY_TOKEN', '').strip()
    if not token:
        raise ValueError('Set APIFY_TOKEN privately in this terminal environment')
    if not path.startswith('/') or '://' in path or '..' in path:
        raise ValueError('Invalid API path')
    req = urllib.request.Request(API+path, method=method,
        data=None if data is None else json.dumps(data, allow_nan=False).encode(),
        headers={'Authorization':'Bearer '+token, 'Content-Type':'application/json'})
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=30) as response:
            raw=response.read(8_000_001)
            if len(raw)>8_000_000:raise RuntimeError('API response exceeds 8 MB')
            return json.loads(raw)
    except urllib.error.HTTPError as error:
        raise RuntimeError('Apify HTTP error '+str(error.code)+'; response withheld') from None
    except urllib.error.URLError:
        raise RuntimeError('Network request failed; no automatic retry') from None

def identifier(value):
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9]{17}',value):
        raise ValueError('Invalid Apify resource ID')
    return value

def read_json(path):
    path=Path(path)
    if path.stat().st_size>1_000_000:raise ValueError('Input/state exceeds 1 MB')
    return json.loads(path.read_text(encoding='utf-8-sig'))

def save(path, data):
    # Atomic replacement only for this already-owned state file.
    temporary=path.with_suffix(path.suffix+'.tmp')
    with temporary.open('x',encoding='utf-8') as stream:
        json.dump(data,stream,indent=2,allow_nan=False)
    temporary.replace(path)

def start(input_path, state_path, cap, api=request):
    if isinstance(cap,bool) or not math.isfinite(cap) or not 0.006 <= cap <= 5:
        raise ValueError('Provide a finite maximum charge between $0.006 and $5')
    data=read_json(input_path)
    urls=data.get('jobUrls')
    if set(data)!={'jobUrls'} or not isinstance(urls,list) or not 1<=len(urls)<=500:
        raise ValueError('Expected one prepared batch with 1-500 jobUrls')
    identities=[identify(url) for url in urls]
    if len(set(i[:2] for i in identities))>20:raise ValueError('At most 20 employer boards')
    if len(set(identities))!=len(identities):raise ValueError('Deduplicate with prepare_csv.py first')
    # Record intent before the non-idempotent POST. Never repeat an uncertain start.
    state_path=Path(state_path)
    state={'schemaVersion':1,'actorId':ACTOR,'phase':'START_UNCONFIRMED',
           'inputSha256':hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest(),
           'maxTotalChargeUsd':cap,'createdAt':datetime.now(timezone.utc).isoformat()}
    with state_path.open('x',encoding='utf-8') as stream:json.dump(state,stream,indent=2)
    query=urllib.parse.urlencode({'build':'latest','timeout':60,'memory':128,'maxTotalChargeUsd':cap})
    run=api('/acts/'+ACTOR+'/runs?'+query,'POST',data)['data']
    if run.get('actId')!=ACTOR:raise ValueError('Unexpected Actor returned; inspect Console')
    state.update(runId=identifier(run['id']),phase='STARTED')
    save(state_path,state)
    return state

def collect(state_path, output_path, api=request, wait_seconds=75, clock=time.monotonic, sleep=time.sleep):
    state_path=Path(state_path); output_path=Path(output_path)
    if output_path.exists():raise FileExistsError('Use a new result output path')
    state=read_json(state_path)
    if state.get('schemaVersion')!=1 or state.get('actorId')!=ACTOR:raise ValueError('Unexpected state identity')
    if not state.get('runId'):
        raise RuntimeError('Start outcome uncertain. Inspect Apify Console before starting again; this command will not repeat POST')
    run_id=identifier(state['runId'])
    deadline=clock()+wait_seconds
    while True:
        run=api('/actor-runs/'+run_id)['data']
        if run.get('id')!=run_id or run.get('actId')!=ACTOR:raise ValueError('Run identity mismatch')
        if run['status'] in TERMINAL:break
        if clock()>=deadline:return {'status':'PENDING','runId':run_id,'resumeRequired':True}
        sleep(min(5,max(0,deadline-clock())))
    dataset=identifier(run['defaultDatasetId'])
    rows=api('/datasets/'+dataset+'/items?format=json&clean=true&limit=501')
    if not isinstance(rows,list) or len(rows)>500:raise ValueError('Unexpected dataset size')
    with output_path.open('x',encoding='utf-8') as stream:json.dump(rows,stream,indent=2,allow_nan=False)
    state.update(phase='COLLECTED',runStatus=run['status'],rowsDownloaded=len(rows))
    save(state_path,state)
    return {'status':run['status'],'runId':run_id,'rowsDownloaded':len(rows),
            'next':'Reconcile with the original manifest; missing rows remain not_checked'}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    commands=p.add_subparsers(dest='command',required=True)
    s=commands.add_parser('start');s.add_argument('input');s.add_argument('--max-charge-usd',type=float,required=True)
    for command in [s,commands.add_parser('resume')]:
        command.add_argument('--state',required=True);command.add_argument('--out',required=True)
    args=p.parse_args()
    if not os.environ.get('APIFY_TOKEN','').strip():p.error('Set APIFY_TOKEN privately in this terminal environment')
    if not Path(args.out).parent.is_dir():p.error('Result output directory must already exist')
    if Path(args.out).exists():p.error('Output already exists; use a new check-cycle directory')
    try:
        if args.command=='start':start(args.input,args.state,args.max_charge_usd)
        print(json.dumps(collect(args.state,args.out)))
    except Exception as error:
        # Never print exception contents that could contain remote data or credentials.
        print(type(error).__name__+': operation stopped. Preserve the state file; use resume for a recorded run. If START_UNCONFIRMED, inspect Console before any new start.',file=sys.stderr)
        return 1
    return 0

if __name__=='__main__':sys.exit(main())
