"""Create a local job-board review queue from a manifest and one check cycle's exports."""
import argparse
import datetime as dt
from html import escape
import json
from pathlib import Path
from reconcile_results import read_json, reconcile


def build(manifest, results, now, previous=None):
    report = reconcile(manifest, results, now)
    prior = reconcile(manifest, previous, now) if previous is not None else None
    prior_rows = {r['csvLine']: r for r in prior['rows']} if prior else {}
    grouped = {}
    for row in results:
        grouped.setdefault(row['inputUrl'], []).append(row)
    for row in report['rows']:
        matching = grouped.get(row.get('url'), [])
        # Reconciler rejects conflicting outputs; attach provenance only to one unique result.
        unique = {json.dumps(r, sort_keys=True): r for r in matching}
        if len(unique) == 1 and row['finding'] != 'invalid_result':
            source = next(iter(unique.values()))
            row['evidence'] = {k: source[k] for k in ('provider','sourceUrl','reason','boardPostingCount',
                'canonicalJobUrl','canonicalUrlBasis','inputUrlCorrection') if k in source}
        before = prior_rows.get(row['csvLine'])
        if before and before.get('status') and row.get('status'):
            row['previousObservation'] = {'status':before['status'], 'observedAt':before.get('observedAt'),
                                          'finding':before['finding']}
            row['statusChanged'] = before['status'] != row['status']
        else:
            row['statusChanged'] = None
    report['reviewQueue'] = [r for r in report['rows'] if r['action'] == 'review' or r['statusChanged'] is True]
    report['policy'] = 'Manual review only. Membership is not page liveness, hiring intent or a filled role. No deletion or database writes.'
    # Refresh the same selected records, including absent/unknown/unchecked results. Never silently drop them.
    report['nextRefreshUrls'] = list(dict.fromkeys(r['url'] for r in manifest['mapping']))
    return report


def render(report):
    def esc(v): return escape(str(v))
    rows = []
    for r in report['rows']:
        evidence = r.get('evidence', {})
        prior = r.get('previousObservation', {})
        rows.append('<tr>' + ''.join('<td>'+esc(v)+'</td>' for v in [r['csvLine'],r.get('url','Input rejected'),
            r['finding'],r['action'],r.get('observedAt','Not checked'),
            (str(prior.get('status'))+' → '+str(r.get('status'))) if r['statusChanged'] else 'No comparable change',
            evidence.get('reason',''),evidence.get('sourceUrl',''),evidence.get('canonicalJobUrl','')])+'</tr>')
    return '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Selected job-list maintenance review</title><style>body{font:16px/1.5 system-ui;margin:30px;color:#173344;background:#f5f8fa}main{max-width:1400px;margin:auto}h1{line-height:1.15}section{background:white;padding:20px;border:1px solid #ccdbe1;border-radius:12px;margin:18px 0}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;font-size:13px}td,th{padding:10px;text-align:left;border-bottom:1px solid #ccdbe1;vertical-align:top;overflow-wrap:anywhere;min-width:110px}th{background:#e2f0ee}.note{border-left:4px solid #b97f12;padding:14px}a{color:#00685e}</style><main><h1>Review the evidence before changing a job list.</h1>'''+f'<p>Generated {esc(report["generatedAt"])} · {report["sourceRows"]} source records · {len(report["reviewQueue"])} review records</p>'+ '<section class="note">'+esc(report['policy'])+'</section><section><h2>Use this check cycle</h2><ol><li>Review changed, absent, uncertain and unchecked records below. Open the original employer source separately if needed.</li><li>Retain timestamps and your original export. A retained observation is not a hiring guarantee.</li><li>For the next refresh, reuse the numbered prepared inputs in a new cycle directory and set a cap for each intended paid run. No schedule is created here.</li></ol></section><section class="scroll"><table><thead><tr>'+''.join('<th>'+x+'</th>' for x in ['CSV record','Selected URL','Finding','Action','Observed','Status change','Reason','Employer API source','Canonical URL format'])+'</tr></thead><tbody>'+''.join(rows)+'</tbody></table></section><p>Unknown/missing results stay in the next refresh. This local report does not authenticate supplied exports.</p></main></html>'


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('manifest');p.add_argument('results',nargs='+')
    p.add_argument('--previous',nargs='*');p.add_argument('--out',required=True);a=p.parse_args()
    files=[a.manifest,*a.results,*(a.previous or [])]
    if len(files)>101 or sum(Path(f).stat().st_size for f in files)>20_000_000:p.error('At most 101 files / 20 MB total')
    def load(paths):
        rows=[]
        for path in paths:
            batch=read_json(path)
            if not isinstance(batch,list):raise ValueError('Export must be a JSON array')
            rows.extend(batch)
            if len(rows)>10000:raise ValueError('At most 10,000 rows per cycle')
        return rows
    report=build(read_json(a.manifest),load(a.results),dt.datetime.now(dt.timezone.utc),load(a.previous) if a.previous else None)
    out=Path(a.out);out.mkdir(parents=True,exist_ok=False)
    (out/'review.json').write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
    (out/'review.html').write_text(render(report),encoding='utf-8')
    print(json.dumps({'sourceRows':report['sourceRows'],'reviewRecords':len(report['reviewQueue']),'output':str(out),'networkCalls':0}))

if __name__=='__main__':main()
