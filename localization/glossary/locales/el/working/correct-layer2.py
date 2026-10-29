from pathlib import Path
import json, hashlib

r = Path(__file__).resolve().parents[1]
before = (r / 'candidate.json').read_bytes()
entries = json.loads(before)['entries']
replacements = {
 'frostpunk-winterhome': 'Πόλη με Γεννήτρια· η κατάρρευση της πόλης αποτελεί τον πυρήνα της Πτώσης του Γουίντερχοουμ.',
 'frostpunk-prometheus': 'Αδελφό πλοίο του Ήφαιστου· χάθηκε κατά την αμερικανική αποστολή.',
 'frostpunk-crown-note-author': 'Το φύλο και οι αντωνυμίες δεν έχουν εξακριβωθεί· απαιτείται ουδέτερη διατύπωση. Εικάζεται ότι ήταν το τελευταίο πρόσωπο επικεφαλής της Υπηρεσίας Κοσμημάτων· το σημείωμα απευθύνεται σε πρόσωπο με το όνομα Τζέιμς.'
}
reasons = {
 'frostpunk-winterhome': 'Disambiguate the city as the entity that collapses, rather than its Generator.',
 'frostpunk-prometheus': 'Disambiguate Prometheus as the lost ship, rather than Hephaestus.',
 'frostpunk-crown-note-author': 'Keep the named recipient neutral; the source establishes an addressee, not recipient pronouns.'
}
findings = []
for entry in entries:
 if entry['id'] in replacements:
  old, new = entry['meaning'], replacements[entry['id']]
  assert old != new
  matches = 0
  for p in sorted((r / 'working').glob('batch-*.tsv')):
   lines = p.read_text().splitlines()
   for i, line in enumerate(lines):
    term, meaning = line.split('\t')
    if term == entry['term'] and meaning == old:
     lines[i] = term + '\t' + new
     matches += 1
     p.write_text('\n'.join(lines) + '\n')
  assert matches == 1
  findings.append({'id': entry['id'], 'field': 'meaning', 'before': old, 'after': new, 'reason': reasons[entry['id']], 'status': 'accepted correction'})
q = r / 'review/layer-2-adjudication.json'
assert not q.exists()
q.write_text(json.dumps({'reviewType': 'same-model self-review', 'fullLayerCompletedBeforeCorrections': True, 'beforeTargetRawSha256': hashlib.sha256(before).hexdigest(), 'findings': findings, 'outstandingFindings': []}, ensure_ascii=False, indent=2) + '\n')
print('Applied', len(findings), 'manual meaning corrections to batch sources')
