#!/usr/bin/env python3
"""Compile authored Thai batches with the shared Frostpunk draft compiler."""
from build_es419_draft import main


if __name__ == '__main__':
    main('th', 'translation.json')
