#!/usr/bin/env python3
"""Compile authored Ukrainian batches with the shared localization compiler."""
from build_es419_draft import main


if __name__ == '__main__':
    main('uk', 'translation.json')
