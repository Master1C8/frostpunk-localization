from pathlib import Path
import json,hashlib,shutil
L=Path('localization/glossary/locales/uk'); c=json.loads((L/'candidate.json').read_text()); old=(L/'candidate.json').read_bytes();shutil.copyfile(L/'candidate.json',L/'working/draft-v1.json')
changes={
17:{'meaning':'Релігійна група для забезпечення порядку на шляху Віри; також назва її будівлі й закону, що її відкриває.'},
20:{'meaning':'Катастрофічна буря, центральна подія сценарію «Новий дім», з наслідками у сценарії «На межі».'},
22:{'meaning':'Місто, пов’язане з аванпостом у сценарії «На межі».'},
26:{'meaning':'Поселення, що виробляє їжу у сценарії «На межі»; відрізняти власну назву від звичайних гарячих джерел.'},
27:{'meaning':'Поселення, пов’язане з постачанням деревини у сценарії «На межі».'},
28:{'meaning':'Вуглевидобувне поселення, у якому живуть діти, у сценарії «На межі».'},
29:{'meaning':'Аванпост гравця у сценарії «На межі».'},
225:{'meaning':'Харчовий закон, що дозволяє виготовляти із Сирих продуктів більшу кількість менш ситних пайків.'},
254:{'meaning':'Займенники: «він/його». Автор розвідувального журналу, пов’язаного з HM «Резолюшн».'},
258:{'meaning':'Гендер і займенники не встановлені; формулювання нейтральні. Обіймає посаду адміністратора поселення; підпис стоїть на листі про відставку з Третьої колонії.'},
268:{'term':'Нансенів пункт спостереження за бурями'},
292:{'meaning':'Відкривають рівень досліджень.'},
293:{'meaning':'Відкривають рівень досліджень.'},
307:{'meaning':'Найхолодніша іменована категорія температури в приміщенні; також може описувати стан містянина, що потерпає від холоду.'},
314:{'term':'Особи, що написали записку про хімічний завод'},
315:{'term':'Особа, що написала записку про коронні коштовності'},
316:{'term':'Особа, що написала листа до газети'}
}
reasons={17:'Enforcement was narrowed to punitive action without source support.',20:'Add scenario noun to govern the quoted title naturally.',22:'Add scenario noun before the title.',26:'Add scenario noun before the title.',27:'Add scenario noun before the title.',28:'Add scenario noun before the title.',29:'Add scenario noun before the title.',225:'Disambiguate greater quantity from lower satiety.',254:'Preserve HM without guessing a monarch or expanding the prefix.',258:'Restore the administrator role rather than an abstract activity; keep gender neutral.',268:'Repair the attachment of storm watching to the post.',292:'Plural agreement with the term.',293:'Plural agreement with the term.',307:'Exposure does not establish a medical diagnosis of hypothermia.',314:'Restore human plural referents rather than abstract authorship.',315:'Restore a human referent with grammatically neutral wording.',316:'Restore a human referent with grammatically neutral wording.'}
findings=[]
for n,fields in changes.items():
 e=c['entries'][n-1];findings.append({'id':e['id'],'ordinal':n,'dimensions':['fidelity','native'] if n in [17,254,258,307,314,315,316] else ['native'],'finding':reasons[n],'before':{k:e[k] for k in fields},'correction':fields,'status':'corrected-pending-closure-reread'});e.update(fields)
# Explicit dependency closure includes related scenario/cross-reference/identity concepts.
closure=sorted(set(changes)|{5,17,18,33,38,83,84,104,235,236,237,238,241,253,255,256,257,259,260,261,262,263,264,267,276,279,281,287,294,295,302,303,304,305,306,308,313})
report={'reviewType':'self-review','layer':'layer-1','inputCandidateSha256':hashlib.sha256(old).hexdigest(),'coverage':{'fidelity':316,'native':316},'findings':findings,'adjudication':'All complete layer-1 reads finished before this single authored correction batch. Changes repair fidelity or grammar, not taste. No source expansion.','dependencyClosureOrdinals':closure,'dependencyRationale':'All changed entries plus their named people, scenario/title identities, enforcement branch/building/ability concepts, technology neighbors, ordered temperature sequence, and anonymous-person neutrality rule uses. Unchanged terms and meanings retain semantic hashes.'}
(L/'review/layer-1-findings.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
# Persist corrections in draft recipe so a rebuild preserves them.
for p in sorted((L/'working').glob('batch-*.tsv')):
 start=(int(p.stem.split('-')[1])-1)*64
 rows=[]
 for i,line in enumerate(p.read_text().splitlines()):
  e=c['entries'][start+i];rows.append(e['term']+'\t'+e['meaning'])
 p.write_text('\n'.join(rows)+'\n')
(L/'working/closure.json').write_text(json.dumps(closure)+'\n')
print('corrected',len(changes),'closure',len(closure))
