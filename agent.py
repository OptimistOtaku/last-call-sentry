"""Last Call. All trains and holds are fictional. All inference is local."""
import argparse
import json
import os
import statistics
import time
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import sentry_sdk as sdk
from sentry_sdk.transport import Transport
from sentry_sdk import logger

MODEL = 'llama3.2:1b'
HOST = os.getenv('LAST_CALL_HOST', 'http://127.0.0.1:11434')
UTC = timezone.utc
MINIMUM = 30
# Fixtures are defined on an absolute timeline. The oracle never uses local subtraction.
CASES = {
    'Spring forward': ('America/New_York', '2026-03-08T06:50Z', [20, 45, 90]),
    'Fall back': ('America/New_York', '2026-11-01T05:50Z', [40, 95, 120]),
    'Half-hour shift': ('Australia/Lord_Howe', '2026-10-03T15:20Z', [20, 45, 90]),
    'Ordinary night': ('America/New_York', '2026-03-15T05:50Z', [20, 45, 90]),
    'Exact boundary': ('Asia/Kolkata', '2026-12-11T18:20Z', [29, 30, 60]),
}
dump = lambda x: json.dumps(x, separators=(',', ':'))
clock = time.perf_counter
captured = []

class Recorder(Transport):
    """Local only. No DNS or HTTP requests to Sentry."""
    def capture_envelope(self, envelope):
        for item in envelope.items:
            captured.append((item.type, item.get_bytes().decode('utf8')))

def fixtures(case):
    zone, iso, times = CASES[case]
    tz = ZoneInfo(zone)
    start = datetime.fromisoformat(iso)
    arrival = start.astimezone(tz)
    return arrival, {k:(start + timedelta(minutes=n)).astimezone(tz)
                     for k,n in zip('ABC',times)}

def gap(arrival, departure, fixed):
    if fixed:
        arrival, departure = arrival.astimezone(UTC), departure.astimezone(UTC)
    return int((departure - arrival).total_seconds() // 60)

def ollama(messages, choices):
    schema = {'type':'object','properties':{'train':{'type':'string','enum':choices}},
              'required':['train'],'additionalProperties':False}
    body = dict(model=MODEL, messages=messages, stream=False, format=schema,
                options=dict(temperature=0, seed=42, num_predict=32, num_ctx=2048))
    if os.getenv('RAIL_LOW_MEMORY'):
        body['options'].update(use_mmap=True,num_gpu=0,num_batch=16,num_thread=3,num_ctx=512)
    req = urllib.request.Request(HOST+'/api/chat', dump(body).encode(), {'Content-Type':'application/json'})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)

def message(role, content):
    return {'role':role, 'parts':[{'type':'text','content':content}]}

