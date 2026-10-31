import json,sys,os
rs=[json.loads(l) for l in open("localization/locales/ru/audit/semantic-20261101/paired-corpus.jsonl")]
a=int(sys.argv[1]);limit=int(sys.argv[2]) if len(sys.argv)>2 else 21000;sel=[];chars=0
for r in rs[a:]:
 size=len(r["source"])+len(r["target"])+80
 if chars+size>limit and sel:break
 if r["ordinal"]==330:raise ValueError("credits require tracked subunits")
 sel.append(r);chars+=size
ks=[r["key"] or r["id"] for r in sel];prefix=os.path.commonprefix(ks).rsplit("/",1)[0]+"/" if "/" in os.path.commonprefix(ks) else ""
print("ROOT",prefix);prev=None
for r in sel:
 k=(r["key"] or r["id"])[len(prefix):];parent=k.rsplit("/",1)[0] if "/" in k else ""
 if parent!=prev:print("P",parent);prev=parent
 print(r["id"].replace("english.lang:",""),k.rsplit("/",1)[-1],json.dumps(r["source"],ensure_ascii=False),"=>",json.dumps(r["target"],ensure_ascii=False))
print("END",a,a+len(sel))
