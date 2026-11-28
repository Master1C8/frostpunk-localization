#!/usr/bin/env python3
"""Verify a Greek ordinary-text packet and advance its saved continuation."""

import argparse
import json
from pathlib import Path
import sys

import save_text_progress as save
import verify_text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('packet', type=Path)
    parser.add_argument('attempt', type=Path)
    parser.add_argument('next_groups', help='JSON array of complete source key groups, or [] after the final draft packet')
    parser.add_argument('editorial_note')
    args = parser.parse_args()

    state = save.read(save.LOCALE / 'continuation.json')
    scope = state['nextPacket']
    packet = save.LOCALE / args.packet
    batch = save.read(packet)
    if packet.resolve().parent != save.LOCALE / 'batches' or packet.suffix != '.json':
        parser.error('Expected a JSON packet in the Greek batches directory')
    if batch['ordinaryGroups'] != scope['ordinaryGroups']:
        parser.error('Packet groups differ from the saved source scope')
    if list(batch['translations']) != scope['editableIds']:
        parser.error('Packet IDs differ from the saved ordered scope')
    attempt = args.attempt.resolve(strict=True)
    attempts = save.ROOT / 'dist/cli-continue-20261125/el'
    if attempt.parent != attempts or not attempt.name.startswith('attempt-'):
        parser.error('Expected an assigned Greek continuation directory')

    save.ATTEMPT = attempt
    label = packet.name.split('-', 1)[0]
    verify_text.OUTPUT = attempt / f'{label}-verified'
    if verify_text.OUTPUT.exists():
        parser.error('The receipt directory already exists')
    next_groups = json.loads(args.next_groups)
    audit_start = next_groups == []
    sys.argv[1:] = ['--locale', 'el']
    draft = verify_text.main(capture_draft=audit_start)
    if audit_start:
        (verify_text.OUTPUT / 'semantic-baseline.json').write_text(
            json.dumps(draft, ensure_ascii=True, indent=2) + '\n', encoding='utf-8'
        )
    sys.argv[1:] = [
        str(verify_text.OUTPUT / 'text-verification.json'),
        str(args.packet), 'semantic-start' if audit_start else f'ordinary:{args.next_groups}',
        args.editorial_note,
    ]
    save.main()


if __name__ == '__main__':
    main()
