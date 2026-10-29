from pathlib import Path
import json, hashlib, datetime, collections

r = Path(__file__).resolve().parents[1]
h = lambda b: hashlib.sha256(b).hexdigest()
def sem(x):
 return h(json.dumps({k:x[k] for k in ('id','term','meaning')},ensure_ascii=False,separators=(',',':')).encode())
def write(path, value):
 path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')

candidate = json.loads((r/'candidate.json').read_text())
identity = json.loads((r/'review/layer-1-v1/identities.json').read_text())
for key, value in identity.items():
 assert h(Path(value['path']).read_bytes()) == value['sha256'], key
source = json.loads(Path(identity['source']['path']).read_text())
target = candidate['entries']
ids = [e['id'] for e in source]
assert len(source) == len(target) == len(set(ids)) == 316
assert candidate['locale'] == 'el'
assert candidate['sourceRawSha256'] == identity['source']['sha256']
assert [e['id'] for e in target] == ids
assert all(set(e) == {'id','term','meaning'} and all(isinstance(e[k],str) and e[k].strip() for k in e) for e in target)
assert all(not any(ord(c) in range(0x202a,0x202f) or ord(c) in range(0x2066,0x206a) for c in e['term']+e['meaning']) for e in target)
source_sem = {e['id']:sem(e) for e in source}
target_sem = {e['id']:sem(e) for e in target}
target_hash = h((r/'candidate.json').read_bytes())
closure1 = set(json.loads((r/'review/layer-1-dependency-closure.json').read_text())['ids'])
closure2 = set(json.loads((r/'review/layer-2-dependency-closure.json').read_text())['ids'])
receipt_manifest = {}
layers = []
for layer in (1,2):
 dimensions = {}
 for dim in ('fidelity','native'):
  choices = {}
  paths = sorted((r/f'review/layer-{layer}-v{layer}').glob(dim+'-*.json')) if layer == 1 else sorted((r/'review/layer-2-v2').glob(dim+'-*.json'))
  # Layer 1's initial version is v1; Layer 2's full distinct pass used v2.
  if layer == 1:
   paths += [r/f'review/layer-1-v2-repair/{dim}-closure.json']
  paths += [r/f'review/layer-{layer}-v3-repair/{dim}-closure.json']
  for p in paths:
   data = json.loads(p.read_text())
   assert data['identities'] == identity
   assert data['readStatus'] == 'complete' and not data['unreadIds'] and not data['truncationGaps']
   assert set(data['fields']) == {'term','meaning'}
   assert data['sourceRawSha256'] == h((p.parent/'source.json').read_bytes())
   assert data['targetRawSha256'] == h((p.parent/'target.json').read_bytes())
   snapshot_s = {e['id']:sem(e) for e in json.loads((p.parent/'source.json').read_text())}
   snapshot_t = {e['id']:sem(e) for e in json.loads((p.parent/'target.json').read_text())['entries']}
   rel = str(p.relative_to(r))
   receipt_manifest[rel] = {'sha256':h(p.read_bytes()),'entryCount':len(data['entries'])}
   for row in data['entries']:
    key = row['id']
    assert row['sourceSemanticSha256'] == snapshot_s[key]
    assert row['targetSemanticSha256'] == snapshot_t[key]
    phase = p.parent.name
    if key in closure2 and '-v3-' not in phase: continue
    if layer == 1 and key in closure1 and phase == 'layer-1-v1': continue
    assert row['sourceSemanticSha256'] == source_sem[key]
    assert row['targetSemanticSha256'] == target_sem[key]
    choices[key] = dict(row, receipt=rel, phase=phase)
  assert set(choices) == set(ids), (layer,dim,set(ids)-set(choices))
  counts = dict(collections.Counter(x['phase'] for x in choices.values()))
  dimensions[dim] = {'completeCurrentEntryCount':316,'retainedOrNewByPhase':counts,'entries':[choices[key] for key in ids],'unreadIds':[],'truncationGaps':[]}
 layers.append({'layer':layer,'reviewType':'same-model self-review; not independent','status':'complete clean current coverage','dimensions':dimensions})

