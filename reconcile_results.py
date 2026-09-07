"""Join verifier exports to prepared CSV rows without deleting or changing jobs."""
import argparse
import collections
import datetime as dt
import json
import pathlib

STATUSES = {'listed', 'not_listed', 'unlisted', 'unknown', 'unsupported'}


def timestamp(value):
    if not isinstance(value, str):
        raise ValueError('Timestamp must be a string')
    parsed = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('Timestamp must include timezone')
    return parsed.astimezone(dt.timezone.utc)


def reconcile(manifest, results, now, max_age_hours=24):
    if now.tzinfo is None or not 0 < max_age_hours <= 8760:
        raise ValueError('Timezone-aware now and positive age up to 8760 hours required')
    if not isinstance(manifest, dict) or not isinstance(manifest.get('mapping'), list):
        raise ValueError('Expected preparation manifest with mapping array')
    if not isinstance(results, list) or len(results) > 10000:
        raise ValueError('Expected at most 10,000 result objects')
    mapping = manifest['mapping']
    rejected = manifest.get('rejected', [])
    if not isinstance(rejected, list) or len(mapping) + len(rejected) > 10000:
        raise ValueError('Manifest exceeds 10,000 source rows or has invalid rejected array')
    lines = set()
    for item in mapping + rejected:
        if not isinstance(item, dict) or type(item.get('csvLine')) is not int or item['csvLine'] < 2:
            raise ValueError('Invalid CSV record identifier')
        if item['csvLine'] in lines:
            raise ValueError('Duplicate CSV record identifier in manifest')
        lines.add(item['csvLine'])
    expected = set()
    for item in mapping:
        if not isinstance(item.get('url'), str) or not item['url'] or len(item['url']) > 2000:
            raise ValueError('Invalid mapped URL')
        expected.add(item['url'])
    grouped = collections.defaultdict(dict)
    unmatched = 0
    for row in results:
        if not isinstance(row, dict) or not isinstance(row.get('inputUrl'), str):
            raise ValueError('Each result must contain inputUrl')
        if row['inputUrl'] not in expected:
            unmatched += 1
        else:
            grouped[row['inputUrl']][json.dumps(row, sort_keys=True)] = row
    output = []
    for item in mapping:
        row = {'csvLine': item['csvLine'], 'url': item['url'], 'action': 'review', 'status': None}
        candidates = grouped[item['url']]
        unique = candidates
        if not candidates:
            row['finding'] = 'not_checked'
        elif len(unique) != 1:
            row['finding'] = 'multiple_results_require_review'
        else:
            result = next(iter(unique.values()))
            status = result.get('status')
            try:
                observed = timestamp(result.get('observedAt'))
                if status not in STATUSES:
                    raise ValueError('Unrecognized status')
            except (ValueError, TypeError, OverflowError):
                row['finding'] = 'invalid_result'
            else:
                age = (now - observed).total_seconds()
                row.update(status=status, observedAt=observed.isoformat())
                if age < -300:
                    row['finding'] = 'future_timestamp'
                elif age > max_age_hours * 3600:
                    row['finding'] = 'stale_result'
                elif status == 'listed':
                    row.update(finding='currently_listed', action='retain')
                else:
                    row['finding'] = {
                        'not_listed': 'absence_requires_review',
                        'unlisted': 'unlisted_requires_review',
                        'unknown': 'provider_unavailable',
                        'unsupported': 'unsupported_url',
                    }[status]
        output.append(row)
    for item in rejected:
        output.append({'csvLine': item['csvLine'], 'status': 'unsupported',
                       'finding': 'input_rejected', 'action': 'review'})
    output.sort(key=lambda x: x['csvLine'])
    return {'rows': output, 'counts': dict(collections.Counter(x['finding'] for x in output)),
            'unmatchedResultRows': unmatched, 'generatedAt': now.isoformat(),
            'maxAgeHours': max_age_hours, 'sourceRows': len(output),
            'limits': 'Local reconciliation only; no jobs changed or deleted. Input evidence is not independently authenticated. Retain means listed at observation time, not verified hiring intent. CSV identifiers are logical record numbers including the header, not physical lines in multiline CSV.'}


def read_json(path):
    path = pathlib.Path(path)
    if path.stat().st_size > 20_000_000:
        raise ValueError('Input exceeds 20 MB')
    return json.loads(path.read_text(encoding='utf-8-sig'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest')
    parser.add_argument('results', nargs='+')
    parser.add_argument('--out', required=True)
    parser.add_argument('--max-age-hours', type=float, default=24)
    args = parser.parse_args()
    if len(args.results) > 100:
        parser.error('At most 100 result files')
    if sum(pathlib.Path(p).stat().st_size for p in [args.manifest, *args.results]) > 20_000_000:
        parser.error('Combined input exceeds 20 MB')
    results = []
    for path in args.results:
        batch = read_json(path)
        if not isinstance(batch, list):
            parser.error('Export results as a JSON array')
        results.extend(batch)
        if len(results) > 10000:
            parser.error('At most 10,000 result rows')
    report = reconcile(read_json(args.manifest), results, dt.datetime.now(dt.timezone.utc), args.max_age_hours)
    with pathlib.Path(args.out).open('x', encoding='utf-8') as target:
        json.dump(report, target, indent=2, allow_nan=False)
    print(json.dumps(report['counts']))


if __name__ == '__main__':
    main()
