"""Serialize provenance and verify structural/receipt coverage; does not perform editorial review."""
import hashlib
import json
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parent.parent
SOURCE=Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
RAW='915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'
FINGERPRINT='d9711eb4acad4d75fdac1bdfcd32f99a09be0ef04eac945ac1840ecf712fa48a'
def fh(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def semantic(value): return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def load(path): return json.loads(path.read_text())
def write_new(path,value):
 with path.open('x') as f: f.write(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
def link(path): return {'path':str(path.relative_to(ROOT)),'sha256':fh(path)}
now=datetime.now(timezone.utc).isoformat()
assert fh(SOURCE)==RAW
s=load(SOURCE); c=load(ROOT/'candidate.json'); ts=c['entries']
assert set(c)=={'locale','sourceRawSha256','entries'} and c['locale']=='cs' and c['sourceRawSha256']==RAW
assert len(s)==len(ts)==316
assert [e['id'] for e in s]==[e['id'] for e in ts]
assert len({e['id'] for e in ts})==316
for t in ts:
 assert set(t)=={'id','term','meaning'}
 for field in ('term','meaning'):
  assert isinstance(t[field],str) and t[field].strip()==t[field] and t[field]
  assert unicodedata.normalize('NFC',t[field])==t[field]
  assert not any(unicodedata.category(ch)=='Cc' or ch in '\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069' for ch in t[field])
assert ts[2]['term']=='lord Craven'
assert load(ROOT/'working/size-export.json')=={'sourceLocale':'cs','entries':ts}
size=load(ROOT/'working/size-final.json')
assert size['artifact']['sha256']==fh(ROOT/'working/size-export.json')
identities={'sharedSourceRules':fh(Path('/Users/antonkrutov/Desktop/frostpunk/localization/glossary/glossary-rules.md')),'decisions':fh(ROOT/'decisions.json'),'protocol':fh(ROOT/'working/review-protocol.json')}
contract_paths={
 'workstationProjectInstructions':'/Users/antonkrutov/Desktop/frostpunk/AGENTS.md',
 'masterInstructions':'/Users/antonkrutov/Desktop/SiteForMods/AGENTS.md',
 'masterWorkflowInstructions':'/Users/antonkrutov/.codex/instructions/sitefor-mods.md',
 'skill':'/Users/antonkrutov/.codex/skills/vn-glossary-localize/SKILL.md',
 'common':'/Users/antonkrutov/.codex/skills/vn-glossary-localize/references/COMMON.md',
 'workflow':'/Users/antonkrutov/.codex/skills/vn-glossary-localize/references/WORKFLOW.md',
 'characters':'/Users/antonkrutov/.codex/skills/vn-glossary-localize/references/CHARACTERS.md',
 'reviewContract':'/Users/antonkrutov/.codex/skills/vn-glossary-localize/references/GLOSSARY-REVIEW.md',
 'handoff':'/Users/antonkrutov/.codex/skills/vn-glossary-localize/references/HANDOFF.md',
 'editorialWorkflow':'/Users/antonkrutov/Desktop/SiteForMods/docs/GLOSSARY-WORKFLOW.md'}
contracts={k:{'path':v,'sha256':fh(Path(v))} for k,v in contract_paths.items()}
reviewer={'provider':'openai','model':'gpt-6.1-sol','reasoning':'high','serviceTier':'priority'}
l2={'schemaVersion':1,'layer':'L2','kind':'editorial self-review','reviewer':reviewer,'completedAt':now,'sourceRawSha256':RAW,'targetRawSha256':fh(ROOT/'candidate.json'),'identities':identities,'dimensions':{'fidelity':{'completeEntryCount':316,'findings':[]},'native':{'completeEntryCount':316,'findings':[]}},'observations':['Read all complete English and Czech terms/meanings for source facts, concept uses, agency, qualifications and uncertain identities.','Separately read all complete Czech terms/meanings for idiom, agreement, inflection and punctuation.','Confirmed the five L1 corrections in the current full candidate; no new material issue found.','Retained valid variants rather than making preference-only edits.'],'correctionBatch':None,'unreadIds':[],'truncationGaps':[],'unresolvedFindings':[],'status':'clean'}
write_new(ROOT/'review/L2-findings.json',l2)
closure=set(load(ROOT/'review/L1-correction-batch.json')['dependencyClosureIds'])
all_ids=[e['id'] for e in ts]
layers=[]
for layer in ('L1','L2'):
 dimensions={}
 for dim in ('fidelity','native'):
  selected={}; receipt_links=[]
  for a,b in ((1,64),(65,128),(129,192),(193,256),(257,316)):
   rp=ROOT/f'review/{layer}-{dim}-{a:03d}-{b:03d}-initial.json'
   r=load(rp); receipt_links.append(link(rp))
   assert r['layer']==layer and r['dimension']==dim and r['identities']==identities
   assert r['sourceRawSha256']==RAW and r['sourceParsedFingerprint']==FINGERPRINT
   assert not r['unreadIds'] and not r['truncationGaps']
   assert r['fieldsRead']==(['source.term','source.meaning','target.term','target.meaning'] if dim=='fidelity' else ['target.term','target.meaning'])
   for row in r['rows']:
    if layer=='L1' and row['id'] in closure: continue
    assert row['id'] not in selected
    selected[row['id']]={**row,'receipt':str(rp.relative_to(ROOT)),'coverageKind':'retained unchanged' if layer=='L1' else 'new complete layer read'}
  if layer=='L1':
   rp=ROOT/f'review/L1-{dim}-closure-correction-1.json'; r=load(rp); receipt_links.append(link(rp))
   assert r['identities']==identities and r['targetRawSha256']==fh(ROOT/'candidate.json')
   assert {x['id'] for x in r['rows']}==closure and not r['unreadIds'] and not r['truncationGaps']
   for row in r['rows']:
    assert row['id'] not in selected
    selected[row['id']]={**row,'receipt':str(rp.relative_to(ROOT)),'coverageKind':'new correction dependency-closure reread'}
  assert set(selected)==set(all_ids)
  rows=[]
  for pos,(source,target) in enumerate(zip(s,ts),1):
   row=selected[target['id']]
   assert row['position']==pos
   assert row['sourceSemanticSha256']==semantic({k:source[k] for k in ('id','term','meaning')})
   assert row['targetSemanticSha256']==semantic(target)
   rows.append(row)
  dimensions[dim]={'count':316,'retainedCount':293 if layer=='L1' else 0,'newCount':23 if layer=='L1' else 316,'retainedIds':[x for x in all_ids if layer=='L1' and x not in closure],'newIds':[x for x in all_ids if layer=='L2' or x in closure],'receipts':receipt_links,'rows':rows,'unreadIds':[],'truncationGaps':[],'status':'clean'}
 coverage={'schemaVersion':1,'layer':layer,'kind':'editorial self-review, not independent review','reviewer':reviewer,'sourceRawSha256':RAW,'sourceParsedFingerprint':FINGERPRINT,'targetRawSha256':fh(ROOT/'candidate.json'),'identities':identities,'upstreamContracts':contracts,'dimensions':dimensions,'findings':link(ROOT/f'review/{layer}-findings.json'),'unresolvedFindings':[],'status':'clean'}
 if layer=='L1': coverage['correctionBatch']=link(ROOT/'review/L1-correction-batch.json')
 path=ROOT/f'review/{layer}-current-coverage.json'; write_new(path,coverage); layers.append(link(path))
notes={
 'schemaVersion':1,'locale':'cs','status':'complete standalone fixed-roster candidate','source':{'path':str(SOURCE),'rawSha256':RAW,'parsedFingerprint':FINGERPRINT,'entries':316,'direction':'Approved English directly to Czech; no pivot language or other locale input'},
 'candidate':link(ROOT/'candidate.json'),'author':reviewer,'modelSelectionEvidence':link(ROOT/'cli-runs/parallel-language-1/launch.json'),
 'authorship':'Every Czech term and meaning authored and edited by this direct task model. Scripts only preserved identity/order, serialized manually authored text, measured size and checked hashes/structure/coverage.',
 'scope':'Existing 316 entries only, as explicitly directed by the owner. No roster expansion, full-game translation, runtime/font/game testing, publication or deployment.',
 'identities':identities,'upstreamContracts':contracts,
 'rules':[
 'Use concise standard Czech with natural declension and agreement. Referenced glossary labels retain their recognizable initial capitals; inflect them naturally in sentences.',
 'Apply the exact approved lord Craven form. Use ordinary Czech inflection in context, not a new Czech name or invented etymology.',
 'Retain personal identity. Euphemia/Effie MacLachlanová uses natural Czech surname morphology; established Czech classical forms Héfaistos and Prométheus preserve the named transports. Preserve transport names Endurance, Righteous, Resolute and HM Resolution.',
 'Preserve explicit he/him and she/her evidence, kinship, author/recipient agency and scenario-specific identities. Unknown gender/pronouns remain explicitly unestablished; use person-based or impersonal constructions rather than infer identity from names.',
 'Keep Eleanor Owens and Francis Baker as joint authors with a shared plural voice. Neutral name constructions do not establish grammatical gender for either person.',
 'Distinguish Captain, Boss and appointed Foreman; base-game and Last Autumn explicit masculine evidence does not assign gender to every scenario leader.',
 'Preserve population classes, ordinary versus named faction uses, resources versus construction stages, items versus laws, buildings versus enabling laws/abilities, and scenario-specific functions.',
 'Preserve uncertainty about alleged weapons, first-Generator claims and presumed note authors; do not convert source beliefs into facts.',
 'Preserve complete ordered temperature and research-tier relationships. Use standard Czech quotation marks „…“. No display-only bidi controls are needed.'
 ],
 'stableConceptGroups':{},
 'review':{'kind':'Two distinct full editorial self-review layers; no claim of independence','layers':layers,'L1':'Five corrected entries in one adjudicated batch, followed by actual complete reread of the 23-entry dependency closure in both dimensions; retained 293 unchanged rows per dimension.','L2':'All 316 entries read anew in both dimensions on the corrected candidate; no further material findings.','unresolvedFindings':[]},
 'size':{'report':link(ROOT/'working/size-final.json'),'referenceTokens':size['reference']['tokens'],'meaningTokensDiagnostic':size['meanings']['tokens'],'notice':size['notice'],'disposition':'Largest descriptions and repeated instructions were read during editorial review. Required identity evidence, qualifications and functional distinctions were retained. Advisory context-size warning remains; token count is not editorial acceptance or model usage.'},
 'limits':'Structural and receipt validation establishes identity/order/completeness and recorded coverage only. Editorial judgment came from the actual full reads; no runtime or full-game readiness is asserted.'}
groups={
 'roles':['frostpunk-captain','frostpunk-boss','frostpunk-foreman','frostpunk-craven'],
 'population':['frostpunk-workers','frostpunk-engineers','frostpunk-convicts','frostpunk-citizens','frostpunk-amputees','frostpunk-automaton'],
 'scenario':['frostpunk-new-home','frostpunk-arks-scenario','frostpunk-refugees-scenario','frostpunk-winterhome-scenario','frostpunk-last-autumn','frostpunk-on-the-edge','frostpunk-rifts'],
 'socialSystems':['frostpunk-hope','frostpunk-discontent','frostpunk-motivation','frostpunk-obedience','frostpunk-devotion','frostpunk-purpose','frostpunk-order','frostpunk-faith','frostpunk-labour'],
 'foodAndProstheses':['frostpunk-raw-food','frostpunk-food-rations','frostpunk-soup','frostpunk-gruel','frostpunk-hearty-meals','frostpunk-prostheses','frostpunk-prosthetics-law'],
 'constructionAndHeat':['frostpunk-generator','frostpunk-steam-core','frostpunk-core','frostpunk-steam-pumps','frostpunk-tower-pumps','frostpunk-overdrive','frostpunk-generator-stress'],
 'temperaturesWarmToCold':['frostpunk-comfortable','frostpunk-liveable','frostpunk-chilly','frostpunk-cold','frostpunk-very-cold','frostpunk-freezing'],
 'researchTierOrder':['frostpunk-drawing-boards','frostpunk-drafting-machines','frostpunk-mechanical-calculators','frostpunk-difference-engine','frostpunk-automatic-prototyping']}
byid={e['id']:e for e in ts}
notes['stableConceptGroups']={k:[{'id':i,'term':byid[i]['term']} for i in ids] for k,ids in groups.items()}
write_new(ROOT/'author-notes.json',notes)
final={'schemaVersion':1,'locale':'cs','status':'complete-clean-self-review','completedAt':now,'entryCount':316,'candidate':link(ROOT/'candidate.json'),'sourceRawSha256':RAW,'sourceParsedFingerprint':FINGERPRINT,'identities':identities,'upstreamContracts':contracts,'layers':layers,'coverageSummary':{'L1':{'fidelity':316,'native':316,'retainedPerDimension':293,'newDependencyClosurePerDimension':23},'L2':{'fidelity':316,'native':316,'retainedPerDimension':0,'newPerDimension':316}},'authorNotes':link(ROOT/'author-notes.json'),'sizeReport':link(ROOT/'working/size-final.json'),'unresolvedFindings':[],'unreadIds':[],'truncationGaps':[],'structuralChecks':{'entryCount':316,'sourceIdsAndOrder':'exact','entryFields':'id,term,meaning only','allFieldsNonempty':True,'unicodeNFC':True,'noControlOrBidiFormattingCharacters':True,'ownerApprovedCraven':'exact lord Craven','sizeExportMatchesCandidate':True,'selectedReceiptSemanticHashes':'all current source/target entries verified in each layer and dimension'},'limitations':['Both layers are self-review by the same explicitly selected model, not independent review.','CLI context-size advisory remains; reference is 13799 o200k_base tokens.','No publication, runtime, font, full-game roster or game-text readiness claim.']}
write_new(ROOT/'review/final-coverage.json',final)
checkpoint=load(ROOT/'working/checkpoint.json')
checkpoint.update({'candidateSha256':fh(ROOT/'candidate.json'),'sourceReadIds':all_ids,'draftedIds':all_ids,'reviewedIds':{layer:{dim:all_ids for dim in ('fidelity','native')} for layer in ('L1','L2')},'pendingFindings':[],'remaining':[],'L1Status':'clean: 293 retained + 23 actual dependency-closure rereads per dimension','L2Status':'clean: 316 newly read in each dimension','finalCoverage':link(ROOT/'review/final-coverage.json'),'status':'complete'})
(ROOT/'working/checkpoint.json').write_text(json.dumps(checkpoint,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'entries':316,'candidateSha256':fh(ROOT/'candidate.json'),'layers':['L1 clean both dimensions','L2 clean both dimensions'],'referenceTokens':size['reference']['tokens'],'outstandingEditorialFindings':0}))
