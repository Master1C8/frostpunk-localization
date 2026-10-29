"""Mechanical receipt reconciliation; never authors translation wording."""
import json, hashlib, unicodedata
from pathlib import Path
P = Path('/Users/antonkrutov/Desktop/frostpunk/localization/glossary/locales/vi')
S = Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
RAW = '915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'
CLI = 'd9711eb4acad4d75fdac1bdfcd32f99a09be0ef04eac945ac1840ecf712fa48a'
def sha(b): return hashlib.sha256(b).hexdigest()
def filehash(p): return sha(p.read_bytes())
def load(p): return json.loads(p.read_text())
def semantic(x): return sha(json.dumps(x, ensure_ascii=False, separators=(',', ':'), sort_keys=True).encode())
def put(p,x): p.write_text(json.dumps(x, ensure_ascii=False, indent=2)+'\n')
def fresh(p,x):
    assert not p.exists(), str(p)
    put(p,x)
assert filehash(S)==RAW
source=load(S); source=source if isinstance(source,list) else source['entries']
candidate=load(P/'candidate.json'); target=candidate['entries']
assert set(candidate)=={'locale','sourceRawSha256','entries'}
assert candidate['locale']=='vi' and candidate['sourceRawSha256']==RAW
assert len(source)==len(target)==316
ids=[x['id'] for x in source]
assert len(set(ids))==316 and ids==[x['id'] for x in target]
assert all(set(x)=={'id','term','meaning'} and all(isinstance(x[k],str) and x[k].strip() for k in x) for x in target)
assert all(unicodedata.normalize('NFC',x[k])==x[k] for x in target for k in ('term','meaning'))
assert target[2]['term']=='Huân tước Craven'
assert filehash(P/'decisions.json')=='6659888970e75699fe430ab19fd6b557a59f2179529efa0fc6342733517a4468'
closure=load(P/'working/layer1-closure.json'); closureids=set(closure['ids'])
assert len(closureids)==99
corrections=load(P/'review/layer1-corrections.json')
assert len(corrections['findings'])==21 and {x['id'] for x in corrections['findings']} <= closureids
assert corrections['afterCandidateSha256']==filehash(P/'candidate.json')
oldnotes=load(P/'review/author-notes-before-layer1-corrections.json'); newnotes=load(P/'author-notes.json')
assert oldnotes['stableMappings']['Overcrowding'] != newnotes['stableMappings']['Overcrowding']
oldnotes['stableMappings']['Overcrowding']=newnotes['stableMappings']['Overcrowding']
assert oldnotes==newnotes
assert filehash(P/'review/author-notes-before-layer1-corrections.json')==corrections['authorNotesBeforeSha256']
assert filehash(P/'author-notes.json')==corrections['authorNotesAfterSha256']
receipt_index={}
layers={}
for layer in ('layer1','layer2'):
    layers[layer]={'reviewType':'author self-review; not independent','status':'complete-clean','dimensions':{}}
    for dim in ('fidelity','native'):
        accepted={}; retained=[]; new=[]
        files=sorted((P/'review').glob(f'{layer}-{dim}-[0-9]*.json'))
        if layer=='layer1': files+=sorted((P/'review').glob(f'{layer}-{dim}-closure-*.json'))
        for f in files:
            r=load(f); rel=str(f.relative_to(P))
            assert r['layer']==layer and r['dimension']==dim
            assert r['reviewType']=='author self-review; not independent'
            assert r['model']=='openai/gpt-6.1-sol' and r['reasoning']=='high'
            assert r['sourceRawSha256']==RAW and r['sourceCliFingerprint']==CLI
            assert r['fields']==['term','meaning'] and not r['unreadIds'] and not r['truncationGaps']
            isclosure='-closure-' in f.name
            receipt_index[rel]={'sha256':filehash(f),'layer':layer,'dimension':dim,'snapshotCandidateSha256':r['candidateRawSha256']}
            for inp,h in r['inputs'].items():
                if inp==str(P/'author-notes.json') and h!=filehash(Path(inp)):
                    assert layer=='layer1' and not isclosure
                    assert h==corrections['authorNotesBeforeSha256']
                else: assert filehash(Path(inp))==h, inp
            for e in r['reviewedEntries']:
                ident=e['id']; i=e['ordinal']-1
                assert ids[i]==ident and e['sourceSemanticSha256']==semantic(source[i])
                if layer=='layer1' and not isclosure and ident in closureids: continue
                assert e['targetSemanticSha256']==semantic(target[i]), ident
                assert ident not in accepted, ident
                accepted[ident]={**e,'receipt':rel}
                (retained if layer=='layer1' and not isclosure else new).append(ident)
        assert set(accepted)==set(ids)
        layers[layer]['dimensions'][dim]={
            'completeFields':['term','meaning'],
            'readMode':'complete English and Vietnamese fields plus concept uses' if dim=='fidelity' else 'separate complete Vietnamese-only traversal',
            'currentCleanCount':316,
            'retainedUnchangedCount':len(retained),'retainedUnchangedIds':[i for i in ids if i in retained],
            'newOrRevalidatedCount':len(new),'newOrRevalidatedIds':[i for i in ids if i in new],
            'entries':[accepted[i] for i in ids], 'unreadIds':[],'truncationGaps':[]}
        assert (len(retained),len(new))==((217,99) if layer=='layer1' else (0,316))
