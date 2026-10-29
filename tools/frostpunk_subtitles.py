"""Edit only visible cue prose in the four extracted SRT-like LANG values."""
import re

HEADER = re.compile(r'(?m)^(\d+)\n\d{2}:\d{2}:\d{2},\d{3} --> \d{2}:\d{2}:\d{2},\d{3}[ \t]*\n')
TRACKS = {22046: ('Builders', 17), 22047: ('DCL3', 15),
          22048: ('Main', 21), 22049: ('Winterhome', 6)}


def cues(text):
    headers = list(HEADER.finditer(text))
    if not headers or headers[0].start() != 0:
        raise ValueError('Missing initial subtitle header')
    result = []
    for i, header in enumerate(headers):
        end = headers[i + 1].start() if i + 1 < len(headers) else len(text)
        body = text[header.end():end]
        start = header.end() + len(body) - len(body.lstrip())
        stop = end - (len(body) - len(body.rstrip()))
        value = text[start:stop]
        if int(header[1]) != i + 1 or not value or '\n' in value or '\r' in value:
            raise ValueError('Unsupported subtitle cue shape/order')
        result.append({'index': i + 1, 'start': start, 'end': stop, 'text': value})
    return result


def frame(text):
    parts, previous = [], 0
    for cue in cues(text):
        parts.append(text[previous:cue['start']])
        previous = cue['end']
    return tuple(parts + [text[previous:]])


def apply_authored_cues(source, wording):
    spans = cues(source)
    if set(wording) != {str(s['index']) for s in spans}:
        raise ValueError('Subtitle cue coverage differs')
    target = source
    for span in reversed(spans):
        value = wording[str(span['index'])]
        if (not isinstance(value, str) or not value or value != value.strip()
                or any(ord(c) < 32 for c in value) or any(c in value for c in '<>{}|')):
            raise ValueError('Unsupported subtitle wording/control')
        target = target[:span['start']] + value + target[span['end']:]
    if frame(source) != frame(target):
        raise ValueError('Subtitle timing/framing changed')
    return target
