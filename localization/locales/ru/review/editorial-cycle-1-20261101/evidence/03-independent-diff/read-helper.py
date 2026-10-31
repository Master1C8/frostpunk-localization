import json,pathlib,sys,hashlib
b=pathlib.Path("localization/locales/ru/review/editorial-cycle-1-20261101")
r=[json.loads(l) for l in (b/"review-rows.jsonl").read_text().splitlines()]
a=int(sys.argv[1]);z=int(sys.argv[2]);s=""
for i,x in enumerate(r[a:z],a):
 s+=f"[{i}] {x['id']}\nS {json.dumps(x['source'],ensure_ascii=False)}\nT {json.dumps(x['target'],ensure_ascii=False)}\n"
print(s,end="")
print("END",a,z,"characters",len(s),"sha256",hashlib.sha256(s.encode()).hexdigest())
