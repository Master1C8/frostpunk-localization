import json
import sys
from pathlib import Path
root = Path(__file__).resolve().parent.parent
source = json.loads(Path('/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json').read_text())
target = json.loads((root/'candidate.json').read_text())['entries']
dimension, start, end = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
for i in range(start-1, end):
    s, t = source[i], target[i]
    assert s['id'] == t['id']
    print(f"{i+1} {s['id']}")
    if dimension == 'fidelity': print(f"EN {s['term']} | {s['meaning']}")
    print(f"CS {t['term']} | {t['meaning']}")
