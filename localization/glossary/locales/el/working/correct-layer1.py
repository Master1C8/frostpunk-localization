from pathlib import Path
import json,hashlib,datetime
r=Path(__file__).resolve().parents[1]
s=json.loads((r/'review/layer-1-v1/source.json').read_text());old=json.loads((r/'candidate.json').read_text())
changes={
'frostpunk-captain':{'meaning':('· άνδρας, με αρσενικές','· με αρσενικές')},
'frostpunk-winterhome-scenario':{'meaning':('Σενάριο για μια πόλη της οποίας η Γεννήτρια καταρρέει και για την εκκένωσή της.','Σενάριο για την κατάρρευση και την εκκένωση μιας πόλης με Γεννήτρια.')},
'frostpunk-londoners':{'meaning':('στο Ένα νέο σπίτι','στο «Ένα νέο σπίτι»')},
'frostpunk-great-storm':{'meaning':('στο Ένα νέο σπίτι και στα επακόλουθά της στο Στο χείλος','στο «Ένα νέο σπίτι» και στα επακόλουθά της στο «Στο χείλος»')},
'frostpunk-new-london':{'meaning':('στο Στο χείλος','στο «Στο χείλος»')},
'frostpunk-hot-springs':{'meaning':('στο Στο χείλος','στο «Στο χείλος»')},
'frostpunk-shipwreck-camp':{'meaning':('στο Στο χείλος','στο «Στο χείλος»')},
'frostpunk-childrens-mine':{'meaning':('στο Στο χείλος','στο «Στο χείλος»')},
'frostpunk-outpost-eleven':{'meaning':('στο Στο χείλος','στο «Στο χείλος»')},
'frostpunk-labour-union':{'meaning':('ο αντίστοιχος νόμος και κτίριο','ο αντίστοιχος νόμος και το αντίστοιχο κτίριο')},
'frostpunk-peoples-militia':{'meaning':('ο αντίστοιχος νόμος και κτίριο','ο αντίστοιχος νόμος και το αντίστοιχο κτίριο')},
'frostpunk-factory-inspectorate':{'meaning':('ο αντίστοιχος νόμος και κτίριο','ο αντίστοιχος νόμος και το αντίστοιχο κτίριο')},
'frostpunk-fighting-arena':{'meaning':('ψυχαγωγικών αγώνων πάλης','ψυχαγωγικών αγώνων')},
'frostpunk-bare-knuckle':{'meaning':('Ψυχαγωγικοί αγώνες πάλης','Ψυχαγωγικοί αγώνες με γυμνά χέρια')},
'frostpunk-extra-rations':{'meaning':('Πρόσθετες μερίδες ασθενών','Πρόσθετες μερίδες για τους ασθενείς')},
'frostpunk-foreman':{'meaning':('ο σχετικός νόμος και ικανότητα','ο σχετικός νόμος και η σχετική ικανότητα')},
'frostpunk-automaton-scouts':{'term':('Αυτόματα ανιχνευτές','Αυτόματα ανίχνευσης')}
}
updated=[]
for e in old['entries']:
 n=dict(e)
 for f,(a,b) in changes.get(e['id'],{}).items():
  assert n[f].count(a)==1,(e['id'],f)
  n[f]=n[f].replace(a,b)
 updated.append(n)
rows=[e['term']+'\t'+e['meaning'] for e in updated]
for j,p in enumerate(sorted((r/'working').glob('batch-*.tsv'))):
 start=j*64;p.write_text('\n'.join(rows[start:start+64])+'\n')
report={'layer':'layer-1','status':'adjudicated single correction batch after both complete traversals','changedIds':list(changes),'corrections':[{'id':a['id'],'before':a,'after':b} for a,b in zip(old['entries'],updated) if a!=b],'clericalReceiptCorrection':{'receipt':'layer-1-v1/fidelity-193-256.json','originalFindingId':'frostpunk-bare-knuckle-bouts','actualId':'frostpunk-bare-knuckle','ordinal':206},'recordedAt':datetime.datetime.now(datetime.timezone.utc).isoformat()}
(r/'review/layer-1-adjudication.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print('Corrected',len(changes),'entries')
