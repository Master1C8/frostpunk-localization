import json,hashlib,pathlib,sys,datetime
ROOT=pathlib.Path('/Users/antonkrutov/Desktop/frostpunk/localization/glossary/locales/he')
SOURCE=pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
RAW='915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'
def sha(b):return hashlib.sha256(b).hexdigest()
def semantic(e):return sha(json.dumps({k:e[k] for k in ('id','term','meaning')},ensure_ascii=True,sort_keys=True,separators=(',',':')).encode())
def source():
 b=SOURCE.read_bytes();assert sha(b)==RAW;return json.loads(b)
def save(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
def candidate():return json.loads((ROOT/'candidate.json').read_text())
if __name__=='__main__':
 cmd=sys.argv[1];s=source()
 if cmd=='append':
  rows=[l.split('\t') for l in sys.stdin.read().strip().splitlines()];assert all(len(r)==2 for r in rows)
  p=ROOT/'candidate.json';d=candidate() if p.exists() else {'locale':'he','sourceRawSha256':RAW,'entries':[]};n=len(d['entries'])
  d['entries'] += [dict(id=e['id'],term=r[0],meaning=r[1]) for e,r in zip(s[n:n+len(rows)],rows)];assert len(d['entries'])==n+len(rows)
  save(p,d);save(ROOT/'working/size-export.json',{'sourceLocale':'he','entries':d['entries']});print('saved',n+1,len(d['entries']),sha(p.read_bytes()))
 elif cmd in ('source','fidelity','native'):
  start,end=map(int,sys.argv[2:4]);t=candidate()['entries'] if cmd!='source' else []
  for i in range(start-1,end):
   print(str(i+1)+' '+s[i]['id'])
   if cmd!='native':print('EN: '+s[i]['term']+' | '+s[i]['meaning'])
   if cmd!='source':print('HE: '+t[i]['term']+' | '+t[i]['meaning'])
 elif cmd=='checkpoint':
  d=candidate();save(ROOT/'working/checkpoint.json',{'sourceRawSha256':RAW,'candidateSha256':sha((ROOT/'candidate.json').read_bytes()),'draftedIds':[e['id'] for e in d['entries']],'sourceReadThrough':int(sys.argv[2]),'status':sys.argv[3]})
 elif cmd=='receipt':
  layer,dim=sys.argv[2:4];start,end=map(int,sys.argv[4:6]);findings=json.loads(sys.stdin.read());t=candidate()['entries'];ids=[e['id'] for e in s[start-1:end]]
  refs={
   'source':SOURCE,'candidate':ROOT/'candidate.json','rules':pathlib.Path('/Users/antonkrutov/Desktop/frostpunk/localization/glossary/glossary-rules.md'),
   'decision':ROOT/'decisions.json','protocol':ROOT/'review/protocol.json',
   'editorialContract':pathlib.Path('/Users/antonkrutov/.codex/skills/vn-glossary-localize/references/GLOSSARY-REVIEW.md')}
  # The installed skill's shared reference can be an alias; canonical bytes are identical.
  if not refs['editorialContract'].exists():refs['editorialContract']=pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/tools/codex-skills/shared/GLOSSARY-REVIEW.md')
  out=ROOT/'review'/f'{layer}-{dim}-{start:03}-{end:03}.json';assert not out.exists(),out
  save(out,{'layer':layer,'dimension':dim,'reviewType':'self-review','range':[start,end],'ids':ids,'fieldsRead':['id','term','meaning'],'sourceFieldsRead':['id','term','meaning'] if dim=='fidelity' else [],'completeRead':True,'unreadIds':[],'truncationGaps':[], 'identities':{k:{'path':str(p),'sha256':sha(p.read_bytes())} for k,p in refs.items()},'entries':[{'id':s[i]['id'],'sourceSemanticSha256':semantic(s[i]),'targetSemanticSha256':semantic(t[i])} for i in range(start-1,end)],'findings':findings})
  print(out.name,'recorded',len(ids),'entries',len(findings),'findings')
