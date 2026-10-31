#!/usr/bin/env python3
"""Compile coordinator-authored Russian batches into an isolated partial LANG.

Unprocessed records retain English. This is a draft proof artifact, never a
complete localization or runtime acceptance. No installation files are written.
An immutable hash-named artifact is written before the atomic manifest; failure
between writes leaves the previous manifest valid and the new artifact unclaimed.
"""
from pathlib import Path
import collections
import copy
import hashlib
import json
import os
import re
import tempfile

from frostpunk_assets import parse_lang, build_lang
from prepare_source_handoff import TOKEN
from validate_source import validate_target
from frostpunk_credits import DEFAULT_CONTRACT, apply_authored_headings
from frostpunk_subtitles import TRACKS, cues, apply_authored_cues

ROOT = Path(__file__).resolve().parents[1]
LOCALE = ROOT / 'localization/locales/ru'
SOURCE_SHA = 'de699eadec1bae4a6e538be511cc0569946c6ed29383ddbdcf6115e6095bacd2'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON key: ' + key)
        result[key] = value
    return result


def validate_authored_value(identity, value, original, unchanged, empty_locks):
    """Reject blank targets except explicit, protected, exact empty-source holds."""
    if isinstance(value, str):
        if value.strip():
            return
        reason = unchanged.get(identity) if isinstance(unchanged, dict) else None
        if (value == original == '' and identity in empty_locks
                and isinstance(reason, str) and reason.strip()):
            return
    raise ValueError('Empty/non-text translation: ' + identity)


