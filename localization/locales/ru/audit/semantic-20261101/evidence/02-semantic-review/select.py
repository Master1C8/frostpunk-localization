import json,sys
rs=[json.loads(l) for l in open("localization/locales/ru/audit/semantic-20261101/paired-corpus.jsonl")]
a=int(sys.argv[1]);b=int(sys.argv[2]);prev=None
for r in rs[a:b]:
 k=r["key"] or r["id"];parent=k.rsplit("/",1)[0] if "/" in k else k
 if parent!=prev:print("P",parent);prev=parent
 print(r["id"].replace("english.lang:",""),k.rsplit("/",1)[-1],r["role"],json.dumps(r["source"],ensure_ascii=False),"=>",json.dumps(r["target"],ensure_ascii=False))
print("END",a,b)