size = json.loads((r/'working/size-final.json').read_text())
assert size['entries'] == 316 and size['sourceLocale'] == 'el'
assert size['artifact']['sha256'] == h((r/'working/size-export.json').read_bytes())
size_target = json.loads((r/'working/size-export.json').read_text())
assert size_target == {'sourceLocale':'el','entries':target}
launch_path = r/'cli-runs/parallel-language-1/launch.json'
model = {'provider':'openai','model':'gpt-6.1-sol','reasoning':'high','serviceTier':'priority','launchRecord':str(launch_path.relative_to(r)),'launchRecordSha256':h(launch_path.read_bytes()),'workers':0,'translationServices':0,'pivotLanguages':0}
notes = {
 'locale':'el','scope':'Standalone translation of the approved existing 316-entry English glossary. Whole-game roster expansion is deferred by the owner.',
 'sourceRawSha256':identity['source']['sha256'],
 'sourceParsedCliFingerprint':'d9711eb4acad4d75fdac1bdfcd32f99a09be0ef04eac945ac1840ecf712fa48a',
 'candidateRawSha256':target_hash,'entryCount':316,'provenance':identity,'execution':model,
 'authorship':'Every Greek term and meaning was authored directly from English by the selected model. Scripts only serialize, preserve IDs/order, hash, measure, and validate structure or receipts.',
 'localeRules':[
  'Use natural modern standard Greek, sentence-style headings and normal grammatical inflection; glossary headwords are not frozen forms for every sentence.',
  'Apply the existing approved Craven identity exactly as λόρδος Κρέιβεν, with ordinary inflection. Do not translate the surname as a character trait or invent etymology.',
  'Keep other personal names identifiable through Greek forms. Explicit pronoun evidence is retained. Unestablished gender/pronouns remain explicit; neutral πρόσωπο and verb constructions avoid invented gender.',
  'Owens and Baker remain joint authors with a shared plural voice. Anonymous event speakers and scenario narrators remain distinct; kinship and agency follow each source.',
  'Quote complete scenario titles where needed after a preposition; otherwise use ordinary Greek inflection. Preserve differences between scenario, settlement, person, machine and named transport.',
  'Preserve population classes, resources, law/building/ability distinctions, qualifications, uncertainty and function. Capitalization can mark cross-referenced glossary headwords.',
  'Automaton is neuter Αυτόματο, plural Αυτόματα. The scouting technology is Αυτόματα ανίχνευσης, with neuter agreement.',
  'Temperature labels agree with implicit θερμοκρασία: Άνετη > Κατοικήσιμη > Ψυχρή > Κρύα > Πολύ κρύα > Παγωμένη. Inflect freezing appropriately when it describes a citizen instead.',
  'The possessive του in πρόσωπο ... τον σύζυγό του agrees with grammatical neuter πρόσωπο and does not establish the writer’s gender. The husband’s explicit role is preserved.',
  'Named Endurance, Righteous and Resolute transports retain their identifiers; Endurance mode is Αντοχή. HM Resolution and Crève-neige retain their identities.'
 ],
 'stableMappings':{
  'Captain':'Καπετάνιος','Lord Craven':'λόρδος Κρέιβεν','Euphemia MacLachlan':'Ευφημία ΜακΛάχλαν','Effie MacLachlan':'Έφι ΜακΛάχλαν',
  'Workers':'Εργάτες','Engineers':'Μηχανικοί','Convicts':'Κατάδικοι','Automaton':'Αυτόματο','Scouts':'Ανιχνευτές','Foragers':'Τροφοσυλλέκτες',
  'Great Frost':'Μεγάλος παγετός','Great Storm':'Μεγάλη καταιγίδα','Frostland':'Παγωμένη γη','New London':'Νέο Λονδίνο','Winterhome':'Γουίντερχοουμ','New Manchester':'Νέο Μάντσεστερ','Tesla City':'Πόλη του Τέσλα',
  'A New Home':'Ένα νέο σπίτι','The Last Autumn':'Το τελευταίο φθινόπωρο','On The Edge':'Στο χείλος','The Arks':'Οι Κιβωτοί','The Refugees':'Οι Πρόσφυγες',
  'Generator':'Γεννήτρια','Steam Core':'Ατμοπυρήνας','Coal':'Άνθρακας','Wood':'Ξυλεία','Steel':'Χάλυβας','Raw Food':'Ωμή τροφή','Food Rations':'Μερίδες τροφής',
  'Steam Pumps':'Αντλίες ατμού','Tower Pumps':'Αντλίες πύργου','Prostheses':'Προθέσεις άκρων','Prosthetics':'Προσθετική',
  'Hope':'Ελπίδα','Discontent':'Δυσαρέσκεια','Motivation':'Εργασιακό ηθικό','Obedience':'Υπακοή','Devotion':'Αφοσίωση','Efficiency':'Αποδοτικότητα','Order':'Τάξη','Faith':'Πίστη','Purpose':'Σκοπός',
  'Overdrive':'Υπερφόρτωση','Generator Stress':'Καταπόνηση Γεννήτριας','Hungry':'Πεινασμένοι','Starving':'Λιμοκτονούντες','Sick':'Άρρωστοι','Gravely Ill':'Βαριά άρρωστοι',
  'Care House':'Οίκος περίθαλψης','House of Healing':'Οίκος ίασης','Infirmary':'Νοσοκομείο','Medical Post':'Ιατρείο','Sustain Life':'Διατήρηση στη ζωή','Radical Treatment':'Ριζική θεραπεία',
  'Agitator':'Μεγάφωνο παρακίνησης','Dreadnought':'Ντρέντνοτ','Hephaestus':'Ήφαιστος','Prometheus':'Προμηθέας','Dragonfly':'Λιβελούλα','Drawing Boards':'Πινακίδες σχεδίασης','Drafting Machines':'Σχεδιαστικές μηχανές'
 },
 'retainedValidVariants':['Coal Thumper uses Αντλία άνθρακα with its pile-producing function stated in the meaning.','Public House uses Ταβέρνα.','Camp Vulcan retains the proper identity Βούλκαν; Hephaestus uses Ήφαιστος.'],
 'review':{'type':'Two distinct full same-model self-review layers; no independent reviewer.','dimensionsPerLayer':['Every complete English/Greek term and meaning for fidelity and concept use.','Separate complete Greek term and meaning traversal for idiom, grammar and agreement.'],'correctionBatches':[{'layer':1,'changedEntries':17,'dependencyRereadEntries':37},{'layer':2,'changedEntries':3,'dependencyRereadEntriesPerLayer':27}],'finalCoverage':'review/final-coverage.json','remainingFindings':[]},
 'sizeReport':{'path':'working/size-final.json','sha256':h((r/'working/size-final.json').read_bytes()),'compactReferenceTokens':size['reference']['tokens'],'artifactTokens':size['artifact']['tokens'],'encoding':size['tokenizer']['encoding'],'interpretation':'Text size only; not model usage or billing.'},
 'limitations':['Approval is confined to the fixed standalone glossary. Full-game source completeness, runtime, fonts and localization readiness are outside this task.','No publication, canonical merge, commit or deployment performed by this locale worker.']
}
write(r/'author-notes.json',notes)
coverage = {
 'locale':'el','status':'complete clean current self-review coverage','entryCount':316,'candidateRawSha256':target_hash,'identities':identity,'execution':model,
 'reviewIndependence':'Both layers are distinct self-review passes by the same selected model; no independence is claimed.',
 'dimensions':{'fidelity':'Complete English and Greek term and meaning, including concept uses and referents.','native':'Separate complete Greek term and meaning traversal for idiom, grammar and agreement.'},
 'retentionRule':'Retain only receipts with exact current per-entry source/target semantic hashes and unchanged rule, decision and protocol identities. Invalidate dependency-closure entries across both dimensions and layers after corrections; select actual later reread receipts.',
 'layers':layers,'receiptManifest':receipt_manifest,
 'adjudications':[{'path':str(p.relative_to(r)),'sha256':h(p.read_bytes())} for p in (r/'review/layer-1-adjudication.json',r/'review/layer-2-adjudication.json')],
 'dependencyClosures':[{'path':str(p.relative_to(r)),'sha256':h(p.read_bytes())} for p in (r/'review/layer-1-dependency-closure.json',r/'review/layer-2-dependency-closure.json')],
 'authorNotes':{'path':'author-notes.json','sha256':h((r/'author-notes.json').read_bytes())},
 'structuralValidation':{'status':'passed','checks':['316 unique IDs in exact source order','candidate schema and nonempty term/meaning fields','unchanged English/rules/decision/protocol hashes','all selected receipts match immutable snapshots and current semantic hashes','316 entries in both dimensions of each layer','canonical-schema size export exactly matches candidate entries'],'boundary':'These mechanical checks prove structure and receipt consistency only; editorial acceptance comes from the recorded actual self-review reads.'},
 'outstandingFindings':[],'unreadIds':[],'truncationGaps':[],'recordedAt':datetime.datetime.now(datetime.timezone.utc).isoformat()
}
write(r/'review/final-coverage.json',coverage)
checkpoint = {'locale':'el','status':'complete','sourceRawSha256':identity['source']['sha256'],'candidateRawSha256':target_hash,'draftedIds':ids,'draftFidelityEditedIds':ids,'draftNativeEditedIds':ids,'rulesAndDecisions':identity,'layers':{str(i):{'fidelityReviewedIds':ids,'nativeReviewedIds':ids,'remainingIds':[]} for i in (1,2)},'remainingFindings':[],'remainingWork':[],'finalCoverage':'review/final-coverage.json','finalCoverageSha256':h((r/'review/final-coverage.json').read_bytes()),'stableMappings':'author-notes.json','model':model}
write(r/'working/checkpoint.json',checkpoint)
print(json.dumps({'entries':316,'candidateSha256':target_hash,'reviewLayers':[{ 'layer':x['layer'],'counts':{k:v['retainedOrNewByPhase'] for k,v in x['dimensions'].items()}} for x in layers],'outstanding':0,'sizeReferenceTokens':size['reference']['tokens']},indent=2))