def main():
    source_bytes = (ROOT / 'localization/assets/localizations/english.lang').read_bytes()
    if sha(source_bytes) != SOURCE_SHA:
        raise ValueError('Original English input differs')
    inventory_bytes = (ROOT / 'localization/source/english-occurrences.jsonl').read_bytes()
    inventory = [json.loads(line) for line in inventory_bytes.splitlines()]
    glossary_sha = sha((ROOT / 'localization/glossary/glossary.json').read_bytes())
    source = parse_lang(source_bytes)
    preservation = json.loads(
        (ROOT / 'localization/source/preserve-exactly.json').read_bytes(),
        object_pairs_hook=unique_object)
    empty_locks = {item['id'] for item in preservation['wholeValueLocks']
                   if item['value'] == ''}
    target = copy.deepcopy(source)
    authored = {}
    batches = []
    credits_headings = 0
    subtitle_cues = 0
    for path in sorted((LOCALE / 'batches').glob('*.json')):
        raw = path.read_bytes()
        batch = json.loads(raw, object_pairs_hook=unique_object)
        if (batch['locale'], batch['sourceLocale']) != ('ru', 'en'):
            raise ValueError('Unexpected locale: ' + str(path))
        if batch['sourceInventorySha256'] != sha(inventory_bytes):
            raise ValueError('Inventory binding differs: ' + str(path))
        if batch['sourceGlossaryRawSha256'] != glossary_sha:
            raise ValueError('English glossary binding differs: ' + str(path))
        values = dict(batch['translations'])
        derived_inputs = []
        if 'creditsHeadings' in batch:
            headings_path = (ROOT / batch['creditsHeadings']).resolve()
            if not headings_path.is_relative_to(LOCALE.resolve()):
                raise ValueError('Credits wording path is outside the locale')
            headings_raw = headings_path.read_bytes()
            headings = json.loads(headings_raw, object_pairs_hook=unique_object)
            contract_raw = DEFAULT_CONTRACT.read_bytes()
            contract = json.loads(contract_raw, object_pairs_hook=unique_object)
            if (headings['locale'] != 'ru' or headings['sourceId'] != 'english.lang:330'
                    or source[330]['key'] != 'CREDITS'
                    or headings['sourceContractSha256'] != sha(contract_raw)
                    or headings['sourceValueSha256'] != contract['sourceValueSha256']):
                raise ValueError('Credits source/locale binding differs')
            if set(headings['authoredSpans']) != {s['id'] for s in contract['editableSpans']}:
                raise ValueError('Credits heading coverage differs')
            if headings['targetGlossaryDraftSha256'] != sha((ROOT / 'localization/glossary/locales/ru/draft.json').read_bytes()):
                raise ValueError('Credits target glossary binding differs')
            if 'english.lang:330' in values:
                raise ValueError('Credits supplied both directly and as headings')
            values['english.lang:330'] = apply_authored_headings(
                source[330]['value'], headings['authoredSpans'], contract)
            credits_headings += len(headings['authoredSpans'])
            derived_inputs.append({'path': str(headings_path.relative_to(ROOT)),
                                   'sha256': sha(headings_raw)})
        if 'subtitleCues' in batch:
            cue_path = (ROOT / batch['subtitleCues']).resolve()
            if not cue_path.is_relative_to(LOCALE.resolve()):
                raise ValueError('Subtitle wording path is outside the locale')
            cue_raw = cue_path.read_bytes()
            wording = json.loads(cue_raw, object_pairs_hook=unique_object)
            if (wording['locale'] != 'ru'
                    or wording['sourceLangSha256'] != SOURCE_SHA
                    or wording['sourceInventorySha256'] != sha(inventory_bytes)
                    or wording['targetGlossaryDraftSha256'] != sha((ROOT / 'localization/glossary/locales/ru/draft.json').read_bytes())):
                raise ValueError('Subtitle source/locale/glossary binding differs')
            if set(wording['tracks']) != {f'english.lang:{i}' for i in TRACKS}:
                raise ValueError('Subtitle track coverage differs')
            for ordinal, (key, count) in TRACKS.items():
                identity = f'english.lang:{ordinal}'
                track = wording['tracks'][identity]
                original = source[ordinal]['value']
                if (source[ordinal]['key'] != 'UI/IntroSubtitles/' + key
                        or track['sourceValueSha256'] != sha(original.encode('utf-8'))
                        or len(cues(original)) != count):
                    raise ValueError('Subtitle track source binding differs')
                if identity in values:
                    raise ValueError('Subtitle supplied both directly and as cues')
                values[identity] = apply_authored_cues(original, track['cues'])
                subtitle_cues += count
            derived_inputs.append({'path': str(cue_path.relative_to(ROOT)), 'sha256': sha(cue_raw)})
        for identity, value in values.items():
            if identity in authored:
                raise ValueError('Occurrence authored by multiple batches: ' + identity)
            if not re.fullmatch(r'english\.lang:\d+', identity):
                raise ValueError('Malformed occurrence identity: ' + identity)
            ordinal = int(identity.split(':')[1])
            if ordinal >= len(source) or source[ordinal]['ordinal'] != ordinal:
                raise ValueError('Unknown occurrence: ' + identity)
            validate_authored_value(identity, value, source[ordinal]['value'],
                                    batch.get('intentionalUnchanged'), empty_locks)
            # Deliberately narrow: digit runs are a structural safeguard, not a
            # numerical/semantic audit. Protected markup is compared separately.
            digits = lambda text: collections.Counter(re.findall(r'\d+', TOKEN.sub('', text)))
            if digits(source[ordinal]['value']) != digits(value):
                raise ValueError('Plain digit runs changed: ' + identity)
            target[ordinal]['value'] = value
            authored[identity] = str(path.relative_to(ROOT))
        evidence = {'path': str(path.relative_to(ROOT)), 'sha256': sha(raw),
                    'strings': len(values)}
        if derived_inputs:
            evidence['derivedInputs'] = derived_inputs
        batches.append(evidence)
    validate_target(source, target)
    built = build_lang(target)
    decoded = parse_lang(built)
    validate_target(source, decoded)
    if [(r['key'], r['value']) for r in decoded] != [(r['key'], r['value']) for r in target]:
        raise ValueError('Compiled LANG read-back differs')
    changed = {f"english.lang:{a['ordinal']}" for a, b in zip(source, decoded)
               if a['value'] != b['value']}
    if not changed.issubset(authored):
        raise ValueError('Unauthored source occurrence changed')
    output = LOCALE / 'build'
    output.mkdir(exist_ok=True)
    artifact = output / ('draft.' + sha(built) + '.lang')
    if artifact.exists():
        if artifact.read_bytes() != built:
            raise ValueError('Existing hash-named artifact differs')
    else:
        with artifact.open('xb') as handle:
            handle.write(built)
    if artifact.read_bytes() != built:
        raise ValueError('Written artifact differs')
    manifest = {
        'schemaVersion': 1, 'status': 'partial draft; not release-ready',
        'locale': 'ru', 'sourceLocale': 'en', 'sourceLangSha256': SOURCE_SHA,
        'sourceInventorySha256': sha(inventory_bytes), 'sourceGlossaryRawSha256': glossary_sha,
        'validationDependencies': {name: sha((ROOT / name).read_bytes()) for name in (
            'tools/build_ru_draft.py', 'tools/frostpunk_assets.py',
            'tools/prepare_source_handoff.py', 'tools/frostpunk_credits.py',
            'tools/frostpunk_source_adjudication.py',
            'localization/source/held-display-adjudication.json',
            'tools/frostpunk_subtitles.py',
            'tools/validate_source.py', 'localization/source/preserve-exactly.json',
            'localization/source/credits-contract.json')},
        'authoredStrings': len(authored), 'changedStrings': len(changed),
        'authoredCreditsHeadings': credits_headings,
        'authoredSubtitleCues': subtitle_cues,
        'totalRecords': len(source),
        'knownDisplayCandidates': sum(r['role'] in ('display', 'mixed') for r in inventory),
        'heldClassificationUnits': sum(r['role'].startswith('held') for r in inventory),
        'batches': batches, 'artifact': str(artifact.relative_to(ROOT)),
        'artifactSha256': sha(built), 'artifactBytes': len(built),
        'protectionValidation': 'passed across every record', 'binaryReadBack': 'passed',
        'unprocessedRecords': 'retain original English; no official Russian wording used',
        'editorialAcceptance': 'pending full semantic and diff audits',
        'runtime': 'not-run', 'installationChanged': False,
    }
    with tempfile.NamedTemporaryFile(dir=output, prefix='.ru-draft-manifest-', delete=False) as handle:
        temporary = Path(handle.name)
        handle.write((json.dumps(manifest, ensure_ascii=False, indent=2) + '\n').encode())
    os.replace(temporary, output / 'draft-manifest.json')
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
