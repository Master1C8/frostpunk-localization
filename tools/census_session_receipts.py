#!/usr/bin/env python3
"""Verify approved census session model identity; collect bounded actual telemetry."""
from pathlib import Path
import argparse,datetime,json
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'localization/glossary/readiness/2026-10-29'
SESSION_ROOT=Path('/Users/antonkrutov/.codex/sessions/2026/10/29')
ROOT_SESSION='01a185c1-9c8c-7151-b7bf-ceef06b4c76e'
p=argparse.ArgumentParser();p.add_argument('--cohort',type=int,required=True);p.add_argument('--assignments',nargs='*');p.add_argument('--measure',action='store_true');args=p.parse_args()
dispatch_path=BASE/f'dispatch-{args.cohort:02d}.json'
if args.assignments:
    wanted={'/root/'+name for name in args.assignments};found=[]
    for file in SESSION_ROOT.glob('*.jsonl'):
        with file.open() as stream:
            try:meta=json.loads(next(stream))['payload']
            except (StopIteration,KeyError,json.JSONDecodeError):continue
            source=meta.get('source',{});spawn=source.get('subagent',{}).get('thread_spawn',{}) if isinstance(source,dict) else {}
            if spawn.get('agent_path') not in wanted:continue
            assert spawn.get('parent_thread_id')==ROOT_SESSION
            turn=None
            for line in stream:
                x=json.loads(line)
                if x['type']=='turn_context':turn=x['payload'];break
            assert meta.get('model_provider')=='openai' and turn and turn.get('model')=='gpt-6.1-sol' and turn.get('effort')=='high'
            found.append({'agent':spawn['agent_path'],'sessionId':meta['id'],'path':str(file),'provider':'openai','model':'gpt-6.1-sol','reasoning':'high','runtimeModelVerified':True})
    assert len(found)==len(wanted) and {a['agent'] for a in found}==wanted
    value={'actualModelVerification':found,'assignments':{name:list(map(int,name.removeprefix('census_').split('_'))) for name in args.assignments},'verifiedAtUtc':datetime.datetime.now(datetime.timezone.utc).isoformat()}
    if dispatch_path.exists():
        prior=json.loads(dispatch_path.read_text());assert prior['assignments']==value['assignments'];assert {a['sessionId'] for a in prior['actualModelVerification']}=={a['sessionId'] for a in found}
    else:dispatch_path.write_text(json.dumps(value,indent=2)+'\n')
    print('Actual model verified for: '+', '.join(args.assignments))
if args.measure:
    dispatch=json.loads(dispatch_path.read_text());measurements=[]
    def usage(file):
        last=None
        for line in file.open():
            x=json.loads(line)
            if x['type']=='event_msg' and x.get('payload',{}).get('type')=='token_count':last=x
        return None if last is None else {'cutoff':last['timestamp'],'usage':last['payload']['info']['total_token_usage']}
    for agent in dispatch['actualModelVerification']:
        observation=usage(Path(agent['path']));measurements.append({k:v for k,v in agent.items() if k!='path'}|({'status':'unknown'} if observation is None else observation))
    root_file=next(SESSION_ROOT.glob('*'+ROOT_SESSION+'.jsonl'));parent=usage(root_file);baseline=json.loads((BASE/'orchestration-baseline.json').read_text());assert parent
    delta={k:v-baseline['usage'].get(k,0) for k,v in parent['usage'].items()};report={'agents':measurements,'coordinatorCutoff':parent['cutoff'],'coordinatorMixedDelta':delta,'coordinatorBaseline':baseline['cutoffUtc'],'scope':'Cumulative shared census orchestration mixed with source review, decisions, reconciliation and Git work; exact orchestration-only share inseparable. Replaces prior cumulative coordinator deltas. Current reporting/later work unmeasured; cache and reasoning remain subsets, no monetary estimate.'}
    (BASE/f'usage-interim-{args.cohort:02d}.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report))
