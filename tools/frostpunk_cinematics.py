"""Read-only structural codec for the extracted Frostpunk 1.6.1 cinematic config.

Preserve serialized list order, expression opcodes, GUIDs, float fields and opaque
appearance payloads. Field labels deliberately avoid unverified engine semantics.
This is an offline structure/round-trip check, not runtime or editorial acceptance.
"""
from pathlib import Path
import argparse,collections,hashlib,json,math,struct
ROOT=Path('/Users/antonkrutov/Desktop/frostpunk')
class Reader:
 def __init__(self,data):self.data=data;self.pos=0;self.types=collections.Counter()
 def raw(self,n):
  p=self.pos
  if n<0 or p+n>len(self.data):raise ValueError(('bounds',p,n))
  self.pos+=n;return self.data[p:self.pos]
 def u8(self):return self.raw(1)[0]
 def u32(self):return struct.unpack('<I',self.raw(4))[0]
 def i32(self):return struct.unpack('<i',self.raw(4))[0]
 def f32(self):
  x=struct.unpack('<f',self.raw(4))[0]
  if not math.isfinite(x):raise ValueError(('nonfinite',self.pos-4))
  return x
 def count(self):
  p=self.pos;x=self.u32()
  if x>1000:raise ValueError(('count',p,x))
  return x
 def zstr(self):
  p=self.pos;flag=self.u8()
  if flag!=1:raise ValueError(('string flag',p,flag))
  q=self.data.find(b'\0',self.pos)
  if q<0 or q-self.pos>8192:raise ValueError(('zstr bounds',p))
  value=self.raw(q-self.pos).decode('utf-8','surrogateescape');self.raw(1);return value
 def shortstr(self):
  n=self.u8()
  if not 1<=n<=100:raise ValueError(('shortstr size',self.pos-1,n))
  return self.raw(n).decode('ascii')
 def nullable_zstr(self):
  if self.pos<len(self.data) and self.data[self.pos]==0:self.raw(1);return None
  return self.zstr()
 def guid(self):return self.raw(16).hex()
 def conditions(self):return [self.boolean() for _ in range(self.count())]
 def boolean(self):
  start=self.pos;typ=self.zstr();self.types[typ]+=1;node={'type':typ,'sourceStart':start}
  if typ=='BooleanOperationExpression':node.update(operation=self.u32(),children=self.conditions())
  elif typ in ['IntegerComparisonExpression','FloatComparisonExpression']:
   node.update(left=self.numeric(),operation=self.u32(),right=self.numeric())
  elif typ in ['FrostpunkSociotechIsActiveExpression','FrostpunkUnlockCheckExpression','FrostpunkPolicyIsActiveExpression','FrostpunkAgentLabelCheckExpression']:
   node.update(referenceGuid=self.guid(),flag=self.u8())
  elif typ=='FrostpunkPredefinedBooleanExpressionExpression':node['referenceGuid']=self.guid()
  elif typ=='FrostpunkAgentIsLostExpression':node['flags']=[self.u8(),self.u8(),self.u8()]
  else:raise ValueError(('unknown bool type',start,typ))
  node['sourceEnd']=self.pos;return node
 def numeric(self):
  start=self.pos;typ=self.shortstr();return self.numeric_payload(typ,start)
 def numeric_payload(self,typ,start):
  self.types[typ]+=1;node={'type':typ,'sourceStart':start}
  if typ=='ConstantIntegerExpression':node['value']=self.i32()
  elif typ=='ConstantFloatExpression':node['value']=self.f32()
  elif typ in ['FrostpunkGameplayStatisticValueExpression','FrostpunkDilemmaChoiceSelectionCountExpression']:node['referenceGuid']=self.guid()
  elif typ in ['FrostpunkAbilityUseCountExpression','FrostpunkUnloadedAgentsCountExpression','FrostpunkAgentLossCountExpression']:node.update(referenceGuid=self.guid(),flag=self.u8())
  elif typ=='FrostpunkFinishedQuestCountExpression':node.update(referenceGuid=self.guid(),option=self.u32())
  elif typ in ['FrostpunkEvacuationMaxCapacityFillPercentageExpression','FrostpunkEvacuationCapacityFillPercentageExpression','FrostpunkEvacuationProvisionsUsagePercentageExpression']:node['flag']=self.u8()
  elif typ=='FrostpunkVariableValueIntegerExpression':node.update(flag=self.u8(),variable=self.zstr())
  elif typ=='CountExpression':node['selector']=self.selector()
  elif typ=='FrostpunkSettlementPopulationCountExpression':node['referenceGuid']=self.guid()
  elif typ=='ArithmeticIntegerExpression':
   node['operation']=self.u32();children=[]
   for _ in range(self.count()):
    child_start=self.pos;child_type=self.zstr();children.append(self.numeric_payload(child_type,child_start))
   node['children']=children
  else:raise ValueError(('unknown numeric type',start,typ))
  node['sourceEnd']=self.pos;return node
 def selector(self):
  start=self.pos;typ=self.shortstr();self.types[typ]+=1
  if typ!='FrostpunkAllAgentsSelector':raise ValueError(('unknown selector',start,typ))
  return {'type':typ,'sourceStart':start,'options':[self.i32(),self.i32(),self.i32()],'conditions':self.conditions(),'sourceEnd':self.pos}
 def sequence_header(self):
  start=self.pos
  node={'sourceStart':start,'field0':self.u32(),'flag':self.u8(),'option':self.i32()}
  node['pairs']=[[self.f32(),self.f32()] for _ in range(self.count())]
  node['rangeFields']=[self.f32(),self.f32()];node['sourceEnd']=self.pos
  node['rawHex']=self.data[start:self.pos].hex();return node
 def element(self):
  start=self.pos;typ=self.zstr();node={'type':typ,'sourceStart':start,'floatField0':self.f32()}
  if typ=='FrostpunkCinematicFadeInOutElement':node['opaqueFields']=self.raw(18).hex()
  elif typ in ['FrostpunkCinematicPreloadTimelapseElement','FrostpunkCinematicPlaySoundElement','FrostpunkCinematicBasketSlotElement','FrostpunkCinematicUIDilemmaPanelElement']:node['referenceGuid']=self.guid()
  elif typ in ['FrostpunkCinematicToggleTimerModeElement','FrostpunkCinematicToggleSceneRenderingElement']:node['flag']=self.u8()
  elif typ=='FrostpunkCinematicPlayPreloadedTimelapseElement':node['opaqueFields']=self.raw(17).hex()
  elif typ=='FrostpunkCinematicStopSoundElement':node['floatField1']=self.f32()
  elif typ=='FrostpunkCinematicSequenceElement':node.update(sequence=self.zstr(),flag=self.u8())
  elif typ=='FrostpunkCinematicVideoElement':node.update(video=self.zstr(),subtitleKey=self.nullable_zstr())
  elif typ=='FrostpunkCinematicUIGameOverPanelElement':node['panelKey']=self.zstr()
  elif typ=='FrostpunkCinematicGlobalAppearanceStatusElement':node.update(flag=self.u8(),status=self.zstr())
  elif typ=='FrostpunkCinematicSlideElement':node.update(opaqueFields=self.raw(54).hex(),style=self.zstr(),catalogReference=self.zstr())
  else:raise ValueError(('unknown cinematic element',start,typ))
  node['sourceEnd']=self.pos;return node
 def parameter(self):
  start=self.pos;typ=self.zstr();node={'type':typ,'sourceStart':start,'name':self.zstr()}
  if typ=='FrostpunkIntegerTextParameter':node['expression']=self.numeric()
  elif typ=='FrostpunkTemperatureTextParameter':node.update(integerFields=[self.i32(),self.i32()],flag=self.u8())
  elif typ!='FrostpunkCityNameTextParameter':raise ValueError(('unknown text parameter',start,typ))
  node['sourceEnd']=self.pos;return node

