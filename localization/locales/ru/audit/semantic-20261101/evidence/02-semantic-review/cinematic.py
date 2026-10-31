import json,sys
rs={r["id"]:r for r in (json.loads(l) for l in open("localization/locales/ru/audit/semantic-20261101/paired-corpus.jsonl"))}
j=json.load(open("localization/locales/ru/special-cases/contracts-20261101/cinematic-review-order.json"))
def compact(x):
 if isinstance(x,dict):return {k:compact(v) for k,v in x.items() if k not in ["sourceStart","sourceEnd"]}
 if isinstance(x,list):return [compact(v) for v in x]
 return x
a=int(sys.argv[1]);b=int(sys.argv[2])
for n,p in enumerate(j["parts"][a:b],a):
 print("PART",n,p["basket"],p["entry"],p["partIndex"],"conditions",json.dumps(compact(p["conditions"]),ensure_ascii=False))
 for l in p["lines"]:
  r=rs[l["id"]];print(r["id"].split(":")[-1],json.dumps(r["source"],ensure_ascii=False),"=>",json.dumps(r["target"],ensure_ascii=False),"C",json.dumps(compact(l["conditions"]),ensure_ascii=False))
print("END PARTS",a,b)
