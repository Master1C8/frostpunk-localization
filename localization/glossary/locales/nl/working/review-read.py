import json,pathlib,hashlib,sys,datetime
p=pathlib.Path(__file__).resolve().parent.parent
sourcePath=pathlib.Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
def sha(b):return hashlib.sha256(b).hexdigest()
def semantic(e):return sha(json.dumps({k:e[k] for k in ('id','term','meaning')},ensure_ascii=False,separators=(',',':')).encode())
mode,name,dimension,begin,end=sys.argv[1:6];begin=int(begin);end=int(end)
s=json.loads(sourcePath.read_text());t=json.loads((p/'candidate.json').read_text())['entries'];assert [e['id'] for e in s]==[e['id'] for e in t]
folder=p/'review'/name;folder.mkdir(exist_ok=True);stem=f'{dimension}-{begin:03}-{end:03}'; snapshot=folder/(stem+'.read.json');receipt=folder/(stem+'.receipt.json')
if mode=='emit':
 assert not snapshot.exists()
 data={'layer':name,'dimension':dimension,'rangeInclusive':[begin,end],'sourceRawSha256':sha(sourcePath.read_bytes()),'targetArtifactSha256':sha((p/'candidate.json').read_bytes()),'protocolSha256':sha((p/'review/protocol.json').read_bytes()),'ruleSha256':sha(pathlib.Path('localization/glossary/glossary-rules.md').read_bytes()),'decisionSha256':sha((p/'decisions.json').read_bytes()),'referenceSha256':sha((p/'working/reference.json').read_bytes()),'entries':[]}
 for i in range(begin-1,end):
  row={'id':s[i]['id'],'sourceSemanticSha256':semantic(s[i]),'targetSemanticSha256':semantic(t[i]),'target':{k:t[i][k] for k in ('term','meaning')}}
  if dimension=='bilingual':row['source']={k:s[i][k] for k in ('term','meaning')}
  data['entries'].append(row)
  print(f"{i+1} {s[i]['id']}")
  if dimension=='bilingual':print('EN '+s[i]['term']+' | '+s[i]['meaning'])
  print('NL '+t[i]['term']+' | '+t[i]['meaning'])
 snapshot.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
 print(f'END {name} {dimension} {begin}-{end}: {end-begin+1} complete entries; term and meaning.')
elif mode=='accept':
 assert snapshot.exists() and not receipt.exists()
 data=json.loads(snapshot.read_text());findings=json.loads(sys.argv[6])
 data.update(snapshotFile=snapshot.name,snapshotSha256=sha(snapshot.read_bytes()),actualFieldsRead=['term','meaning'],dimensionsRead=([ 'fidelity','concept-uses','referents','qualifications','mechanic-distinction'] if dimension=='bilingual' else ['idiom','grammar','agreement','readability']),readStatus='complete',unreadIds=[],truncationGaps=[],findings=findings,reviewType='self-review; same author/model; not independent',recordedAt=datetime.datetime.now(datetime.timezone.utc).isoformat())
 receipt.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n');print('Recorded',receipt.name,len(data['entries']),'entries; findings',len(findings))
