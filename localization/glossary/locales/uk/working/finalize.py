import hashlib,json,pathlib,datetime
P=pathlib.Path('/Users/antonkrutov/Desktop/frostpunk/localization/glossary/locales/uk')
S=pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
RAW='915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'
FP='d9711eb4acad4d75fdac1bdfcd32f99a09be0ef04eac945ac1840ecf712fa48a'
def sha(b):return hashlib.sha256(b).hexdigest()
def filehash(p):return sha(p.read_bytes())
def read(p):return json.loads(p.read_text())
def save(rel,obj):
 p=P/rel
 with p.open('x') as f:json.dump(obj,f,ensure_ascii=False,indent=2);f.write('\n')
def sem(e):return sha(json.dumps({k:e[k] for k in ('id','term','meaning')},ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
assert filehash(S)==RAW
source=read(S);candidate=read(P/'candidate.json');target=candidate['entries']
assert set(candidate)=={'locale','sourceRawSha256','entries'} and candidate['locale']=='uk' and candidate['sourceRawSha256']==RAW
assert len(source)==len(target)==316
assert [e['id'] for e in source]==[e['id'] for e in target]
assert len({e['id'] for e in target})==316
assert all(set(e)=={'id','term','meaning'} and all(isinstance(e[k],str) and e[k].strip() for k in e) for e in target)
ids=[e['id'] for e in target];sm={e['id']:sem(e) for e in source};tm={e['id']:sem(e) for e in target}
ch=filehash(P/'candidate.json');now=datetime.datetime.now(datetime.timezone.utc).isoformat()
base=read(P/'review/layer-2/fidelity-001-064.json')
identities={k:base[k] for k in ('sourceRawSha256','rulesSha256','decisionSha256','protocolSha256')}
assert filehash(P/'decisions.json')==identities['decisionSha256']
assert filehash(P.parents[1]/'glossary-rules.md')==identities['rulesSha256']
assert filehash(pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/tools/codex-skills/shared/GLOSSARY-REVIEW.md'))==identities['protocolSha256']
common={'reviewType':'self-review','reviewer':'openai/gpt-6.1-sol/high; same author; not independent','timestamp':now,'candidateFileSha256':ch,**identities}
old=read(P/'review/layer-1-findings.json');closure_ord=read(P/'working/closure.json');closure={ids[n-1] for n in closure_ord}
assert len(old['findings'])==17 and len(closure)==61
for f in old['findings']:
 e=target[ids.index(f['id'])]
 assert all(e[k]==v for k,v in f['correction'].items())
assert {f['id'] for f in old['findings']}<=closure
save('review/layer-1-adjudication.json',{**common,'layer':'layer-1','historicalFindingsRecord':{'path':'layer-1-findings.json','sha256':filehash(P/'review/layer-1-findings.json')},'status':'all-17-resolved','correctionBatchCount':1,'resolutions':[{'id':f['id'],'status':'corrected-and-dependency-closure-reread','targetSemanticSha256':tm[f['id']]} for f in old['findings']],'dependencyClosureIds':[i for i in ids if i in closure],'dimensionsReread':['fidelity','native'],'closureReceipts':['layer-1-closure-fidelity.json','layer-1-closure-native.json'],'remainingFindings':[],'unreadIds':[],'truncationGaps':[]})
save('review/layer-2-findings.json',{**common,'layer':'layer-2','status':'clean','coverage':{'fidelity':316,'native':316},'readMethod':'Fresh complete English/Ukrainian term-and-meaning comparison in five bounded batches; separate complete Ukrainian-only term-and-meaning traversal in five bounded batches. Both dimensions completed before adjudication.','findings':[],'assessment':{'fidelity':'No new objective defect. Rechecked role and personal identity, established versus unknown pronouns, joint voice and kinship agency; scenario distinctions and qualifications; population classes; resource, building, law and ability functions; medical and food distinctions; all six ordered temperature states.','native':'No new objective defect in complete Ukrainian terms and meanings. Rechecked idiom, inflection, grammar, agreement, title construction and neutral descriptions of unidentified people. Valid variants retained without taste-only polishing.'},'correctionBatchCount':0,'remainingFindings':[],'unreadIds':[],'truncationGaps':[]})
# Select each current receipt by semantic identity, never by structural counts alone.
layer_links=[]
for layer in ('layer-1','layer-2'):
 dims={}
 for dimension in ('fidelity','native'):
  selected={};refs=[]
  receipts=sorted((P/'review'/layer).glob(dimension+'-*.json'))
  if layer=='layer-1':receipts.append(P/('review/layer-1-closure-'+dimension+'.json'))
  for rp in receipts:
   r=read(rp);assert r['dimension']==dimension and not r['unreadIds'] and not r['truncationGaps']
   assert all(r[k]==v for k,v in identities.items())
   assert r['targetFieldsRead'] and (r['sourceFieldsRead']==(dimension=='fidelity'))
   rel=str(rp.relative_to(P/'review'));isclosure='closure-' in rp.name
   retained=[]
   for e in r['entries']:
    i=e['id'];assert e['sourceSemanticSha256']==sm[i]
    if layer=='layer-1' and ((i in closure)!=isclosure):continue
    assert e['targetSemanticSha256']==tm[i]
    assert i not in selected
    selected[i]={'id':i,'receipt':rel,'sourceSemanticSha256':sm[i],'targetSemanticSha256':tm[i],'coverage':'post-correction-reread' if isclosure else ('retained-unchanged' if layer=='layer-1' else 'fresh-layer-2-read')}
    retained.append(i)
   refs.append({'path':rel,'sha256':filehash(rp),'selectedCurrentIds':retained})
  assert set(selected)==set(ids)
  dims[dimension]={'count':316,'retainedUnchangedCount':255 if layer=='layer-1' else 0,'postCorrectionRereadCount':61 if layer=='layer-1' else 0,'freshLayerReadCount':316 if layer=='layer-2' else 0,'receipts':refs,'currentCoverage':[selected[i] for i in ids]}
 rel='review/'+layer+'-current.json'
 save(rel,{**common,'layer':layer,'status':'complete-clean-current','dimensions':dims,'adjudication':'layer-1-adjudication.json' if layer=='layer-1' else 'layer-2-findings.json','remainingFindings':[],'unreadIds':[],'truncationGaps':[]})
 layer_links.append({'layer':layer,'path':rel,'sha256':filehash(P/rel),'fidelityCount':316,'nativeCount':316,'status':'complete-clean-current'})
notes={
 'locale':'uk','status':'complete-candidate-for-root-integration','source':{'path':str(S),'rawSha256':RAW,'cliParsedFingerprint':FP,'entries':316,'scope':'Existing approved fixed 316 entries only; whole-game roster expansion and other localization gates deferred by owner.'},
 'authorship':{'method':'Direct translation from approved English by this task author; no other locale or pivot translation used. Scripts only serialize, preserve order, hash, count and validate.','model':'openai/gpt-6.1-sol','reasoning':'high','priority':'requested; service-tier telemetry unavailable in task metadata','reviews':'Two distinct full editorial self-review layers by the same author, each with full bilingual fidelity traversal and separate full Ukrainian native-language traversal. No independence claimed.'},
 'candidateFileSha256':ch,'rulesSha256':identities['rulesSha256'],'decisionSha256':identities['decisionSha256'],'protocolSha256':identities['protocolSha256'],
 'editorialRules':[
  'Concise natural Ukrainian; preserve every source qualification, uncertainty, actor, agency and scenario distinction. No invented biography, etymology or pronouns.',
  'Use the owner-approved лорд Крейвен exactly in dictionary form, with ordinary Ukrainian inflection in context. Preserve personal-name identity and use natural local forms.',
  'Keep unknown gender/pronouns explicit and neutral. Grammatical gender of особа does not establish the person’s gender. Preserve established pronoun evidence and joint plural voice.',
  'Distinguish named population classes from generic people; resources from construction stages; laws from the buildings or abilities they enable; similarly named scenario-specific entities.',
  'Preserve kinship and agency, including the engineer husband in the anonymous newspaper-letter entry. Preserve co-authored plural voice for the prosthesis-related note.',
  'Preserve ordered temperature states and their source effects without adding a diagnosis or claiming runtime behavior.',
  'Keep HM unexpanded in HM «Резолюшн»; distinguish this vessel from «Рішучий» and «Праведний».',
  'Retain valid Ukrainian variants unless fidelity, idiom, grammar or agreement requires correction; avoid taste-only polishing.'
 ],
 'stableMappings':{
  'roles':{'Captain':'Капітан','Boss':'Начальник','Foreman':'Бригадир'},
  'classes':{'Workers':'Робітники','Engineers':'Інженери','Convicts':'Засуджені','Citizens':'Містяни','Amputees':'Люди з ампутаціями','Foragers':'Здобувачі харчів','Scouts':'Розвідники'},
  'places':{'Frostland':'Крижані землі','Winterhome':'Вінтергом','New London':'Новий Лондон'},
  'systems':{'Order':'Порядок','Faith':'Віра','Purpose':'Мета','Hope':'Надія','Discontent':'Невдоволення','Motivation':'Мотивація','Obedience':'Покора','Devotion':'Відданість'},
  'resourceAndStageDistinctions':{'Steam Core':'Парове осердя','Core':'Ядро','Steam Pumps':'Парові насоси','Tower Pumps':'Баштові насоси','Raw Food':'Сирі продукти','Food Rations':'Харчові пайки','Prostheses':'Протези','Prosthetics law':'Протезування'},
  'orderedTemperatureStates':['Комфортно','Придатно для життя','Прохолодно','Холодно','Дуже холодно','Морозно']
 },
 'termMappings':[{'id':e['id'],'term':e['term']} for e in target],
 'reviewHistory':{'layer1':'17 findings collected after full assigned layer; one correction batch; dependency closure of 61 reread in both dimensions, retaining 255 unchanged receipts per dimension.','layer2':'Fresh full current 316-entry fidelity and separate native traversals; zero new findings or corrections.','finalCoverage':'review/final-coverage.json'},
 'size':{'report':'working/size-final.json','tokenizer':'o200k_base','compactCanonicalSchemaTokens':14860,'prettyPrintedExportTokens':18660,'interpretation':'Local project CLI text size, not request usage or billed tokens. Advisory size warning retained; required facts preserved.'},
 'boundaries':'No publication, canonical master merge, source modification, runtime/font/game testing, deployment or Git mutation. Root owns integration.',
 'remainingFindings':[]
}
save('author-notes.json',notes)
size=read(P/'working/size-final.json');export=read(P/'working/size-export.json')
assert export=={'sourceLocale':'uk','entries':target}
assert size['artifact']['sha256']==filehash(P/'working/size-export.json')
save('review/final-coverage.json',{**common,'locale':'uk','sourceCliParsedFingerprint':FP,'status':'complete-clean-current','entryCount':316,'sourceOrderPreserved':True,'layers':layer_links,'authorNotes':{'path':'author-notes.json','sha256':filehash(P/'author-notes.json')},'coveragePolicy':'Each layer separately covers complete terms and meanings for all 316 entries in bilingual fidelity and target-only native dimensions. Layer-1 retention requires matching source/target semantic hashes and exclusion of the 61-entry dependency closure; that closure has new full rereads in both dimensions. Layer 2 is entirely fresh on the current candidate.','structuralChecks':'Exact IDs, order, count, candidate keys, nonempty strings, source hash, current receipt semantic identities and size-export equivalence passed. Structural checks do not establish editorial quality; actual self-review read receipts supply that coverage.','unreadIds':[],'truncationGaps':[],'remainingFindings':[],'runtimeAcceptance':'outside this standalone glossary task'})
checkpoint=read(P/'working/checkpoint.json');checkpoint.update({'candidateSha256':ch,'sourceReadIds':ids,'draftedIds':ids,'layer1':{'fidelity':316,'native':316,'corrections':17,'dependencyClosureReread':61,'retainedUnchangedPerDimension':255,'status':'complete-clean-current'},'layer2':{'fidelity':316,'native':316,'corrections':0,'status':'complete-clean-current'},'remaining':[],'finalCoverage':'review/final-coverage.json','authorNotes':'author-notes.json'})
(P/'working/checkpoint.json').write_text(json.dumps(checkpoint,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'entries':316,'candidateSha256':ch,'layer1':{'fidelity':316,'native':316,'retained':255,'reread':61},'layer2':{'fidelity':316,'native':316,'fresh':316},'remainingFindings':0,'compactTokens':size['reference']['tokens']},indent=2))
