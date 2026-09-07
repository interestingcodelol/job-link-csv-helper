"""Prepare bounded Actor inputs from a CSV without sending data or making paid calls."""
import argparse
import csv
import json
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from verifier import identify


def prepare(rows, column, batch_size=100):
    if type(batch_size) is not int or not 1 <= batch_size <= 500:
        raise ValueError('Batch size must be an integer between 1 and 500')
    batches=[]; current=[]; boards=set(); seen={}; mapping=[]; rejected=[]
    for number,row in enumerate(rows,2):
        if number > 10001: raise ValueError('At most 10,000 CSV data rows supported')
        url=(row.get(column) or '').strip()
        try: identity=identify(url)
        except ValueError as e:
            rejected.append({'csvLine':number,'reason':str(e)});continue
        if identity not in seen:
            board=identity[:2]
            if len(current)==batch_size or (board not in boards and len(boards)==20):
                batches.append({'jobUrls':current});current=[];boards=set()
            # Only upload a canonical public URL; strip tracking queries and fragments.
            from urllib.parse import urlsplit, urlunsplit
            p=urlsplit(url); clean=urlunsplit((p.scheme,p.netloc,p.path,'',''))
            seen[identity]={'batch':len(batches)+1,'inputIndex':len(current),'url':clean}
            current.append(clean);boards.add(board)
        mapping.append({'csvLine':number,**seen[identity]})
    if current:batches.append({'jobUrls':current})
    return {'batches':batches,'mapping':mapping,'rejected':rejected,
            'summary':{'sourceRows':len(mapping)+len(rejected),'uniqueChecks':len(seen),'batches':len(batches)}}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv');parser.add_argument('--column',required=True);parser.add_argument('--out',required=True)
    parser.add_argument('--batch-size',type=int,default=100,help='URLs per batch, 1-500 (default 100; cloud-tested workload)')
    parser.add_argument('--delimiter', choices=('comma', 'semicolon', 'tab'), default='comma',
                        help='Column separator used by your spreadsheet export (default: comma)')
    args=parser.parse_args(); source=pathlib.Path(args.csv)
    if source.stat().st_size>20_000_000:parser.error('CSV exceeds 20 MB')
    with source.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f, delimiter={'comma': ',', 'semicolon': ';', 'tab': '\t'}[args.delimiter])
        if not reader.fieldnames or args.column not in reader.fieldnames:parser.error('Named URL column is missing')
        if reader.fieldnames.count(args.column) != 1:parser.error('Named URL column is duplicated; give it a unique header')
        result=prepare(reader,args.column,args.batch_size)
    target=pathlib.Path(args.out);target.mkdir(parents=True,exist_ok=False)
    for n,batch in enumerate(result.pop('batches'),1):
        (target/f'input-{n:03}.json').write_text(json.dumps(batch,indent=2))
    (target/'manifest.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result['summary']))

if __name__=='__main__':main()
