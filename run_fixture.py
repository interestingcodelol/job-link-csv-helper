"""Verify the fictional CSV workflow fixture without a network request or paid run."""
import csv
import datetime as dt
import json
import pathlib

from prepare_csv import prepare
from reconcile_results import reconcile

HERE = pathlib.Path(__file__).resolve().parent
FIXTURES = HERE / 'fixtures'


def load_json(name):
    return json.loads((FIXTURES / name).read_text(encoding='utf-8'))


def main():
    with (FIXTURES / 'jobs.csv').open(encoding='utf-8', newline='') as source:
        prepared = prepare(csv.DictReader(source), 'apply_url')
    expected_input = load_json('expected-actor-input.json')
    if prepared['batches'] != [expected_input]:
        raise SystemExit('Prepared Actor input differs from the reviewed fixture')

    as_of = dt.datetime(2026, 9, 7, 5, 0, tzinfo=dt.timezone.utc)
    actual = reconcile(
        {key: prepared[key] for key in ('mapping', 'rejected', 'summary')},
        load_json('results.json'),
        as_of,
    )
    if actual != load_json('expected-review.json'):
        raise SystemExit('Review report differs from the reviewed fixture')
    print(json.dumps({
        'fixture': 'verified',
        'sourceRows': actual['sourceRows'],
        'uniqueChecks': prepared['summary']['uniqueChecks'],
        'findings': actual['counts'],
    }, sort_keys=True))


if __name__ == '__main__':
    main()