def decode_cinematics(data):
 r=Reader(data)
 header=[r.f32(),r.f32()];identity=r.guid();presets=[]
 for _ in range(r.count()):
  start=r.pos
  if r.u8()!=1:raise ValueError(('preset prefix',start))
  presets.append({'sourceStart':start,'name':r.zstr(),'guid':r.guid(),'symbol':r.zstr(),'sourceEnd':r.pos})
 styles={x['guid'] for x in presets};baskets=[];lines=[]
 for bi in range(r.count()):
  start=r.pos
  if r.u8()!=1:raise ValueError(('basket prefix',start))
  basket={'index':bi,'sourceStart':start,'name':r.zstr(),'guid':r.guid(),'entries':[]}
  for ei in range(r.count()):
   start=r.pos
   if r.u8()!=1:raise ValueError(('entry prefix',start))
   entry={'index':ei,'sourceStart':start,'name':r.zstr(),'guid':r.guid(),'parts':[]}
   for pi in range(r.count()):
    start=r.pos;part={'index':pi,'sourceStart':start,'conditions':r.conditions(),'sequenceHeader':r.sequence_header(),'lines':[]}
    for li in range(r.count()):
     start=r.pos;line={'index':li,'sourceStart':start,'conditions':r.conditions(),'catalogReference':r.zstr(),'floatFields':[r.f32(),r.f32()],'presetGuid':r.guid(),'sourceEnd':r.pos}
     if line['presetGuid'] not in styles:raise ValueError(('unknown text preset',start,line['presetGuid']))
     if not line['catalogReference'].startswith('@Generated/CinematicsConfig/Baskets/'):raise ValueError(('invalid catalog-reference prefix',start))
     part['lines'].append(line);lines.append(line)
    part['sourceEnd']=r.pos;entry['parts'].append(part)
   entry['sourceEnd']=r.pos;basket['entries'].append(entry)
  basket['sourceEnd']=r.pos;baskets.append(basket)
 baskets_end=r.pos;cinematics=[]
 for ci in range(r.count()):
  start=r.pos
  if r.u8()!=1:raise ValueError(('cinematic group prefix',start))
  group={'index':ci,'sourceStart':start,'name':r.zstr(),'guid':r.guid(),'entries':[]}
  for ei in range(r.count()):
   start=r.pos
   if r.u8()!=1:raise ValueError(('cinematic entry prefix',start))
   entry={'index':ei,'sourceStart':start,'name':r.zstr(),'guid':r.guid(),'elements':[r.element() for _ in range(r.count())],'sourceEnd':r.pos};group['entries'].append(entry)
  group['sourceEnd']=r.pos;cinematics.append(group)
 cinematics_end=r.pos;parameters=[r.parameter() for _ in range(r.count())]
 if r.pos!=len(data):raise ValueError(('trailing bytes',r.pos,len(data)))
 return {'schemaVersion':1,'header':header,'identity':identity,'presets':presets,'baskets':baskets,'basketsEnd':baskets_end,'cinematics':cinematics,'cinematicsEnd':cinematics_end,'parameters':parameters,'fileBytes':len(data),'configSha256':hashlib.sha256(data).hexdigest(),'types':dict(r.types)}

