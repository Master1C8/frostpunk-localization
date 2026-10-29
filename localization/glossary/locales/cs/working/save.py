import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json')
EXPECTED = '915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05'
assert hashlib.sha256(SOURCE.read_bytes()).hexdigest() == EXPECTED
source = json.loads(SOURCE.read_text())
lines = (ROOT / 'working/draft.tsv').read_text().splitlines()
entries = []
for row, line in zip(source, lines):
    term, meaning = line.split('\t')
    assert term.strip() and meaning.strip()
    entries.append(dict(id=row['id'], term=term, meaning=meaning))
assert len(lines) == len(entries) <= 316
candidate = dict(locale='cs', sourceRawSha256=EXPECTED, entries=entries)
(ROOT / 'candidate.json').write_text(json.dumps(candidate, ensure_ascii=False, indent=2)+'\n')
(ROOT / 'working/size-export.json').write_text(json.dumps(dict(sourceLocale='cs', entries=entries), ensure_ascii=False, indent=2)+'\n')
checkpoint = json.loads((ROOT / 'working/checkpoint.json').read_text())
checkpoint['draftedIds'] = [e['id'] for e in entries]
checkpoint['candidateSha256'] = hashlib.sha256((ROOT / 'candidate.json').read_bytes()).hexdigest()
(ROOT / 'working/checkpoint.json').write_text(json.dumps(checkpoint, ensure_ascii=False, indent=2)+'\n')
print(json.dumps({'drafted':len(entries), 'candidateSha256':checkpoint['candidateSha256']}))
