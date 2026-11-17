"""Apply the exact owner-approved Thai workforce display-format exception."""
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
AUTHORIZATION = ROOT / 'localization/locales/th/protected-format-adaptation.json'
PROTECTION = ROOT / 'localization/source/preserve-exactly.json'
ENGLISH_SHA256 = 'de699eadec1bae4a6e538be511cc0569946c6ed29383ddbdcf6115e6095bacd2'
THAI_WORKFORCE_FORMAT = {
    'id': 'english.lang:23005',
    'key': 'UI/SelectionPanel/Controls/PlaceForCitizens/EmployementManager/Employees/CitizensOfClass',
    'source': '{CitizensCount} {SocialClass}',
    'target': '{SocialClass} {CitizensCount}',
}


def load_format_adaptations(configuration):
    """Load a pinned grant while keeping every other locale's default guards."""
    binding = configuration.get('protectedFormatAdaptation')
    if binding is None:
        return {}
    if (configuration.get('siteLocale'), configuration.get('sourceLocale')) != ('th', 'en'):
        raise ValueError('Protected format adaptation is authorized only for Thai')
    if (ROOT / binding['path']).resolve() != AUTHORIZATION:
        raise ValueError('Protected format authorization path differs')
    raw = AUTHORIZATION.read_bytes()
    if hashlib.sha256(raw).hexdigest() != binding['sha256']:
        raise ValueError('Protected format authorization hash differs')
    document = json.loads(raw)
    if (document.get('schemaVersion'), document.get('locale'), document.get('status'),
            document.get('sourceLangSha256')) != (1, 'th', 'owner-approved', ENGLISH_SHA256):
        raise ValueError('Protected format authorization identity differs')
    if document.get('adaptations') != [THAI_WORKFORCE_FORMAT]:
        raise ValueError('Unsupported protected format adaptation')
    protection_ref = document['sourceProtection']
    if (ROOT / protection_ref['path']).resolve() != PROTECTION:
        raise ValueError('Protected format source contract path differs')
    protection_raw = PROTECTION.read_bytes()
    if hashlib.sha256(protection_raw).hexdigest() != protection_ref['sha256']:
        raise ValueError('Protected format source contract hash differs')
    protection = json.loads(protection_raw)
    matches = [row for row in protection['wholeValueLocks']
               if row['id'] == THAI_WORKFORCE_FORMAT['id']]
    if (protection['sourceSha256'] != ENGLISH_SHA256 or len(matches) != 1
            or matches[0]['value'] != THAI_WORKFORCE_FORMAT['source']):
        raise ValueError('Protected format source lock differs')
    return {THAI_WORKFORCE_FORMAT['id']: dict(THAI_WORKFORCE_FORMAT)}


def format_adaptation_applied(source, value, adaptations):
    """Accept only the declared swap, retaining support for the exact old value."""
    identity = 'english.lang:' + str(source['ordinal'])
    rule = adaptations.get(identity)
    if rule is None:
        return False
    if rule != THAI_WORKFORCE_FORMAT:
        raise ValueError('Unsupported protected format adaptation')
    if (source['key'], source['value']) != (rule['key'], rule['source']):
        raise ValueError('Approved format adaptation source differs')
    if value not in (rule['source'], rule['target']):
        raise ValueError('Approved format adaptation value differs')
    return value == rule['target']
