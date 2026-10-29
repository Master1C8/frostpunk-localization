import json,pathlib,hashlib,datetime
B=pathlib.Path('/Users/antonkrutov/Desktop/frostpunk/localization/glossary/locales/hi')
def dump(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
p=B/'candidate.json';old=json.loads(p.read_text());new=json.loads(p.read_text());by={e['id']:e for e in new['entries']}
changes={
'frostpunk-captain':{'meaning':'खिलाड़ी के शहर का नेता; मूल खेल के स्पष्ट संदर्भों में सर्वनाम he/him। यही पहचान हर परिदृश्य के नेता पर लागू न करें।'},
'frostpunk-child-shelter':{'term':'बाल आश्रय स्थल'},
'frostpunk-hearty-meals':{'meaning':'अधिक भरपूर भोजन, जिसके लिए अधिक कच्चा भोजन चाहिए।'},
'frostpunk-crown-note-author':{'term':'राजमुकुट आभूषणों के नोट के लेखक','meaning':'लिंग/सर्वनाम स्थापित नहीं; तटस्थ शब्दावली रखें। संभवतः ज्वेल ऑफ़िस के अंतिम प्रमुख; नोट का संबोधन जेम्स को है।'},
'frostpunk-newspaper-correspondent':{'term':'अखबार के पत्र के लेखक','meaning':'लिंग/सर्वनाम स्थापित नहीं; तटस्थ शब्दावली रखें। पत्र में अपने इंजीनियर पति से मिली खबर दी है।'},
'frostpunk-shipwreck-camp':{'term':'जहाज़ के मलबे का शिविर'},
'frostpunk-food-rations':{'term':'खाद्य राशन'},
'frostpunk-raw-food':{'meaning':'बिना पका खाद्य संसाधन, जिसे संसाधित करके खाद्य राशन बनाया जाता है।'},
'frostpunk-cookhouse':{'meaning':'कच्चे भोजन से खाद्य राशन तैयार करता है।'},
'frostpunk-steam-exchangers':{'meaning':'जनरेटर के लिए निर्मित घटक।'},
'frostpunk-steel-composites':{'meaning':'जनरेटर के लिए निर्मित घटक।'},
'frostpunk-strike':{'meaning':'श्रम विवादों में विरोध के लिए काम बंद कर देना।'},
'frostpunk-starving':{'meaning':'भोजन की गंभीर कमी; ‘भूखा’ अवस्था से अंतर बनाए रखें।'},
'frostpunk-work-standardisation':{'meaning':'छोटी पाली में काम करने वाले आराम कर चुके कार्यबल का बेहतर उपयोग करता है।'},
'frostpunk-official-doctrine':{'meaning':'यह नियंत्रित करता है कि श्रमिक परिषद के किन विचारों का प्रचार किया जाए।'},
'frostpunk-protector-truth':{'meaning':'आस्था के एक कानून के तहत कप्तान द्वारा धारण की गई उपाधि; कप्तान के he/him संदर्भ बने रहते हैं।'},
'frostpunk-dragonfly':{'meaning':'पारगमन के दौरान खोया प्रायोगिक विमान; ऐतिहासिक वस्तु के विवरण में यह कीट नहीं है।'}
}
for ident,fields in changes.items():by[ident].update(fields)
# Exact manually authored title-marking corrections, with identities unchanged.
for e in new['entries']:
 for a,b in [('एक नया घर','‘एक नया घर’'),('कगार पर','‘कगार पर’'),('दरारें मानचित्र','‘दरारें’ मानचित्र')]:e['meaning']=e['meaning'].replace(a,b)
assert not (B/'review/layer-1-correction-batch.json').exists()
dump(B/'working/draft-before-layer-1.json',old)
notes=json.loads((B/'author-notes.json').read_text());dump(B/'working/author-notes-at-draft.json',notes)
old_notes_sha=sha(B/'author-notes.json');notes['statusAtAuthoring']=notes.pop('status');notes['reviewAcceptance']='See review/final-coverage.json for current editorial acceptance.'
dump(B/'author-notes.json',notes)
oldsha=sha(p);dump(p,new)
findings=[]
for r in sorted((B/'review/layer-1').glob('*.json')):
 x=json.loads(r.read_text())
 for f in x['findings']:findings.append({'receipt':str(r.relative_to(B)),**f,'adjudication':'accepted; corrected in this single batch'})
changed=[e['id'] for e,o in zip(new['entries'],old['entries']) if e!=o]
# Full concept-use/referent closure, deliberately includes unchanged linked concepts.
extra=['frostpunk-children','frostpunk-hungry','frostpunk-sick','frostpunk-guards','frostpunk-generator','frostpunk-structural-profiles','frostpunk-machine-shop','frostpunk-foundry','frostpunk-gruel','frostpunk-soup','frostpunk-food-additives','frostpunk-short-shift','frostpunk-workers-council','frostpunk-faith','frostpunk-boss','frostpunk-foreman','frostpunk-intro-narrators','frostpunk-anonymous-speakers','frostpunk-owens','frostpunk-baker','frostpunk-chemical-plant-commenters','frostpunk-relics','frostpunk-raw-food','frostpunk-food-rations','frostpunk-cookhouse','frostpunk-hearty-meals']
# All source/target references of the affected scenario/resource/name concepts are included.
need=set(changed+extra)
source=json.loads(pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json').read_text())
for e,t in zip(source,new['entries']):
 if any(w in e['term']+' '+e['meaning'] for w in ['Food Rations','Captain','Child Shelter','Shipwreck Camp','Short Shift','Workers\' Council','Crown Jewels','Newspaper','Dragonfly','Steam Exchangers','Steel Composites','A New Home','On the Edge','The Rifts']):need.add(e['id'])
closure=[e['id'] for e in new['entries'] if e['id'] in need]
dump(B/'working/repair-ids.json',closure)
dump(B/'review/layer-1-correction-batch.json',{'kind':'adjudicated-self-review-correction-batch','collectedAfterCompleteLayer':True,'layer':'1','createdAt':datetime.datetime.now(datetime.timezone.utc).isoformat(),'oldTargetRawSha256':oldsha,'newTargetRawSha256':sha(p),'findings':findings,'changedIds':changed,'dependencyClosureIds':closure,'dependencyRationale':'Changed entries, all complete uses of changed fixed labels and scenario title formatting, food resource/producer/law uses, manufactured component producers, hunger/sickness label neighbors, short-shift doctrine/council relations, Captain/title/leader distinction and narrator/speaker neutrality, anonymous/coauthor neutrality and relic/author roles. No global semantic rule changed.','authorNotesContinuity':{'oldRawSha256':old_notes_sha,'newRawSha256':sha(B/'author-notes.json'),'changes':'Only status renamed statusAtAuthoring and reviewAcceptance pointer added; rules, mappings, provenance and source facts unchanged. Retained receipts remain editorially compatible.'},'outstandingAfterBatch':'Re-read complete dependency closure in both fidelity and native dimensions, then complete distinct layer 2.'})
print('Findings:',len(findings),'changed entries:',len(changed),'dependency closure:',len(closure));print('Title uses:',[e['id'] for e in new['entries'] if '‘एक नया घर’' in e['meaning'] or '‘कगार पर’' in e['meaning'] or '‘दरारें’' in e['meaning']]);print('Candidate sha:',sha(p))
