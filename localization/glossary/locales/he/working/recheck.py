import sys,json
import tools as t
s=t.source();c=t.candidate()['entries'];batch=json.loads((t.ROOT/'review/correction-batch-1.json').read_text());ids=batch['dependencyClosureIds'];selected=[i for i,e in enumerate(s) if e['id'] in ids]
cmd,dim=sys.argv[1:3]
if cmd=='read':
 for i in selected:
  print(str(i+1)+' '+s[i]['id'])
  if dim=='fidelity':print('EN: '+s[i]['term']+' | '+s[i]['meaning'])
  print('HE: '+c[i]['term']+' | '+c[i]['meaning'])
elif cmd=='receipt':
 layer=sys.argv[3];p=t.ROOT/'review'/f'{layer}-closure-batch-1-{dim}.json';assert not p.exists()
 base=json.loads((t.ROOT/'review/layer-1-fidelity-001-064.json').read_text())['identities']
 for v in base.values():v['sha256']=t.sha(__import__('pathlib').Path(v['path']).read_bytes())
 t.save(p,{'layer':layer,'dimension':dim,'reviewType':'self-review','readPurpose':'Full dependency closure recheck after correction batch 1','ids':ids,'fieldsRead':['id','term','meaning'],'sourceFieldsRead':['id','term','meaning'] if dim=='fidelity' else [],'completeRead':True,'unreadIds':[],'truncationGaps':[],'identities':base,'entries':[{'id':s[i]['id'],'sourceSemanticSha256':t.semantic(s[i]),'targetSemanticSha256':t.semantic(c[i])} for i in selected],'findings':json.loads(sys.stdin.read())})
 print(p.name,len(ids))
