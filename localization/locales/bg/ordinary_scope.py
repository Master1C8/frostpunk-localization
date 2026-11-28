"""Choose the complete contextual owner of an ordinary LANG occurrence."""


def ordinary_prefix(key):
    levels = key.split('/')
    family = levels[0]
    if len(levels) == 1:
        return key
    if family == 'Generated':
        if levels[1] == 'DiaryConfig':
            return '/'.join(levels[:4]) + '/'
        if '/Entries/' in key:
            parent, entry = key.split('/Entries/', 1)
            return parent + '/Entries/' + entry.split('/', 1)[0] + '/'
        if '/Components/' in key and key.startswith('Generated/Templates/'):
            return key.split('/Components/', 1)[0] + '/'
        depth = 4
    elif family == 'Oneliners':
        depth = 4 if levels[1] == 'MorningOneliners' else 3
    elif family == 'Messages':
        if levels[:2] == ['Messages', 'Tutorial']:
            if len(levels) < 5:
                return key
            depth = 4
        else:
            depth = 2
    elif family == 'UI':
        depth = 3 if levels[1] in {'Expedition', 'OtherPanels', 'Settings'} else 2
    elif family in {'Buildings', 'Population', 'Technologies', 'Tutorial'}:
        depth = 2
    else:
        return family + '/'
    return '/'.join(levels[:depth]) + '/'


def members_for(rows, prefix):
    return [row for row in rows if row['key'] == prefix.rstrip('/')
            or (prefix.endswith('/') and row['key'].startswith(prefix))]