def iter_parts(graph):
 for basket in graph['baskets']:
  for entry in basket['entries']:
   for part in entry['parts']:yield basket,entry,part

def bind_inventory(graph,rows):
 """Bind typed line leaves, not arbitrary binary marker lookalikes, to occurrences."""
 source=collections.defaultdict(list)
 for row in rows:
  if row['family']=='Generated/CinematicsConfig':source[row['key']].append(row)
 if any(len(v)!=1 for v in source.values()):raise ValueError('ambiguous duplicate cinematic source keys')
 used=collections.Counter();entries={};slots=[]
 for basket in graph['baskets']:
  for entry in basket['entries']:
   if entry['guid'] in entries:raise ValueError('ambiguous duplicate basket-entry GUID')
   entries[entry['guid']]={'basket':basket['name'],'entry':entry['name']}
 for basket,entry,part in iter_parts(graph):
  prefixes=set()
  for line in part['lines']:
   key=line['catalogReference'][1:]
   if key not in source:raise ValueError(('unknown cinematic catalog key',line['sourceStart'],key))
   expected='Generated/CinematicsConfig/Baskets/'+basket['name']+'/Entries/'+entry['name']+'/Content/'
   if not key.startswith(expected):raise ValueError(('line belongs to another basket/entry',line['sourceStart']))
   suffix=key[len(expected):]
   if '/TextSequence/TextLines/' not in suffix:raise ValueError(('unsupported line locator',line['sourceStart']))
   prefixes.add(suffix.split('/TextSequence/TextLines/')[0])
   row=source[key][0];line['sourceId']=row['id'];used[key]+=1
  if len(prefixes)>1:raise ValueError('one serialized part has multiple source part locators')
  part['catalogPartLocator']=next(iter(prefixes),None)
 if set(used)!=set(source) or any(n!=1 for n in used.values()):raise ValueError('incomplete or duplicate cinematic catalog membership')
 missing=[]
 for group in graph['cinematics']:
  for entry in group['entries']:
   for element in entry['elements']:
    if element['type']=='FrostpunkCinematicBasketSlotElement':
     if element['referenceGuid'] not in entries:raise ValueError(('unknown basket-slot target',element['sourceStart']))
     element['basketTarget']=entries[element['referenceGuid']]
     slots.append({'cinematicGroup':group['name'],'cinematicEntry':entry['name'],'elementIndex':entry['elements'].index(element),'floatField0':element['floatField0'],'target':element['basketTarget'],'sourceStart':element['sourceStart']})
    elif element['type']=='FrostpunkCinematicSlideElement':
     key=element['catalogReference'][1:]
     if not any(row['key']==key for row in rows):missing.append({'key':key,'sourceStart':element['sourceStart'],'cinematicGroup':group['name'],'cinematicEntry':entry['name']})
 parameters={p['name']:p for p in graph['parameters']}
 if len(parameters)!=len(graph['parameters']):raise ValueError('duplicate dynamic text parameter')
 used_parameters=set()
 import re
 for key in used:
  for name in re.findall(r'\{([^{}]+)\}',source[key][0]['value']):
   if name not in parameters:raise ValueError(('unbound cinematic text parameter',name,key))
   used_parameters.add(name)
 graph['bindings']={'catalogOccurrences':sum(used.values()),'basketSlots':slots,'referencedParameters':sorted(used_parameters),'slideReferencesAbsentFromEnglishInventory':missing}
 return graph

