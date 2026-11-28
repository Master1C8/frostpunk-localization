"""Apply pinned, editorially checked Bulgarian wording to complete ordinary packets."""

import argparse
from collections import defaultdict
from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import re
import struct
from tempfile import NamedTemporaryFile

import save_continuation as save
import validate_text as validate
from ordinary_scope import ordinary_prefix

LOCALE = save.LOCALE
CHECKPOINT = LOCALE / 'continuation.json'


def retain_bytes(path, data):
    if path.exists():
        assert path.read_bytes() == data, path
        return
    with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def full_replay(output, inputs):
    """Use the existing verifier on exactly the accepted input set."""
    class FrozenPath(type(Path())):
        def glob(self, pattern):
            if self == LOCALE / 'packets' and pattern == '*.json':
                return (LOCALE / name for name in inputs if name.startswith('packets/'))
            return super().glob(pattern)

    binaries = []

    def capture(rows):
        data = build_lang(rows)
        binaries.append(data)
        return data

    previous_locale, previous_output = validate.LOCALE, validate.OUTPUT
    build_lang = validate.build_lang
    validate.LOCALE = FrozenPath(LOCALE)
    validate.OUTPUT = output
    validate.build_lang = capture
    output.mkdir(exist_ok=True)
    try:
        with redirect_stdout(io.StringIO()):
            validate.main()
    finally:
        validate.LOCALE, validate.OUTPUT = previous_locale, previous_output
        validate.build_lang = build_lang
    source, target = binaries
    (receipt,) = output.glob('text-validation-*.json')
    return source, target, receipt.read_bytes()


def prepared_entries(manifest_path, pins):
    manifest = save.read(manifest_path)
    assert manifest['pins'] == pins
    entries = []
    for stream in manifest['streams']:
        batch = validate.load(validate.pin(manifest_path.parent / stream['path'], stream['sha256']))
        assert len(batch) == stream['packets']
        assert sum(len(entry[2]) for entry in batch) == stream['records']
        assert batch[0][0] == stream['firstPacket'] and batch[-1][0] == stream['lastPacket']
        assert 'english.lang:' + next(reversed(batch[-1][2])) == stream['lastStableId']
        entries.extend(batch)
    names = [entry[0] for entry in entries]
    assert names == sorted(set(names))
    return {entry[0]: entry[1:] for entry in entries}


def packet_sort_key(path, packet):
    return packet.get('caseId') == 'ordinary', -len(packet['completePrefix']), path


