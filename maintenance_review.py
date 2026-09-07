"""Create a local job-board review queue from a manifest and one check cycle's exports."""
import argparse
import datetime as dt
from html import escape
import json
from pathlib import Path
from reconcile_results import read_json, reconcile, timestamp


def temporal_comparison(current, previous, now):
    """A transition needs unique, valid observations ordered baseline < current <= now.

    A historical baseline may be stale. The current row must still be fresh. Equal-time
    observations never establish a transition; differing statuses explicitly conflict.
    """
    if not previous or not current or not previous.get('status') or not current.get('status'):
        return None, 'missing_or_conflicting_evidence'
    try:
        before, after = timestamp(previous.get('observedAt')), timestamp(current.get('observedAt'))
    except (ValueError, TypeError, OverflowError):
        return None, 'invalid_time_evidence'
    if before > now or after > now:
        return None, 'future_time_evidence'
    if previous['finding'] in {'invalid_result', 'input_rejected'} or current['finding'] in {'invalid_result', 'input_rejected', 'stale_result'}:
        return None, 'invalid_or_stale_current_evidence'
    if before > after:
        return None, 'reversed_observations'
    if before == after:
        return None, 'equal_time_conflict' if previous['status'] != current['status'] else 'same_observation_time'
    return previous['status'] != current['status'], 'chronological'


def build(manifest, results, now, previous=None):
    report = reconcile(manifest, results, now)
    prior = reconcile(manifest, previous, now) if previous is not None else None
    prior_rows = {r['csvLine']: r for r in prior['rows']} if prior else {}
    grouped = {}
    for row in results:
        grouped.setdefault(row['inputUrl'], []).append(row)
    prior_grouped = {}
    for row in previous or []:
        prior_grouped.setdefault(row['inputUrl'], []).append(row)
    for row in report['rows']:
        matching = grouped.get(row.get('url'), [])
        # Reconciler rejects conflicting outputs; attach provenance only to one unique result.
        unique = {json.dumps(r, sort_keys=True): r for r in matching}
        if len(unique) == 1 and row['finding'] != 'invalid_result':
            source = next(iter(unique.values()))
            row['evidence'] = {k: source[k] for k in ('provider','sourceUrl','reason','boardPostingCount',
                'canonicalJobUrl','canonicalUrlBasis','inputUrlCorrection') if k in source}
        before = prior_rows.get(row['csvLine'])
        if before:
            row['previousObservation'] = {'status':before['status'], 'observedAt':before.get('observedAt'),
                                          'finding':before['finding']}
        row['statusChanged'], row['comparisonStatus'] = temporal_comparison(row, before, now) if previous is not None else (None, 'no_baseline_supplied')
        if previous is not None:
            # Preserve supplied times/statuses even when reconciliation cannot select a
            # valid observation. Do not turn conflicting inputs into one-sided evidence.
            row['comparisonEvidence'] = {cycle:[{k:(str(r[k])[:200] if r.get(k) is not None else None) for k in ('status','observedAt')} for r in records[:20]]
                for cycle,records in [('current',matching),('previous',prior_grouped.get(row.get('url'),[]))]}
            row['comparisonEvidenceCounts'] = {'current':len(matching),'previous':len(prior_grouped.get(row.get('url'),[]))}
            row['comparisonEvidenceNotice'] = 'At most 20 supplied observations per cycle and 200 characters per field shown. Original exports retain full evidence.'
            if row['comparisonStatus'] not in {'chronological', 'same_observation_time'}:
                row['action'] = 'review'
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
            r.get('comparisonStatus',''),json.dumps({'observations':r.get('comparisonEvidence',{}),'counts':r.get('comparisonEvidenceCounts',{}),'notice':r.get('comparisonEvidenceNotice','')},ensure_ascii=False),evidence.get('reason',''),evidence.get('sourceUrl',''),evidence.get('canonicalJobUrl','')])+'</tr>')
    return '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Selected job-list maintenance review</title><style>body{font:16px/1.5 system-ui;margin:30px;color:#173344;background:#f5f8fa}main{max-width:1400px;margin:auto}h1{line-height:1.15}section{background:white;padding:20px;border:1px solid #ccdbe1;border-radius:12px;margin:18px 0}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;font-size:13px}td,th{padding:10px;text-align:left;border-bottom:1px solid #ccdbe1;vertical-align:top;overflow-wrap:anywhere;min-width:110px}th{background:#e2f0ee}.note{border-left:4px solid #b97f12;padding:14px}a{color:#00685e}</style><main><h1>Review the evidence before changing a job list.</h1>'''+f'<p>Generated {esc(report["generatedAt"])} · {report["sourceRows"]} source records · {len(report["reviewQueue"])} review records</p>'+ '<section class="note">'+esc(report['policy'])+'</section><section><h2>Use this check cycle</h2><ol><li>Review changed, absent, uncertain and unchecked records below. Open the original employer source separately if needed.</li><li>Retain timestamps and your original export. A retained observation is not a hiring guarantee.</li><li>For the next refresh, reuse the numbered prepared inputs in a new cycle directory and set a cap for each intended paid run. No schedule is created here.</li></ol></section><section class="scroll"><table><thead><tr>'+''.join('<th>'+x+'</th>' for x in ['CSV record','Selected URL','Finding','Action','Observed','Status change','Comparison policy','Supplied cycle statuses / timestamps','Reason','Employer API source','Canonical URL format'])+'</tr></thead><tbody>'+''.join(rows)+'</tbody></table></section><p>Unknown/missing results stay in the next refresh. This local report does not authenticate supplied exports.</p></main></html>'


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