layer2findings={'layer':'layer2','reviewType':'author self-review; not independent','candidateSha256':filehash(P/'candidate.json'),'fidelityCompleteIds':ids,'nativeCompleteIds':ids,'findings':[],'outstandingFindings':[],'status':'complete-clean','note':'Both distinct full traversals completed after the layer1 correction batch. No additional corrections were warranted.'}
fresh(P/'review/layer2-findings.json',layer2findings)
inputs=load(P/'review/layer2-fidelity-001-064.json')['inputs']
manifest={
    'schemaVersion':1,'locale':'vi','entryCount':316,'status':'complete-clean',
    'reviewType':'two distinct full author self-review layers; no independent review claimed',
    'model':'openai/gpt-6.1-sol','reasoning':'high','requestedServiceTier':'priority','serviceTierTelemetry':'not exposed in task context',
    'source':{'path':str(S),'rawSha256':RAW,'cliParsedFingerprint':CLI,'unchanged':True},
    'candidate':{'path':'candidate.json','sha256':filehash(P/'candidate.json')},
    'authorNotes':{'path':'author-notes.json','sha256':filehash(P/'author-notes.json')},
    'currentRuleDecisionProtocolInputs':inputs,
    'retentionPolicy':{'layer1OriginalAcceptedIdsPerDimension':217,'layer1ClosureRevalidatedIdsPerDimension':99,'invalidatedOriginalReceiptIds':closure['ids'],
        'closurePath':'working/layer1-closure.json','closureSha256':filehash(P/'working/layer1-closure.json'),
        'authorNotesCompatibility':'Only the Overcrowding mapping changed. The entire medical concept closure was reread in both dimensions. All other notes, rules, provenance and protocol are identical to the immutable old snapshot. Retained entries have identical complete source and target semantic hashes.',
        'oldAuthorNotesPath':'review/author-notes-before-layer1-corrections.json','oldAuthorNotesSha256':corrections['authorNotesBeforeSha256'],
        'layer2':'All 316 entries freshly reread in both dimensions after corrections; includes the complete affected closure.'},
    'layers':layers,'receiptIndex':receipt_index,
    'findings':{'layer1':{'path':'review/layer1-corrections.json','sha256':filehash(P/'review/layer1-corrections.json'),'adjudicatedCorrections':21,'resolution':'All affected entries and concept/referent dependencies reread in both dimensions of both layers. Historical pending status in the immutable correction log is resolved by these current accepted receipts.'},
        'layer2':{'path':'review/layer2-findings.json','sha256':filehash(P/'review/layer2-findings.json'),'newFindings':0},'outstanding':[]},
    'size':{'cliOutput':'working/final-size.txt','cliOutputSha256':filehash(P/'working/final-size.txt'),'referenceTokens':12805,'fileTokens':16604,'meaningDiagnosticTokens':6291,'encoding':'o200k_base','advisory':'Substantial context use; advisory only. Repeated guidance and largest meanings were examined in both complete layers. Required source facts and distinctions retained; no arbitrary shortening.'},
    'structuralValidation':{'countOrderUniqueIdsExactSchemaNonemptyStrings':'passed','unicodeNFC':'passed','sourceAndDecisionHashesUnchanged':'passed','acceptedReceiptSourceTargetInputHashes':'passed','scope':'Structure and receipt binding only; editorial conclusions come from the actual recorded reads.'},
    'unreadIds':[],'truncationGaps':[],'outstandingIssues':[],
    'scopeLimit':'Approved fixed 316 only; no claim about full-game census, runtime, fonts, game testing, publication or deployment.'}
fresh(P/'review/final-coverage.json',manifest)
checkpoint=load(P/'working/checkpoint.json')
checkpoint.update({'candidateSha256':filehash(P/'candidate.json'),'sourceRawSha256':RAW,
    'actualCoverage':{'sourceReadIds':ids,'draftedIds':ids,'immediatelyEditedIds':ids,'layer1':{'fidelityIds':ids,'nativeIds':ids,'closureRereadIds':closure['ids']},'layer2':{'fidelityIds':ids,'nativeIds':ids}},
    'remaining':[],'pendingFindings':[],'unreadDraftIds':[],'truncationGaps':[],
    'finalCoverage':{'path':'review/final-coverage.json','sha256':filehash(P/'review/final-coverage.json')},
    'currentInputHashes':inputs,'sourceCliFingerprint':CLI,'finalStatus':'complete-clean'})
put(P/'working/checkpoint.json',checkpoint)
result={'locale':'vi','entries':316,'candidateSha256':filehash(P/'candidate.json'),'acceptedCleanCoverage':{l:{d:layers[l]['dimensions'][d]['currentCleanCount'] for d in ('fidelity','native')} for l in layers},'layer1RetainedPerDimension':217,'layer1RevalidatedPerDimension':99,'layer2FreshPerDimension':316,'outstandingIssues':0,'sourceUnchanged':True,'decisionsUnchanged':True,'sizeReferenceTokens':12805,'finalCoverageSha256':filehash(P/'review/final-coverage.json')}
put(P/'working/final-validation.json',result)
print(json.dumps(result,ensure_ascii=False,indent=2))