def main():
    if not __debug__:
        raise RuntimeError('Run with assertions enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--limit', type=int)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(exist_ok=True)

    checkpoint = save.read(CHECKPOINT)
    assert checkpoint['phase'] == 'ordinary-translation'
    verification = checkpoint['verification']
    validate.pin(LOCALE / 'validate_text.py', verification['verifierSha256'])
    baseline = validate.pin(LOCALE / verification['path'], verification['sha256'])
    report = validate.load(baseline)
    assert report['authoredInputs'] == checkpoint['authoredInputs']
    queue = checkpoint['preparedOrdinaryQueue']
    validate.pin(LOCALE / queue['runner'], queue['runnerSha256'])
    assert (LOCALE / queue['runner']).resolve() == Path(__file__).resolve()
    manifest_path = LOCALE / queue['path']
    validate.pin(manifest_path, queue['sha256'])
    entries = prepared_entries(manifest_path, checkpoint['pins'])
    assert queue['lastStableId'] == 'english.lang:' + next(reversed(entries[next(reversed(entries))][1]))
    source_binary, target_binary, replay = full_replay(
        output / f"baseline-{checkpoint['lastVerifiedPacket']}", report['authoredInputs'])
    assert replay == baseline, 'Saved baseline differs from full replay'

    source = validate.parse_lang(source_binary)
    target = validate.parse_lang(target_binary)
    records = [target_binary[slice(*row['sourceSpan'])] for row in target]
    protection = validate.load(validate.pin(
        LOCALE / '../../source/preserve-exactly.json',
        checkpoint['additionalPins']['../../source/preserve-exactly.json']))
    locks = {row['id']: row['value'] for row in protection['wholeValueLocks']}
    spans = {row['id']: row['spans'] for row in protection['spans']}
    ordered = [f"english.lang:{row['ordinal']}" for row in source]
    pending = set(report['pendingDisplayLangIds'])
    assert all(not pending.intersection(case['pendingIds']) for case in report['caseCoverage'].values())
    scopes = defaultdict(list)
    for identity, row in zip(ordered, source):
        if identity in pending:
            scopes[ordinary_prefix(row['key'])].append(identity)
    packets = {
        f"{validate.ordinal(ids[0]):06d}": {
            'packetName': f"{validate.ordinal(ids[0]):06d}",
            'unit': 'complete ordinary contextual group',
            'caseId': 'ordinary',
            'completePrefix': scope,
            'triggerStableId': ids[0],
            'stableIds': ids,
        }
        for scope, ids in scopes.items()
    }
    names = list(packets)
    first = names[0]
    assert packets[first] == checkpoint['nextPacket']
    suffix = [name for name in names if name <= next(reversed(entries))]
    assert suffix and suffix == [name for name in entries if name >= first]
    suffix = suffix[:args.limit]
    authored = set(report['authoredLangIds'])
    changed = set(report['changedLangIds'])
    editable = set(report['editableLangIds'])
    inputs = report['authoredInputs']
    static_inputs = {path: digest for path, digest in inputs.items() if not path.startswith('packets/')}
    packet_inputs = {}
    for path, digest in inputs.items():
        if path.startswith('packets/'):
            sheet = validate.load(validate.pin(LOCALE / path, digest))
            packet_inputs[packet_sort_key(path, sheet)] = digest
    checkpoint['model']['session'] = os.environ['CODEX_SESSION_ID']
    print(f"Full baseline replay matched. Applying {len(suffix)} complete packets.", flush=True)

    for index, name in enumerate(suffix):
        plan = packets[name]
        note, wording, *dispositions = entries[name]
        translations = {'english.lang:' + n: value for n, value in wording.items()}
        reasons = {'english.lang:' + n: reason for n, reason in
                   (dispositions[0] if dispositions else {}).items()}
        assert list(translations) == plan['stableIds']
        assert note.strip() and len(dispositions) <= 1
        prefix = plan['completePrefix']
        members = {identity for identity, row in zip(ordered, source)
                   if identity in pending and (row['key'] == prefix.rstrip('/')
                       or (prefix.endswith('/') and row['key'].startswith(prefix)))}
        assert members == translations.keys(), name
        positions = [validate.ordinal(identity) for identity in translations]
        for identity, position in zip(translations, positions):
            original = source[position]['value']
            translated = translations[identity]
            assert re.findall(r'^\s+|\s+$', original) == re.findall(r'^\s+|\s+$', translated), identity
        validate.apply_values(translations, reasons, source, target, spans, locks)
        edited = []
        for position in positions:
            single = validate.build_lang([dict(target[position], ordinal=0)])
            records[position] = single[8:]
            (decoded,) = validate.parse_lang(single)
            assert decoded['value'] == target[position]['value']
            edited.append(dict(decoded, ordinal=position))
        validate.validate_target([source[position] for position in positions], edited)
        body = b''.join(records)
        target_hash = validate.sha(struct.pack('<II', len(body) + 4, len(source)) + body)

        payload = dict(locale='bg', sourceInventorySha256=report['sourceInventorySha256'],
                       targetGlossaryLayerSha256=report['targetGlossaryLayerSha256'],
                       caseId='ordinary', completePrefix=prefix,
                       editorialCheck=note, translations=translations)
        if reasons:
            payload['intentionalUnchanged'] = reasons
        packet_path = f'packets/{name}.json'
        packet_data = validate.encode(payload)
        packet_inputs[packet_sort_key(packet_path, payload)] = validate.sha(packet_data)
        pending.difference_update(translations)
        authored.update(translations)
        editable.update(translations)
        changed.update(translations.keys() - reasons.keys())
        report.update(authoredInputs=static_inputs | {
                          key[2]: packet_inputs[key] for key in sorted(packet_inputs)},
                      authoredLangIds=[key for key in ordered if key in authored],
                      changedLangIds=[key for key in ordered if key in changed],
                      editableLangIds=[key for key in ordered if key in editable],
                      pendingDisplayLangIds=[key for key in ordered if key in pending],
                      partialLangRoundTripSha256=target_hash)
        receipt_data = validate.encode(report)
        receipt_hash = validate.sha(receipt_data)
        receipt = output / name / f'text-validation-{receipt_hash}.json'
        retain_bytes(LOCALE / packet_path, packet_data)
        receipt.parent.mkdir(exist_ok=True)
        retain_bytes(receipt, receipt_data)
        if index == 0 or index == len(suffix) - 1:
            _, _, full = full_replay(output / f'full-{name}', report['authoredInputs'])
            assert receipt_data == full, (name, 'Incremental receipt differs from full replay')
            print(f"{name}: incremental receipt matched the full verifier byte for byte", flush=True)
        verification.update(path=os.path.relpath(receipt, LOCALE), sha256=receipt_hash,
                            incrementalVerifierSha256=queue['runnerSha256'],
                            editableLangVerified=len(editable), editableLangPending=len(pending))
        next_packet = packets[names[index + 1]] if index + 1 < len(names) else None
        checkpoint.update(authoredInputs=report['authoredInputs'], lastVerifiedPacket=name,
                          nextPacket=next_packet, phase='ordinary-translation' if next_packet
                          else 'semantic-audit')
        save.write_checkpoint(checkpoint, CHECKPOINT)
        if index % 50 == 0 or index == len(suffix) - 1:
            print(f"{name}: {len(editable)} verified, {len(pending)} pending", flush=True)


if __name__ == '__main__':
    main()
