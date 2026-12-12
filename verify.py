"""Check the Sentry CLI trace exports against the model run. No network or credentials."""
import json
import sys
from pathlib import Path
from datetime import datetime
from statistics import median
import csv

def check(folder):
    runs=json.loads((folder/'live.js').read_text(encoding='utf-8-sig').strip()[12:-1])
    assert len(runs)==len(set(r['trace'] for r in runs))==10
    records=[]
    for r in runs:
        trace=json.loads((folder/(r['trace']+'.json')).read_text(encoding='utf-8-sig'))
        assert trace['traceId']==r['trace']
        root,=trace['spans']
        assert root['op']=='gen_ai.invoke_agent'
        assert root['data']['experiment.case']==r['case']
        assert root['data']['experiment.variant']==r['variant']
        assert root['data']['gen_ai.conversation.id']==r['conversation']
        spans={s['span_id']:s for s in root['children']}
        assert set(spans)=={e['id'] for e in r['events']}
        tokens=0
        for event in r['events']:
            child=spans[event['id']]
            assert child['parent_span_id']==root['span_id']
            data=child['data']
            if event['name']=='chat':
                assert child['op']=='gen_ai.chat'
                for part in ('input','output'):
                    n=int(data['gen_ai.usage.'+part+'_tokens'])
                    assert n==event[part]
                    tokens+=n
                assert data['rail.pick']==event['result']
            else:
                assert child['op']=='gen_ai.execute_tool'
                assert data['gen_ai.tool.name']==event['name']
                assert json.loads(data['gen_ai.tool.call.result'])==event['result']
                assert json.loads(data['gen_ai.tool.call.arguments'])==event['args']
        assert tokens==r['tokens']
        arrival=datetime.fromisoformat(r['arrival']).timestamp()
        gaps={t['id']:(datetime.fromisoformat(t['depart']).timestamp()-arrival)/60 for t in r['rows']}
        best=min(n for n in gaps.values() if n>=30)
        held=r['events'][-1]['args']['train']
        assert r['events'][-1]['result']['accepted']
        delay=int(gaps[held]-best)
        assert delay==r['delay'] and held==r['held']
        records.append(dict(case=r['case'],variant=r['variant'],trace=r['trace'],spans=trace['spanCount'],
            duration_ms=round(trace['duration'],2),tokens=tokens,held=held,lost_minutes=delay))
    for v in ['wall','instant']:
        g=[r for r in records if r['variant']==v]
        print(v,len(g),'runs,',sum(r['tokens'] for r in g),'tokens, median',median(r['duration_ms'] for r in g),'ms')
    with open('docs/proof/verified.csv','w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=records[0].keys())
        w.writeheader()
        w.writerows(records)
    print('Verified',sum(r['spans'] for r in records),'spans, including every call and tool result.')

if __name__=='__main__':
    check(Path(sys.argv[1]))

