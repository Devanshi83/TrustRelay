"""Reproducible synthetic smoke demo: python -m trustrelay.cli."""
import argparse,json
from .core import Network
from .demo import DEFAULT_TASK, DOCUMENTS, QUOTES
from .agents.analyst import batch_extract
from .providers import configured, extract_json

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--attack',choices=['all','impersonation','fake_reviews','bad_work'],default='all')
    p.add_argument('--live',action='store_true',help='Use configured models for initial task; synthetic data only.')
    p.add_argument('--check-live', action='store_true', help='Make one bounded synthetic extraction batch and report the actual provider and source accuracy; no keys printed.')
    args=p.parse_args()
    if args.check_live:
        if not configured():
            print('No live providers configured. Add keys to the local .env file first.')
            return 1
        try:
            quotes, meta = batch_extract(DOCUMENTS, extract_json)
        except RuntimeError as e:
            print(str(e))
            return 1
        expected = {q['id']: q for q in QUOTES}
        matches = sum(quotes.get(sid) == quote for sid, quote in expected.items())
        print(json.dumps({'provider':meta['provider'],'model':meta['model'],'fallbacks':meta['fallbacks'],'exact_source_matches':matches,'total_sources':len(expected),'passed':matches==len(expected)},indent=2))
        return int(matches != len(expected))
    n=Network(':memory:')
    try:
        r=n.run(DEFAULT_TASK,'live' if args.live else 'deterministic')
        print(json.dumps({'task_status':r['status'],'team':r['result'].get('team'),'decision':r['result'].get('decision',{}).get('winner'),'error':r['result'].get('error')},indent=2,ensure_ascii=False))
        if r['status']!='verified':return 1
        failures=[]
        for kind in (['impersonation','fake_reviews','bad_work'] if args.attack=='all' else [args.attack]):
            result=n.attack(kind)
            print(json.dumps({k:result[k] for k in ('attack','passed','before','after','detail')},indent=2,ensure_ascii=False))
            if not result['passed']:failures.append(kind)
        repair=n.recall(r['id'],'fern',99)
        out=repair['new_run']
        print(json.dumps({'recall_status':out['status'],'superseded':len(repair['affected']),'preserved':len(repair['preserved']),'winner':out['result'].get('decision',{}).get('winner')},indent=2,ensure_ascii=False))
        return int(bool(failures) or out['status']!='verified')
    finally:
        n.worker.shutdown(wait=True)
        n.db.close()
if __name__=='__main__':raise SystemExit(main())
