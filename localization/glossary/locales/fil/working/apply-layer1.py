import json,hashlib,datetime
from pathlib import Path
b=Path(__file__).resolve().parents[1];p=b/'candidate.json';d=json.loads(p.read_text());old=p.read_bytes();idx={x['id']:x for x in d['entries']}
patch={
'frostpunk-captain':{'meaning':'Pinuno ng lungsod ng manlalaro; he/him ang tahasang gamit sa batayang laro. Huwag ilapat ang pagkakakilanlang ito sa lahat ng pinuno sa mga senaryo.'},
'frostpunk-craven':{'meaning':'Lalaki; he/him ang gamit sa orihinal. Aristokratikong pinuno sa senaryong Ang mga Lumikas.'},
'frostpunk-nansen':{'meaning':'Lalaki; he/him ang gamit sa orihinal. Manlalakbay sa mga rehiyong polar na kaugnay ng pag-aaral ng bagyo at paglikas ng mga taong naghahanap ng kanlungan.'},
'frostpunk-lords':{'meaning':'Pangkat ng mga aristokratikong lumikas; panatilihin ang pagkakaiba ng kanilang uri sa karaniwang mga lumikas.'},
'frostpunk-winterhome':{'meaning':'Lungsod na may Henerador na ang pagbagsak ang sentro ng senaryong Ang Pagbagsak ng Winterhome.'},
'frostpunk-refugees-scenario':{'term':'Ang mga Lumikas'},
'frostpunk-stockpiles':{'term':'Mga Imbakan ng Suplay'},
'frostpunk-steam-reloading-station':{'term':'Himpilang Pansingaw ng Paglilipat ng Karga'},
'frostpunk-strike-busting':{'meaning':'Sapilitang pagsupil ng mga tauhang panseguridad sa mga welga.'},
'frostpunk-boss':{'meaning':'Pinunong ginagampanan ng manlalaro sa lugar ng pagtatayo sa senaryong Ang Huling Taglagas; he/him ang tahasang gamit sa usapan ng mga manggagawa sa orihinal. Iba ang tungkulin sa isang itinalagang Kapatas.'},
'frostpunk-sheffield':{'meaning':'Lalaki; inhinyerong ang kuwaderno ay tumatalakay sa paglilihim tungkol sa programa ng Henerador.'},
'frostpunk-quain':{'meaning':'He/him ang gamit sa orihinal. May-akda ng talaarawang naglalarawan ng eksperimental na pangangaso mula sa himpapawid.'},
'frostpunk-morton':{'meaning':'He/him ang gamit sa orihinal. Batang inhinyerong may talaarawang pumupuri sa proyekto ng Henerador; hindi tiyak na katotohanan ang paniniwala niyang ito ang una.'},
'frostpunk-difference-engine':{'term':'Makinang Pangkuwenta ng mga Pagkakaiba'},
'frostpunk-prometheus':{'meaning':'Kapatid na barko ng Hephaestus; nawala sa ekspedisyong Amerikano.'}}
changes=[]
for id,fields in patch.items():
 for k,v in fields.items():
  changes.append({'id':id,'field':k,'before':idx[id][k],'after':v});idx[id][k]=v
H=lambda z:hashlib.sha256(z).hexdigest()
p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
closure_numbers=sorted(set([1,3,4,5,16,18,23,35,36,64,101,122,123,130,148,149,150,168,173,183,190,196,221,234,240,250,251,252,253,254,255,256,257,258,259,260,261,262,263,264,268,275,277,292,293,294,295,308,312,313,314,315,316]))
closure=[d['entries'][i-1]['id'] for i in closure_numbers]
log={'schemaVersion':1,'layer':'layer-1','status':'adjudicated; dependency reread pending','allFindingsAccepted':True,'beforeTargetRawSha256':H(old),'afterTargetRawSha256':H(p.read_bytes()),'changes':changes,'invalidatedIds':closure,'dependencyRationale':['Captain, Boss, Foreman and anonymous speaker/narrator pronoun scope.','Craven, Lords, refugee scenario and Nansen identity/evacuation uses.','Winterhome city, scenario, evacuation and repair references.','Storage and reloading tiers.','Security-agent and strike-action uses.','Complete relevant writer/referent cluster, flying hunters and Dragonfly.','Research tiers and named ship/Tesla referents.'],'ruleChanges':[],'decisionChanges':[],'findingsSourceFiles':[str(x.relative_to(b)) for x in sorted((b/'review/layer-1').glob('*.json'))],'adjudicatedAt':datetime.datetime.now(datetime.timezone.utc).isoformat()}
out=b/'review/layer-1-corrections.json';assert not out.exists();out.write_text(json.dumps(log,ensure_ascii=False,indent=2)+'\n')
(b/'working/closure-1.json').write_text(json.dumps({'numbers':closure_numbers,'ids':closure},ensure_ascii=False,indent=2)+'\n')
cp=json.loads((b/'working/checkpoint.json').read_text());cp['phase']='layer-1 correction applied; 53-entry dependency closure reread pending';cp['candidateRawSha256']=H(p.read_bytes());cp['invalidatedIds']=closure;(b/'working/checkpoint.json').write_text(json.dumps(cp,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'changedEntries':len(patch),'closureEntries':len(closure),'candidateSha256':H(p.read_bytes())}))
