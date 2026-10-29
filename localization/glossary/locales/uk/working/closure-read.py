from pathlib import Path
import json,sys,hashlib,datetime
L=Path('localization/glossary/locales/uk');S=Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json'); R=Path('localization/glossary/glossary-rules.md');P=Path('/Users/antonkrutov/Desktop/SiteForMods/tools/codex-skills/shared/GLOSSARY-REVIEW.md'); a=json.loads((L/'working/closure.json').read_text());s=json.loads(S.read_bytes());t=json.loads((L/'candidate.json').read_bytes())['entries'];mode=sys.argv[1]
def h(b):return hashlib.sha256(b).hexdigest()
def sem(e):return h(json.dumps({k:e[k] for k in ['id','term','meaning']},ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
if len(sys.argv)==2:
 for n in a:
  print(n,s[n-1]['id'])
  if mode=='fidelity': print('EN:',s[n-1]['term'],'|',s[n-1]['meaning'])
  print('UK:',t[n-1]['term'],'|',t[n-1]['meaning'])
else:
 layer=sys.argv[2];f=L/'review'/f'{layer}-closure-{mode}.json';assert not f.exists()
 r={'reviewType':'self-review','layer':layer,'dimension':mode,'fieldsRead':['id','term','meaning'],'sourceFieldsRead':mode=='fidelity','targetFieldsRead':True,'reviewer':'openai/gpt-6.1-sol/high; same author','timestamp':datetime.datetime.now(datetime.timezone.utc).isoformat(),'sourceRawSha256':h(S.read_bytes()),'candidateFileSha256':h((L/'candidate.json').read_bytes()),'rulesSha256':h(R.read_bytes()),'decisionSha256':h((L/'decisions.json').read_bytes()),'protocolSha256':h(P.read_bytes()),'entries':[{'id':s[n-1]['id'],'sourceSemanticSha256':sem(s[n-1]),'targetSemanticSha256':sem(t[n-1])} for n in a],'unreadIds':[],'truncationGaps':[],'assessment':'Complete dependency closure reread after layer-1 corrections; no remaining finding in this dimension.'}
 f.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n');print(f)