class Writer:
 def __init__(self):self.out=bytearray()
 def raw(self,x):self.out.extend(x)
 def u8(self,x):self.raw(bytes([x]))
 def u32(self,x):self.raw(struct.pack('<I',x))
 def i32(self,x):self.raw(struct.pack('<i',x))
 def f32(self,x):self.raw(struct.pack('<f',x))
 def guid(self,x):self.raw(bytes.fromhex(x))
 def zstr(self,x):self.u8(1);self.raw(x.encode('utf-8','surrogateescape')+b'\0')
 def shortstr(self,x):b=x.encode('ascii');self.u8(len(b));self.raw(b)
 def conditions(self,x):
  self.u32(len(x))
  for node in x:self.boolean(node)
 def boolean(self,node):
  typ=node['type'];self.zstr(typ)
  if typ=='BooleanOperationExpression':self.u32(node['operation']);self.conditions(node['children'])
  elif typ in ['IntegerComparisonExpression','FloatComparisonExpression']:self.numeric(node['left']);self.u32(node['operation']);self.numeric(node['right'])
  elif typ in ['FrostpunkSociotechIsActiveExpression','FrostpunkUnlockCheckExpression','FrostpunkPolicyIsActiveExpression','FrostpunkAgentLabelCheckExpression']:self.guid(node['referenceGuid']);self.u8(node['flag'])
  elif typ=='FrostpunkPredefinedBooleanExpressionExpression':self.guid(node['referenceGuid'])
  elif typ=='FrostpunkAgentIsLostExpression':
   for flag in node['flags']:self.u8(flag)
  else:raise ValueError(('unknown boolean writer type',typ))
 def numeric(self,node):self.shortstr(node['type']);self.numeric_payload(node)
 def numeric_payload(self,node):
  typ=node['type']
  if typ=='ConstantIntegerExpression':self.i32(node['value'])
  elif typ=='ConstantFloatExpression':self.f32(node['value'])
  elif typ in ['FrostpunkGameplayStatisticValueExpression','FrostpunkDilemmaChoiceSelectionCountExpression','FrostpunkSettlementPopulationCountExpression']:self.guid(node['referenceGuid'])
  elif typ in ['FrostpunkAbilityUseCountExpression','FrostpunkUnloadedAgentsCountExpression','FrostpunkAgentLossCountExpression']:self.guid(node['referenceGuid']);self.u8(node['flag'])
  elif typ=='FrostpunkFinishedQuestCountExpression':self.guid(node['referenceGuid']);self.u32(node['option'])
  elif typ in ['FrostpunkEvacuationMaxCapacityFillPercentageExpression','FrostpunkEvacuationCapacityFillPercentageExpression','FrostpunkEvacuationProvisionsUsagePercentageExpression']:self.u8(node['flag'])
  elif typ=='FrostpunkVariableValueIntegerExpression':self.u8(node['flag']);self.zstr(node['variable'])
  elif typ=='CountExpression':self.selector(node['selector'])
  elif typ=='ArithmeticIntegerExpression':
   self.u32(node['operation']);self.u32(len(node['children']))
   for child in node['children']:self.zstr(child['type']);self.numeric_payload(child)
  else:raise ValueError(('unknown numeric writer type',typ))
 def selector(self,node):
  self.shortstr(node['type'])
  if node['type']!='FrostpunkAllAgentsSelector':raise ValueError('unknown selector writer type')
  for value in node['options']:self.i32(value)
  self.conditions(node['conditions'])
 def sequence_header(self,node):
  self.u32(node['field0']);self.u8(node['flag']);self.i32(node['option']);self.u32(len(node['pairs']))
  for pair in node['pairs']:
   for value in pair:self.f32(value)
  for value in node['rangeFields']:self.f32(value)
 def element(self,node):
  typ=node['type'];self.zstr(typ);self.f32(node['floatField0'])
  if typ in ['FrostpunkCinematicFadeInOutElement','FrostpunkCinematicPlayPreloadedTimelapseElement']:self.raw(bytes.fromhex(node['opaqueFields']))
  elif typ in ['FrostpunkCinematicPreloadTimelapseElement','FrostpunkCinematicPlaySoundElement','FrostpunkCinematicBasketSlotElement','FrostpunkCinematicUIDilemmaPanelElement']:self.guid(node['referenceGuid'])
  elif typ in ['FrostpunkCinematicToggleTimerModeElement','FrostpunkCinematicToggleSceneRenderingElement']:self.u8(node['flag'])
  elif typ=='FrostpunkCinematicStopSoundElement':self.f32(node['floatField1'])
  elif typ=='FrostpunkCinematicSequenceElement':self.zstr(node['sequence']);self.u8(node['flag'])
  elif typ=='FrostpunkCinematicVideoElement':
   self.zstr(node['video'])
   if node['subtitleKey'] is None:self.u8(0)
   else:self.zstr(node['subtitleKey'])
  elif typ=='FrostpunkCinematicUIGameOverPanelElement':self.zstr(node['panelKey'])
  elif typ=='FrostpunkCinematicGlobalAppearanceStatusElement':self.u8(node['flag']);self.zstr(node['status'])
  elif typ=='FrostpunkCinematicSlideElement':self.raw(bytes.fromhex(node['opaqueFields']));self.zstr(node['style']);self.zstr(node['catalogReference'])
  else:raise ValueError(('unknown element writer type',typ))
 def parameter(self,node):
  typ=node['type'];self.zstr(typ);self.zstr(node['name'])
  if typ=='FrostpunkIntegerTextParameter':self.numeric(node['expression'])
  elif typ=='FrostpunkTemperatureTextParameter':
   for value in node['integerFields']:self.i32(value)
   self.u8(node['flag'])
  elif typ!='FrostpunkCityNameTextParameter':raise ValueError(('unknown parameter writer type',typ))

