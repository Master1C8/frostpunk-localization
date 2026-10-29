from pathlib import Path
import json,hashlib,sys
ROOT=Path('/Users/antonkrutov/Desktop/frostpunk'); L=ROOT/'localization/glossary/locales/uk'; S=Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
def sha(b):return hashlib.sha256(b).hexdigest()
def sem(e):return sha(json.dumps(e,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
src=json.loads(S.read_bytes()); assert sha(S.read_bytes())=='915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'
if sys.argv[1]=='build':
 rows=[]
 for p in sorted((L/'working').glob('batch-*.tsv')):
  for line in p.read_text().splitlines():
   t,m=line.split('\t'); rows.append((t,m))
 assert len(rows)<=len(src)
 entries=[{'id':e['id'],'term':t,'meaning':m} for e,(t,m) in zip(src,rows)]
 (L/'candidate.json').write_text(json.dumps({'locale':'uk','sourceRawSha256':sha(S.read_bytes()),'entries':entries},ensure_ascii=False,indent=2)+'\n')
 (L/'working/size-export.json').write_text(json.dumps({'sourceLocale':'uk','entries':entries},ensure_ascii=False,indent=2)+'\n')
 print('saved',len(entries))
elif sys.argv[1]=='read':
 a,b=map(int,sys.argv[2:4]); target=json.loads((L/'candidate.json').read_text())['entries'] if (L/'candidate.json').exists() else []
 mode=sys.argv[4] if len(sys.argv)>4 else 'source'
 for i in range(a-1,b):
  s=src[i];print(f'{i+1} {s["id"]}')
  if mode!='native': print('EN:',s['term'],'|',s['meaning'])
  if mode!='source':print('UK:',target[i]['term'],'|',target[i]['meaning'])