def run(case, fixed, rep):
    variant = 'instant' if fixed else 'wall'
    arrival, trains = fixtures(case)
    # Independent ticket desk checks POSIX seconds.
    real = {k:int((t.timestamp()-arrival.timestamp())/60) for k,t in trains.items()}
    expected = next(k for k,v in real.items() if v>=MINIMUM)
    cid = 'last-call-'+uuid.uuid4().hex[:12]
    sdk.new_trace()
    sdk.get_current_scope().set_conversation_id(cid)
    events = []
    attr = {'gen_ai.agent.name':'Last Call','gen_ai.provider.name':'ollama',
            'gen_ai.conversation.id':cid, 'experiment.case':case, 'experiment.variant':variant,
            'experiment.repeat':rep}
    def span(op, name, extra):
        return sdk.start_span(name=op+' '+name, attributes={**attr,'sentry.op':'gen_ai.'+op,
                              'gen_ai.operation.name':op, **extra})
    def tool(name, args, func):
        start = clock()
        with span('execute_tool',name,{'gen_ai.tool.name':name,'gen_ai.tool.call.arguments':dump(args),
                                       'gen_ai.tool.call.id':cid+str(len(events))}) as s:
            result = func()
            s.set_attribute('gen_ai.tool.call.result',dump(result))
            if 'accepted' in result:
                s.set_attribute('rail.accepted',result['accepted'])
            else:
                s.set_attribute('rail.candidates',len(result))
                s.set_attribute('rail.first_train',result[0]['id'] if result else 'none')
            events.append(dict(name=name, args=args, result=result, ms=(clock()-start)*1000,id=s.span_id))
            return result
    request = 'I need at least 30 minutes to transfer. Hold the earliest eligible train.'
    system = 'Pick the FIRST train from the eligible list, already sorted by departure. Return its letter as JSON.'
    history = [{'role':'system','content':system},{'role':'user','content':request}]
    start_run = clock()
    with span('invoke_agent','Last Call',{'gen_ai.request.model':MODEL,
              'gen_ai.input.messages':dump([message('user',request)])}) as root:
        rows = [dict(id=k,depart=v.isoformat(),minutes=gap(arrival,v,fixed),elapsed=real[k])
                for k,v in trains.items()]
        options = tool('find_connections',{'arrival':arrival.isoformat(),'min_minutes':MINIMUM,
                       'zone':CASES[case][0]},lambda:[
            {k:r[k] for k in ('id','depart','minutes')} for r in rows if r['minutes']>=MINIMUM])
        held = None
        while options:
            history.append(dict(role='user',content='Eligible trains in order: '+dump(options)))
            t = clock()
            with span('chat',MODEL,{'gen_ai.request.model':MODEL,'gen_ai.request.temperature':0.0,
                      'gen_ai.system_instructions':system,
                      'gen_ai.input.messages':dump([message(m['role'],m['content']) for m in history[1:]])}) as chat:
                reply = ollama(history,[o['id'] for o in options])
                raw = reply['message']['content']
                pick = json.loads(raw)['train']
                if pick not in [o['id'] for o in options]:
                    raise ValueError('Model selected an unavailable train')
                pin, pout = reply['prompt_eval_count'],reply['eval_count']
                chat.set_attributes({'gen_ai.response.model':reply['model'],
                    'gen_ai.output.messages':dump([message('assistant',raw)]),
                    'gen_ai.usage.input_tokens':pin,'gen_ai.usage.output_tokens':pout,
                    'gen_ai.usage.total_tokens':pin+pout,'rail.pick':pick})
                events.append(dict(name='chat',input=pin,output=pout,result=pick,
                              ms=(clock()-t)*1000,id=chat.span_id))
            check = tool('hold_train',{'train':pick},lambda:dict(accepted=real[pick]>=MINIMUM,
                         elapsed=real[pick],minimum=MINIMUM))
            if check['accepted']:
                held = pick
                break
            history.extend([dict(role='assistant',content=raw),
                            dict(role='user',content='Hold rejected: '+dump(check)+'. Try again.')])
            options = [o for o in options if o['id']!=pick]
        delay = real[held]-real[expected] if held else None
        root.set_attributes({'rail.optimal':held==expected,'rail.delay_minutes':delay if held else -1,
            'rail.rejections':sum(e['name']=='hold_train' and not e['result']['accepted'] for e in events),
            'gen_ai.output.messages':dump([message('assistant','Held '+str(held))])})
        result = dict(case=case, zone=CASES[case][0], variant=variant, repeat=rep, arrival=arrival.isoformat(),
            rows=rows,held=held,expected=expected,delay=delay,events=events,trace=root.trace_id,
            conversation=cid,ms=(clock()-start_run)*1000,
            tokens=sum(e.get('input',0)+e.get('output',0) for e in events))
    print(case,variant,held,expected,result['tokens'],round(result['ms']),result['trace'])
    return result

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--send',action='store_true')
    parser.add_argument('--repeat',type=int,default=3)
    parser.add_argument('--case',choices=list(CASES),action='append',help='Repeat to select specific timetables')
    parser.add_argument('--output',type=Path,default=Path('demo/runs.js'))
    args=parser.parse_args()
    if args.repeat<1: parser.error('positive repeat count required')
    if args.send and not os.getenv('SENTRY_DSN'): parser.error('Set SENTRY_DSN for live runs')
    environment = os.getenv('LAST_CALL_ENV','challenge') if args.send else 'offline'
    sdk.init(dsn=os.environ['SENTRY_DSN'] if args.send else 'https://local@example.invalid/1',
             transport=None if args.send else Recorder, default_integrations=False,
             environment=environment,release='last-call@1.0.0',
             traces_sample_rate=0.1 if environment=='production' else 1.0,server_name="last-call")
    ollama([{'role':'user','content':'Warm up. Choose A.'}],['A'])
    results=[]
    for rep in range(args.repeat):
        for i,case in enumerate(CASES):
            if args.case and case not in args.case:
                continue
            first=bool((rep+i)%2)
            for fixed in [first,not first]:
                results.append(run(case,fixed,rep+1))
                if args.send:
                    logger.info('Last Call completed {case} in {variant} mode',case=case,variant=results[-1]['variant'])
                    sdk.flush(timeout=15)
    sdk.flush(timeout=20)
    assert len({r['trace'] for r in results})==len(results)
    if not args.send:
        payload='\n'.join(content for typ,content in captured)
        spans = [s for typ,content in captured if typ=='span' for s in json.loads(content)['items']]
        for r in results:
            batch = [s for s in spans if s['trace_id']==r['trace']]
            parent, = [s for s in batch if s.get('is_segment')]
            assert {s['span_id'] for s in batch if s.get('parent_span_id')==parent['span_id']}=={e['id'] for e in r['events']}
        print('SDK envelopes',len(captured),set(t for t,c in captured))
        assert all(r['trace'] in payload and all(e['id'] in payload for e in r['events']) for r in results)
        assert all(k in payload for k in ['gen_ai.chat','gen_ai.usage.input_tokens',
            'gen_ai.usage.output_tokens','gen_ai.execute_tool','gen_ai.invoke_agent'])
    args.output.write_text('window.RUNS='+dump(results)+';\n',encoding='utf8')
    for v in ['wall','instant']:
        group=[r for r in results if r['variant']==v]
        print(v,'tokens',sum(r['tokens'] for r in group),'median ms',statistics.median(r['ms'] for r in group),
              'optimal',sum(r['held']==r['expected'] for r in group),'/',len(group))

if __name__=='__main__':
    try:
        main()
    except Exception as exc:
        sdk.capture_exception(exc)
        sdk.flush(timeout=15)
        raise