def encode_cinematics(graph):
 """Re-encode in memory for preservation tests; no game/config file is written."""
 w=Writer()
 for value in graph['header']:w.f32(value)
 w.guid(graph['identity']);w.u32(len(graph['presets']))
 for node in graph['presets']:w.u8(1);w.zstr(node['name']);w.guid(node['guid']);w.zstr(node['symbol'])
 w.u32(len(graph['baskets']))
 for basket in graph['baskets']:
  w.u8(1);w.zstr(basket['name']);w.guid(basket['guid']);w.u32(len(basket['entries']))
  for entry in basket['entries']:
   w.u8(1);w.zstr(entry['name']);w.guid(entry['guid']);w.u32(len(entry['parts']))
   for part in entry['parts']:
    w.conditions(part['conditions']);w.sequence_header(part['sequenceHeader']);w.u32(len(part['lines']))
    for line in part['lines']:
     w.conditions(line['conditions']);w.zstr(line['catalogReference'])
     for value in line['floatFields']:w.f32(value)
     w.guid(line['presetGuid'])
 w.u32(len(graph['cinematics']))
 for group in graph['cinematics']:
  w.u8(1);w.zstr(group['name']);w.guid(group['guid']);w.u32(len(group['entries']))
  for entry in group['entries']:
   w.u8(1);w.zstr(entry['name']);w.guid(entry['guid']);w.u32(len(entry['elements']))
   for element in entry['elements']:w.element(element)
 w.u32(len(graph['parameters']))
 for node in graph['parameters']:w.parameter(node)
 return bytes(w.out)

