import json,pathlib,hashlib,datetime
B=pathlib.Path(__file__).resolve().parents[1]
p=B/'candidate.json'; doc=json.loads(p.read_text()); old=hashlib.sha256(p.read_bytes()).hexdigest()
changes={
'frostpunk-captain':{'meaning':'Kiongozi wa jiji anayechezwa na mchezaji; he/him katika marejeo ya wazi ya mchezo mkuu. Usihamishe utambulisho huu kwa kila kiongozi wa kisa.'},
'frostpunk-new-london':{'meaning':'Jiji lililounganishwa na kituo cha mbali katika Pembezoni.'},
'frostpunk-shipwreck-camp':{'term':'Kambi ya Mabaki ya Meli'},
'frostpunk-winterhome-scenario':{'meaning':'Kisa kuhusu jiji lenye Jenereta linalozidi kudhoofika, na uokoaji wa wakazi wake.'},
'frostpunk-outpost-depot':{'meaning':'Huratibu vituo vya rasilimali vilivyo mbali na vikosi vya vituo hivyo.'},
'frostpunk-guarded-outpost-depot':{'meaning':'Makao ya Vituo vya Mbali yanayosaidia vikosi vya Nidhamu vinavyofuatilia njia za kuingia jijini.'},
'frostpunk-on-site-burials':{'term':'Mazishi katika Eneo la Kazi'},
'frostpunk-st-edward-crown':{'meaning':'Taji la Uingereza la kutawazia watawala lililopatikana tena.'},
'frostpunk-riser-system':{'term':'Mfumo wa Mabomba ya Wima'}
}
reasons={
'frostpunk-captain':'Remove inferred male sex; retain only explicit source he/him evidence.',
'frostpunk-new-london':'Restore the connected relationship, not generic association.',
'frostpunk-shipwreck-camp':'Wreckage does not require a sunken vessel.',
'frostpunk-winterhome-scenario':'Restore failing city plus evacuation as separate coordinated facts.',
'frostpunk-outpost-depot':'Disambiguate the outpost teams and their plural referent.',
'frostpunk-guarded-outpost-depot':'Watching approaches is monitoring, not necessarily guarding.',
'frostpunk-on-site-burials':'Supply the natural Swahili locative link.',
'frostpunk-st-edward-crown':'Coronation does not restrict the ruler to a male.',
'frostpunk-riser-system':'Translate the technical riser noun as vertical pipe. Keep the sparse source meaning sparse; no extra function claimed.'
}
closure=[1,14,18,22,23,27,29,36,38,45,78,83,104,112,131,140,141,142,143,144,145,146,167,168,169,170,171,173,200,203,215,226,234,238,240,250,263,264,281,284,285,286,287,288,301,315]
records=[]
for e in doc['entries']:
 if e['id'] in changes:
  before=e.copy();e.update(changes[e['id']]);records.append({'id':e['id'],'before':before,'after':e.copy(),'reason':reasons[e['id']]})
assert len(records)==9
p.write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n')
(B/'working/size-export.json').write_text(json.dumps({'sourceLocale':'sw','entries':doc['entries']},ensure_ascii=False,indent=2)+'\n')
n=B/'author-notes.json'; notes=json.loads(n.read_text());notes_before=hashlib.sha256(n.read_bytes()).hexdigest()
notes['stableMappings'].update({'Shipwreck Camp':'Kambi ya Mabaki ya Meli','Riser System':'Mfumo wa Mabomba ya Wima','Thermal Hull':'Ganda la Joto'})
notes['editorialDecisions']=['Layer 1 removed unsupported male-sex inference from the Captain while preserving he/him evidence.', 'Riser uses the technical vertical-pipe sense in its term; its meaning retains only the source upgrade/UI distinction, without an invented mechanism.', 'Coronation uses gender-neutral ruler wording. Unknown author genders and pronouns remain explicitly unestablished.']
n.write_text(json.dumps(notes,ensure_ascii=False,indent=2)+'\n')
r={'schemaVersion':1,'layer':'layer-1','kind':'author-self-review adjudication','completeInitialCoverage':{'fidelity':316,'native':316},'createdAtUtc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'oldTargetRawSha256':old,'newTargetRawSha256':hashlib.sha256(p.read_bytes()).hexdigest(),'corrections':records,'rejectedFindings':[],'remainingFindings':[],'repairClosureOrdinals':closure,'repairClosureIds':[doc['entries'][i-1]['id'] for i in closure],'dependencyRationale':'Changed entries plus Captain/Boss/Foreman identity and anonymous narrators; city/scenario/outpost/shipment connections; guarded depot, citizen watch and Order security; Winterhome evacuation and failing Generator; complete adjacent Generator-construction labels including Thermal Hull/Riser; local burial and body-disposal counterparts; crown note referent. Other entries retain identical source/target semantics. No shared source, decision or protocol rule changed.','authorNotesEvolution':{'oldSha256':notes_before,'newSha256':hashlib.sha256(n.read_bytes()).hexdigest(),'scope':'Existing normative rules unchanged; mappings and explanatory decisions added only for corrected concepts, included in repair closure.'},'startedLayersInvalidated':['layer-1'],'notYetStartedLayers':['layer-2']}
(B/'review/layer-1-adjudication.json').open('x').write(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
print('Applied',len(records),'corrections; repair closure',len(closure),'entries; target',r['newTargetRawSha256'])
