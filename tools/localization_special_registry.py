"""Source dependencies and narrow updates that preserve reviewed case evidence."""
import copy
import re
from collections import Counter

MONTHS = ('January', 'February', 'March', 'April', 'May', 'June', 'July',
          'August', 'September', 'October', 'November', 'December')
MONTH_PREFIXES = ('General/LongMonthNames/', 'General/ShortMonthNames/')
RENAME_KEY = ('Generated/QuestsConfig/Quests/Achievements/Entries/'
              'Reconquest: You Had To Do It/Objectives/RenameCityQuestObjective854/Expected name')
PROTOTYPE_INTRO = 'Generated/DilemmasConfig/Dilemmas/CustomScenario/Entries/Intro'


def is_dynamic_source(row):
    value = row['value']
    return ('{' in value or any(token in value for token in
            ('|Point|', '|Danger|', '|_4|', '|_|'))
            or row['key'].startswith(MONTH_PREFIXES)
            or value == 'New London'
            or row['key'].startswith(PROTOTYPE_INTRO + '/'))


def city_rename_dependencies(rows):
    """Bind the locale-dependent expected name and every exact source name label."""
    operands = [r for r in rows if r['key'].endswith('/Expected name')]
    if (len(operands) != 1 or operands[0]['key'] != RENAME_KEY
            or operands[0]['id'] != 'english.lang:13516' or operands[0]['value'] != 'New London'):
        raise ValueError('Unsupported city-rename source operand')
    selected = [r for r in rows if r['value'] == operands[0]['value']]
    if (len(selected) != 40 or len({r['id'] for r in selected}) != 40
            or len({r['key'] for r in selected}) != 40):
        raise ValueError('Incomplete or ambiguous city-name dependency family')
    return [r['id'] for r in selected]


def prototype_intro_dependencies(rows):
    """Keep the complete unfinished intro and its four exact source annotations."""
    expected = {PROTOTYPE_INTRO + suffix for suffix in (
        '/Choices/And so it begins/Text', '/Description', '/Displayed name')}
    selected = [r for r in rows if r['key'].startswith(PROTOTYPE_INTRO + '/')]
    if Counter(r['key'] for r in selected) != Counter(expected):
        raise ValueError('Incomplete or ambiguous prototype-intro family')
    description = next(r for r in selected if r['key'] == PROTOTYPE_INTRO + '/Description')
    if re.findall(r'<[^<>\n]+>', description['value']) != [
            '<starting population>', '<landing site>', '<goal>', '<region>']:
        raise ValueError('Prototype-intro annotation contract differs')
    return [r['id'] for r in selected]


def date_month_dependencies(rows):
    """Bind the full declared calendar family, without claiming engine reachability."""
    expected = {'General/LongDate', 'General/ShortDate'} | {
        prefix + month for prefix in MONTH_PREFIXES for month in MONTHS}
    selected = [row for row in rows if row['key'] in expected
                or row['key'].startswith(MONTH_PREFIXES)]
    if Counter(row['key'] for row in selected) != Counter(expected):
        raise ValueError('Incomplete or ambiguous date/month source family')
    if len({row['id'] for row in selected}) != len(selected):
        raise ValueError('Duplicate date/month source identity')
    formats = {row['key']: row['value'] for row in selected
               if row['key'] in ('General/LongDate', 'General/ShortDate')}
    if formats != {'General/LongDate': '{Day} {LongMonthName} {Year}',
                   'General/ShortDate': '{Day} {ShortMonthName} {Year}'}:
        raise ValueError('Unsupported date format dependency contract')
    return [row['id'] for row in selected]


def refresh_unreviewed_case(previous, generated, case_id):
    """Refresh one unreviewed case; leave every other case/decision unchanged."""
    for key in ('schemaVersion', 'game', 'contentVersion', 'sourceInventory',
                'sourceInventorySha256'):
        if previous[key] != generated[key]:
            raise ValueError('Source binding changed; scoped refresh refused: ' + key)
    old = [case for case in previous['cases'] if case['id'] == case_id]
    new = [case for case in generated['cases'] if case['id'] == case_id]
    if len(old) != 1 or len(new) != 1:
        raise ValueError('Unknown or duplicate selected case')
    if old[0].get('localeDecisions'):
        raise ValueError('Selected case has locale decisions; reconcile them first')
    result = copy.deepcopy(previous)
    result['cases'] = [copy.deepcopy(new[0]) if case['id'] == case_id else case
                       for case in result['cases']]
    return result
