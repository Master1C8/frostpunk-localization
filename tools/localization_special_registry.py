"""Source dependencies and narrow updates that preserve reviewed case evidence."""
import copy
from collections import Counter

MONTHS = ('January', 'February', 'March', 'April', 'May', 'June', 'July',
          'August', 'September', 'October', 'November', 'December')
MONTH_PREFIXES = ('General/LongMonthNames/', 'General/ShortMonthNames/')


def is_dynamic_source(row):
    value = row['value']
    return ('{' in value or any(token in value for token in
            ('|Point|', '|Danger|', '|_4|', '|_|'))
            or row['key'].startswith(MONTH_PREFIXES))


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
