#!/usr/bin/env python3
"""Freeze the exact Persian review set after an independently reviewed correction."""
import argparse
import json
from pathlib import Path

from build_fa_cumulative_bridge import ROOT, encode, pin, ref, sha
from frostpunk_assets import parse_lang
from ru_editorial_review_sets import delta_review, ids_hash


def read_scope(bound):
    manifest = json.loads(pin(bound))
    assert manifest['siteLocale'] == 'fa'
    root = (ROOT / bound['path']).parent

    def output(name):
        return pin({'path': root / name, 'sha256': manifest['outputs'][name]})

    closure = json.loads(output('closure.json'))
    assert closure['closureIds'] == output('closure-ids.txt').decode().splitlines()
    assert closure['closureIdsSha256'] == manifest['closureIdsSha256']
    return manifest, closure, output


def native_values(bound):
    static_report = json.loads(pin(bound))
    authored = json.loads(pin(static_report['authored']))
    return {row['id']: (row['source'], row['target']) for row in authored['edits']}


def prepare(old_ref, new_ref, verification_ref, invalidation_ref, destination):
    old, previous_closure, old_output = read_scope(old_ref)
    new, current_closure, new_output = read_scope(new_ref)
    previous = json.loads(pin(verification_ref))
    if previous['siteLocale'] != 'fa' or previous['complete'] is not True:
        raise ValueError('A correction delta requires the complete previous independent review.')
    assert (previous['closure'], previous['target'], previous['native']) == (
        old_ref, old['correctedLang'], old['nativeText'])
    assert previous['reviewedIdsSha256'] == previous_closure['closureIdsSha256']
    assert previous['mandatoryReviewed'] == old['mandatoryRegressionUnits']
    assert old['baseline'] == new['baseline'] and old['cycle'] + 1 == new['cycle']
    assert old_output('mandatory-regressions.json') == new_output('mandatory-regressions.json')
    assert old['currentGlossaryFingerprint'] == new['currentGlossaryFingerprint']

    baseline = json.loads(pin(new['baseline']))
    corpus_ref = {
        'path': (ROOT / new['baseline']['path']).with_name('paired-corpus.jsonl'),
        'sha256': baseline['outputs']['paired-corpus.jsonl'],
    }
    corpus = [json.loads(line) for line in pin(corpus_ref).splitlines()]
    order = [row['id'] for row in corpus]
    assert len(order) == len(set(order)) == 23479
    lang = [parse_lang(pin(doc['correctedLang'])) for doc in (old, new)]
    assert len(lang[0]) == len(lang[1]) == 23475
    corrected = []
    for source, a, b in zip(corpus[:23475], *lang):
        assert (source['ordinal'], source['key']) == (a['ordinal'], a['key']) == (b['ordinal'], b['key'])
        if a['value'] != b['value']:
            corrected.append(source['id'])
    prior_native, current_native = (native_values(doc['nativeText']) for doc in (old, new))
    assert prior_native.keys() == current_native.keys() == set(order[23475:])
    for identity in order[23475:]:
        assert prior_native[identity][0] == current_native[identity][0]
        if prior_native[identity][1] != current_native[identity][1]:
            corrected.append(identity)

    decisions = json.loads(pin(invalidation_ref))
    assert decisions['previousClosure'] == old_ref and decisions['currentClosure'] == new_ref
    invalidation = decisions['invalidations']
    assert invalidation.keys() <= set(previous_closure['closureIds'])
    for item in invalidation.values():
        assert item['reason'].strip()
        pin(item['evidence'])
    selected = delta_review(order, previous_closure, current_closure, corrected,
                            invalidation, decisions['retirementReasons'])
    review_set = set(selected['reviewIds'])
    assert review_set, 'Use the unchanged-hash final gate when nothing needs another read.'
    mandatory = set(json.loads(new_output('mandatory-regressions.json'))['ids'])
    assert mandatory <= set(current_closure['closureIds'])

    files = {}
    index = []
    seen = set()
    for packet in json.loads(new_output('packet-index.json')):
        ids = [identity for identity in packet['ids'] if identity in review_set]
        if not ids:
            continue
        raw = new_output(packet['path'])
        assert sha(raw) == packet['sha256']
        selected_rows = [line for line in raw.splitlines() if json.loads(line)['id'] in review_set]
        assert [json.loads(line)['id'] for line in selected_rows] == ids
        assert seen.isdisjoint(ids)
        seen.update(ids)
        payload = b'\n'.join(selected_rows) + b'\n'
        files[packet['path']] = payload
        index.append({'path': packet['path'], 'ids': ids, 'sha256': sha(payload),
                      'completeContext': {'path': str(Path(new_ref['path']).with_name(packet['path'])),
                                          'sha256': packet['sha256']}})
    assert seen == review_set
    files['packet-index.json'] = encode(index)
    files['review-ids.txt'] = ('\n'.join(selected['reviewIds']) + '\n').encode()
    assert sha(files['review-ids.txt']) == ids_hash(selected['reviewIds'])
    manifest = {
        'siteLocale': 'fa', 'previousClosure': old_ref, 'currentClosure': new_ref,
        'previousVerification': verification_ref, 'invalidationEvidence': invalidation_ref,
        'target': new['correctedLang'], 'native': new['nativeText'],
        'reviewedMandatoryStillApplicable': len(mandatory - review_set),
        'mandatoryToReview': len(mandatory & review_set), 'decision': selected,
        'outputs': {name: sha(raw) for name, raw in files.items()},
    }
    destination.mkdir()
    for name, raw in files.items():
        with (destination / name).open('xb') as stream:
            stream.write(raw)
    with (destination / 'manifest.json').open('xb') as stream:
        stream.write(encode(manifest))
    return ref(destination / 'manifest.json')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Use enabled assertions.')
    parser = argparse.ArgumentParser(description=__doc__)
    for argument in ('previous-closure', 'current-closure', 'previous-verification', 'invalidations', 'output'):
        parser.add_argument('--' + argument, type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if ROOT / 'dist' not in output.parents or output.exists():
        parser.error('Choose a fresh scope directory under dist/.')
    refs = [ref(path.resolve()) for path in (
        args.previous_closure, args.current_closure, args.previous_verification, args.invalidations)]
    print(json.dumps(prepare(*refs, output)))