def build_report(data,rows,inventory_sha256):
 graph=bind_inventory(decode_cinematics(data),rows)
 if encode_cinematics(graph)!=data:raise ValueError('cinematic config round-trip mismatch')
 graph['sourceInventorySha256']=inventory_sha256
 graph['verification']={'exactEof':True,'binaryRoundTrip':'byte-exact','baskets':len(graph['baskets']),'basketEntries':sum(len(b['entries']) for b in graph['baskets']),'parts':sum(1 for _ in iter_parts(graph)),'catalogOccurrences':graph['bindings']['catalogOccurrences'],'cinematicGroups':len(graph['cinematics']),'cinematicEntries':sum(len(g['entries']) for g in graph['cinematics']),'basketSlotReferences':len(graph['bindings']['basketSlots']),'textParameters':len(graph['parameters'])}
 graph['limitations']=[
  'Offline structural decoding and exact source preservation only; not runtime/visual or editorial acceptance.',
  'Keep serialized list order. Float fields are retained without claiming validated start/duration semantics or observed playback.',
  'Expression operation codes, flags, selector options and external leaf GUID meanings remain uninterpreted; no reachable-state evaluator or cross-basket feasibility proof.',
  'Fixed-size opaque appearance payloads are preserved, not decoded semantically. Unsupported types/layouts reject.',
  'Configured slide references absent from the stored English inventory are listed separately; do not invent text or infer invisibility. Existing full-source completeness gate remains open.'
 ]
 return graph

def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--config',type=Path,default=ROOT/'localization/assets/common/configs/frostpunkcinematicsconfig.bin')
 parser.add_argument('--inventory',type=Path,default=ROOT/'localization/source/english-occurrences.jsonl')
 parser.add_argument('--output',type=Path,help='Write a reproducible structure report; does not write a game binary.')
 args=parser.parse_args();data=args.config.read_bytes();inventory=args.inventory.read_bytes()
 report=build_report(data,[json.loads(line) for line in inventory.splitlines()],hashlib.sha256(inventory).hexdigest())
 if args.output:args.output.write_text(json.dumps(report,ensure_ascii=True,separators=(',',':'))+'\n')
 print(json.dumps({'configSha256':report['configSha256'],'sourceInventorySha256':report['sourceInventorySha256'],'verification':report['verification'],'unresolvedSlideReferences':len(report['bindings']['slideReferencesAbsentFromEnglishInventory']),'runtimeVisual':'not-run','semanticSelection':'needs-review'},indent=2))
if __name__=='__main__':main()
