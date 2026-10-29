import json,hashlib,pathlib,sys,datetime
B=pathlib.Path(__file__).resolve().parent.parent
S=pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
def h(b): return hashlib.sha256(b).hexdigest()
def j(x): return json.dumps(x,ensure_ascii=False,separators=(',',':')).encode()
def load(p): return json.loads(p.read_text())
def save(p,x):
 p.parent.mkdir(parents=True,exist_ok=True); assert not p.exists(),str(p)
 p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def identities():
 paths={'source':S,'rules':B.parents[1]/'glossary-rules.md','decisions':B/'decisions.json','protocol':pathlib.Path('/Users/antonkrutov/.codex/skills/vn-glossary-localize/references/GLOSSARY-REVIEW.md'),'launch':B/'cli-runs/parallel-language-1/launch.json'}
 return {k:{'path':str(p),'sha256':h(p.read_bytes())} for k,p in paths.items()}
cmd=sys.argv[1]
if cmd=='snapshot':
 name=sys.argv[2]; save(B/'review'/f'{name}.json',load(B/'candidate.json')); print(name,h((B/'candidate.json').read_bytes()))
elif cmd=='receipt':
 layer,dimension,name=sys.argv[2:5]; a,b=map(int,sys.argv[5:7]); findings=json.loads(sys.argv[7])
 source=load(S); target=load(B/'candidate.json')['entries']; refs=identities()
 rows=[{'id':s['id'],'sourceSemanticSha256':h(j({k:s[k] for k in ['id','term','meaning']})),'targetSemanticSha256':h(j(t))} for s,t in zip(source[a-1:b],target[a-1:b])]
 save(B/'review'/layer/f'{dimension}-{name}.json',{'kind':'actual-full-field-self-review-read-receipt','layer':layer,'independence':'self-review; same author and selected model','dimension':dimension,'fields':['term','meaning'],'sourceFieldsRead':['term','meaning'] if dimension=='fidelity' else [],'targetFieldsRead':['term','meaning'],'range':[a,b],'identities':refs,'candidateRawSha256':h((B/'candidate.json').read_bytes()),'entries':rows,'findings':findings,'unreadIds':[],'truncationGaps':[],'recordedAtUtc':datetime.datetime.now(datetime.timezone.utc).isoformat()})
 print(layer,dimension,name,len(rows),'recorded')
elif cmd=='checkpoint':
 obj={'sourceRawSha256':h(S.read_bytes()),'candidateRawSha256':h((B/'candidate.json').read_bytes()),'draftedIds':[x['id'] for x in load(B/'candidate.json')['entries']],'sourceActuallyReadIds':[x['id'] for x in load(S)],'reviewReceipts':[str(p.relative_to(B)) for p in sorted((B/'review').glob('layer*/*.json'))],'next':sys.argv[2],'identities':identities(),'stableMappings':{'Generator':'المولّد','Automaton':'آلة ذاتية','Hope':'الأمل','Discontent':'السخط','Motivation':'الحافز','The Arks':'الفُلك','Seedling Ark':'فُلك الشتلات','Prostheses':'أطراف اصطناعية','Prosthetics':'الأطراف التعويضية','Lord Craven':'اللورد كرافن'},'constraints':['Arabic only; no other locale read','Source metadata/order fixed','Authors with unestablished gender/pronouns retain neutral syntax; the two joint prosthetic-note authors retain plural voice','No model launches; selected openai/gpt-6.1-sol/high/priority','Two distinct full self-review layers; each fidelity and separately native; corrections require closure rereads in both layers']}
 p=B/'working/checkpoint.json'; p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n'); print('checkpoint saved')
