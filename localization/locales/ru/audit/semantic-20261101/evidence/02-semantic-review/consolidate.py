"""Write the reviewer's manually adjudicated English findings and exact evidence.

Selection, hashing and accounting only. This file does not author target text.
"""
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path('/Users/antonkrutov/Desktop/frostpunk')
BASE = ROOT / 'localization/locales/ru/audit/semantic-20261101'
OUT = BASE / 'evidence/02-semantic-review'
rows = [json.loads(line) for line in (BASE / 'paired-corpus.jsonl').read_text().splitlines()]
by_id = {row['id']: row for row in rows}

def ids(values):
    return [f'english.lang:{value}' for value in values]

findings = []
def add(number, title, values, observation, requirement, context, category='source fidelity', priority='medium'):
    selected = ids(values) if values and isinstance(values[0], int) else values
    findings.append(dict(
        id=f'SEM-{number:02d}', status='correction required', priority=priority,
        category=category, title=title, sourceIds=selected,
        observation=observation, correctionRequirement=requirement,
        contextReviewed=context,
        evidence=[{key: by_id[i].get(key) for key in
                   ['id', 'ordinal', 'key', 'role', 'source', 'target',
                    'sourceUtf16Sha256', 'targetUtf16Sha256', 'owner']}
                  for i in selected]))

add(1, 'The document safe is changed into an intact document', [10242],
    'The search discovers the document safe and retrieves Factory plans from it. The target instead says a document was found intact, changing the discovered object and inventing its intact condition.',
    'Preserve the safe/container as the object found and the Factory plans as what is retrieved. Keep the approximately one-hour search, crevasse danger, urgency and subsequent city/Ark objective.',
    'Complete FindFactoryPlan03 - LostTransport parent10238-10243; related Factory-plan search and expedition-site descriptions.', priority='high')

add(2, 'The approved Boss title has nine inconsistent replacements',
    [2785, 2813, 2821, 2835, 2877, 3214, 3404, 4316, 4861],
    'These nine occurrences identify or address the player construction-site Boss but use a different Russian title from the approved frostpunk-boss entry. Other Boss occurrences use the approved term. These are not references to the separately appointed Foreman.',
    'Use the approved Boss designation with natural inflection throughout this exact class. Preserve the individual speakers, register and distinct Foreman role.',
    'All complete event parents, every choice and outcome; exact full-corpus Boss/target-title enumeration. Approved328-entry glossary, frostpunk-boss.', 'terminology')

add(3, 'A Guard Station requirement names the Security Outpost instead', [9274],
    'The source requires Guard Station or Faith Keepers. The target uses the approved Russian name of the distinct TLA Security Outpost rather than the Order Guard Station.',
    'Restore the approved Guard Station identity, retaining the OR alternative and exact protected status prefix. The unused-family name does not exclude the prose from review.',
    'Complete Kidnapping parent9270-9277; glossary frostpunk-guard-station and distinct Security Outpost.', 'terminology')

add(4, 'Two tutorials use a different name for the Technology Tree', [19366, 19401],
    'The tutorial labels use a different Tree noun from the established interface name used by11773,22631 and23373.',
    'Use the same interface name, inflected where required. Preserve category-label punctuation and complete tutorial relationships.',
    'Complete Research and TechTree tutorial groups; controls11773,22631,23373 and all target Tree-name occurrences.', 'terminology')

add(5, 'The Ice Crevasse quest uses a different location name', [13766, 13767],
    'The rescue quest calls the location by one Russian name while its event and all three world-map names use another. The English name is Ice Crevasse throughout.',
    'Unify the quest reference with the displayed name of the same location, preserving the rescue objective. Either wording is semantically possible in isolation; the defect is the inconsistent player-facing name.',
    'Complete rescue quest and event6075 onward; site049 full component. Exact six-name/reference class6075,13766,13767,17163,17165,17168.', 'cross-surface identity')

quantity_ids = [3691,4699,4702,4706,4709,4757,4760,4805,4808,5367,
                8385,8387,8390,8392,8516,8518,8547,8639,8651,8780,
                19210,19231,19232,19233,19241,19253,19254,19255,
                19336,19337,19386,19389,22866,22868,22871]
add(6, 'Thirty-five resource quantities violate the mass-noun quantity rule', quantity_ids,
    'These targets put a bare numeral immediately before a mass-resource genitive. They include full prose, choice effects, tutorial captions and legacy Fuel UI. The owner explicitly requires a count-neutral resource construction or generic unit rather than this construction. Numerals, signs, rates and resource types themselves are retained.',
    'Repair all35 constructions using the existing count-neutral resource policy, without adding a physical unit. Preserve every quantity, sign, workday/hour interval, condition, icon and neighboring effect. Countable Raw Food products were separately considered and are not included in this mass-noun class.',
    'All complete parents read; exhaustive target scan followed by semantic adjudication. Variable wood-riot and reward-pool regressions were read separately at their actual source resource types.', 'Russian grammar / explicit editorial contract')

add(7, 'Eleven untyped movements add vehicular transport',
    [4914,4926,5917,6186,7492,7888,12147,12153,17104,17576,19438],
    'The selected Russian movement verbs assert conveyance by vehicle where the stored source only says bring, take away, retrieve or evacuate. An abandoned hauler in7492 is the object of the find and does not establish how its goods would be retrieved. Machinery and scouts likewise do not establish the means of transport.',
    'Preserve movement, recovery or evacuation without adding its means. Keep completed versus prospective actions and each speaker intact. Do not propagate this edit to explicit ship, wheelbarrow, crawler or other established vehicle contexts.',
    'All complete event, notification, site and tutorial parents. Entire target transport-verb candidate class reviewed; explicit-vehicle controls3006,4364,4393,4411,4449,9235,11165,15729,18269 excluded. Related owner regressions7638,7808,8231,8339,8798 read.', 'unsupported specificity')

add(8, 'Normally changes scope in the Repair Station tutorial', [12611],
    'In the source, leaving staff assigned while the Generator operates is normally unnecessary. In the target, normally qualifies how the Generator operates, and unnecessary is unqualified. This also collapses the distinction from the adjacent original variant12612, where operating normally is actually stated.',
    'Retain the usual-necessity qualifier in12611 at its actual predicate. Preserve the separate operating-normally wording of12612 and the mitigation/capability statements.',
    'Complete tutorial parent12611-12613, both descriptions; full Winterhome Generator usability and Repair Station regression group.')

add(9, 'An explicit hypothetical is converted into a future condition', [19890],
    'The source says would gladly go if I could. The target instead uses future go if I can. The distinct actual-future source19992 receives the same target, erasing the stated modal difference.',
    'Preserve the hypothetical willingness and hypothetical ability in19890, keeping the other variant19992 faithful to its actual source. Retain the violent wish, profanity, Captain referent and ordering of the imagined acts.',
    'Complete FaithLight/HighDiscontentLowHope and LightFaith/HighDiscontentLowHope parents; paired source comparison19890/19992.')

add(10, 'The known neighbour becomes an unspecified nearby person', [21095],
    'The speaker knows that my neighbour is watching my back. The target replaces this particular neighbour with someone nearby, losing the relationship and actor specificity.',
    'Preserve the speaker\'s neighbour as the person providing protection and the speaker\'s knowledge of it, without inventing identity or gender beyond the source.',
    'Complete NeighborhoodWatch reaction parent21093-21096, distinct anonymous voices retained.')

add(11, 'A prior welcome becomes a current greeting in both neutral endings', [3441,3460],
    'The officer who previously welcomed the player aboard now tells them about the raffle. Both targets make the officer greet the player and announce the raffle in the current narrative moment.',
    'Preserve the prior welcome as identifying background and the current announcement as the officer\'s present action. Keep both complete ending variants and their exact final whitespace distinct.',
    'All Builders ending entries and full neutral/servitude/terror/unfinished variants3439-3471 and related ending parents.')

add(12, 'The representatives\' persuading role is no longer explicit', [4027],
    'The player is asked what to promise the representatives in return for their convincing the workers to resume work. The target makes convincing the workers the purpose of the player\'s promise and leaves the representatives\' intervening action unstated.',
    'Keep the representatives as the people who are to persuade the workers, the player as the person making the promise, and immediate resumption as the objective.',
    'Complete Collective Bargaining parent4020-4028, food and postpone choice consequences.')

add(13, 'Conditional abuse allegations are weakened into mere mentions', [4170],
    'The source complaints allege that the selected militia/overseers abuse their authority, control ration distribution and place themselves first. The target describes unspecified abuse and only says the selected group is mentioned in the complaints.',
    'Keep each selected group explicitly bound to the alleged abuse, distribution control and self-preference. Preserve attribution as complaints and the original branch predicates/control bytes; do not assert proven guilt or reinterpret branch reachability.',
    'Complete Power hungry parent4159-4171 and both militia/overseer choices; actual conditional alternatives read.')

add(14, 'Settlement capability becomes definite future assistance', [14372],
    'The source promises discovery of settlements which can help with random hazards. The target says they will help, removing the capability condition.',
    'Preserve capability to help rather than guaranteeing assistance; retain the certain discovery and random-hazard purpose.',
    'Complete Reconquest/Settlements custom-scenario parameter and neighboring hazard option14370-14373; settlement aid and improvement families.')

add(15, 'A specified extraction rate becomes an upper limit', [13],
    'The source boosts the extraction rate to the specified Coal amount per standard workday. The target says up to that amount, introducing an unstated range/ceiling qualifier.',
    'Retain the specified extraction rate and standard-workday basis without adding an up-to qualifier. Preserve the Count placeholder and resource identity.',
    'Complete AdvancedCoalMine parent13-15 and related mine/building descriptions.')

add(16, 'A legacy plural value is silently normalized to the key\'s singular implication', [13513],
    'The stored source says Administration clerks, plural, although the legacy key is Singular name. The target changes it to one clerk. Other stored source/key mismatches are correctly preserved elsewhere.',
    'Follow the actual stored plural source value under the existing legacy-value rule. Do not silently repair the original from its key or claim a runtime consumer result.',
    'Complete Administrators employment/social-class group13509-13513 and original stored-value/key policy.')

whitespace = []
for row in rows:
    changes = []
    for line, (source, target) in enumerate(zip(row['source'].split('\n'), row['target'].split('\n')), 1):
        a = re.search(r'[ \t]*$', source)[0]
        b = re.search(r'[ \t]*$', target)[0]
        if a != b:
            changes.append(dict(line=line, sourceTrailingWhitespace=a, targetTrailingWhitespace=b))
    if changes:
        whitespace.append(dict(id=row['id'], changes=changes))
assert len(whitespace) == 40
add(17, 'Source trailing whitespace is removed in forty values', [x['id'] for x in whitespace],
    'Forty values lose source trailing spaces at a value end or before a retained newline. All source/target newline counts match, but the separate editorial trailing-whitespace rule is not satisfied. Thirty-five are whole-value ending differences; five further values differ only before internal newlines.',
    'Restore source trailing whitespace at the recorded line boundaries. Keep every approved wording change, protected token and newline count. Do not describe a parser/builder preservation pass as this editorial check.',
    'Full corpus exact comparison after actual reading. whitespace-deltas.json records every affected source ID and one-based line, including both affected lines of22161.', 'explicit preservation contract', priority='low')

add(18, 'The native feedback fallback uses an evaluative-review sense', ['native.__ustring:20365028'],
    'The native literal is a fallback for system feedback text sent to a normal text child, including a gameplay feedback caller. Its target denotes an evaluative review/opinion. That sense does not describe the generic response/status message supplied by these consumers.',
    'Use a generic feedback/response sense appropriate to this message surface, within the approved physical text slot. Preserve both distinct caller predicates: null-or-empty versus null-only, the uppercase fallback role, NUL/padding boundary and supplied-message override. Do not turn it into a request for a player review.',
    'Full authored-v2 contract; source SR-02 contract; complete feedback1/feedback2, feedback-caller, feedback-consumer1/consumer2 and feedback-predicate disassembly. TEXT child binding and source template default/override limits retained.', 'native semantic role')

for finding in findings:
    assert finding['sourceIds'] and len(finding['sourceIds']) == len(set(finding['sourceIds']))
    assert all(source_id in by_id for source_id in finding['sourceIds'])

(OUT / 'findings.json').write_text(json.dumps(dict(
    schemaVersion=1, kind='One consolidated complete source-to-Russian semantic review',
    reviewerSessionId='01a1935f-9e67-7992-86c7-4dc9163b7d29',
    provider='openai', model='gpt-6.1-sol', reasoning='high',
    frozenCommit='a9ee3e72e561fdbd39eb1779c3c86973cd3ffef7',
    targetAuthoring=False, findings=findings), ensure_ascii=False, indent=2) + '\n')
(OUT / 'whitespace-deltas.json').write_text(json.dumps(dict(
    schemaVersion=1, newlineCountMismatches=[], values=whitespace), indent=2) + '\n')

adjudications = [
    ('608', 'Not an objective defect: the Russian movement verb can describe progress generically; it does not unambiguously establish walking.'),
    ('1410 and repeated freezing-cold cinematic lines', 'Not an objective outdoor-location assertion: the Russian cold expression can describe the thermal conditions without specifying an outdoor workplace.'),
    ('3555', 'The Russian confrontation wording can express the encounter/clash without a demonstrable change in the event.'),
    ('4153,4269,7335,16451,19620', 'Unspecified-duration idioms admit these contextual Russian duration expressions; no explicit unit/minimum was invented. No literal-preference rewrite required.'),
    ('4142', 'The discovery and death report remain recoverable in the complete context; no sufficiently objective correction requirement.'),
    ('4218', 'The narrative connective follows the existing discovery sequence; no separate objective chronology defect established.'),
    ('4828,15001', 'The optimistic city aspiration and conditional contribution proposal support the target future statements in their complete contexts. They are distinct from the capability-only settlement option14372.'),
    ('7624', 'The complete brawl parent includes the source choice that he should have minded his own business; voluntary involvement is contextually supported.'),
    ('13176-13179', 'The full Council context14660-14663 and15669-15672 explicitly establishes proposals by the Council. No correction to a proposal for forming a Council is supported.'),
    ('15861', 'No demonstrated faulty assembled view. Level substitution semantics remain unverified under existing formatter/runtime limits; the stored label can introduce a scalar or descriptive level. No invented numeric consumer proof.'),
    ('16596,16598,16600,16602', 'The Russian working predicate can mean functional/capable here. The special Winterhome annotation was not indiscriminately imposed on unrelated Generator subjects.'),
    ('19802', 'The speaker\'s own life and dedication remain clear through the possessive/passive idiom. No gender guess or necessary agency rewrite.'),
    ('18832,18962,18860', 'No sufficiently objective quantifier/intensity defect after full improvement-context reading; avoid preference-level paraphrase changes.'),
    ('21071', 'A generic shelter synonym in a citizen reaction does not demonstrably identify a different institution; the approved named Child Shelter remains distinct in interface labels.'),
    ('21354,21355', 'Ordinary prisoner wording is legitimate here. The glossary contains Prison and TLA Convicts but no mandatory separate Inmate term; an earlier candidate incorrectly assumed such a term.'),
    ('4750,4753,8511,8513,8705,19288,19295,19328', 'The Raw Food target is a countable plural resource name. These eight are not the bare mass-noun genitives in SEM-06.'),
    ('17480,18636,19911,20007,20046,19981,20122,21668,22791', 'Contextual Russian idioms/grammar are acceptable; no objective semantic defect established.'),
]
(OUT / 'candidate-adjudication.json').write_text(json.dumps(dict(
    schemaVersion=1, purpose='Disposition of provisional read notes; not extra requested corrections',
    notFindings=[dict(selectors=a, decision=b) for a,b in adjudications]), indent=2) + '\n')

receipts = [json.loads(line) for line in (OUT / 'read-receipts.jsonl').read_text().splitlines()]
read_ids = {source_id for receipt in receipts for source_id in receipt.get('ids', [])}
missing = sorted(set(by_id) - read_ids)
regression = json.loads((ROOT / 'localization/locales/ru/audit/regressions-20261101-v2/catalog.json').read_text())
assert not missing
assert regression['count'] == len(regression['sourceIds']) == 4153
assert not set(regression['sourceIds']) - read_ids
coverage = dict(schemaVersion=1, corpusUnits=23479, LANGUnits=23475, nativeUnits=4,
                exactReadSourceIds=[row['id'] for row in rows], unreadSourceIds=missing,
                mandatoryRegressionUnits=4153,
                exactRegressionReadSourceIds=regression['sourceIds'],
                regressionComponents=[dict(id=x['id'], count=x['count'],
                                          read=len(set(x['sourceIds']) & read_ids))
                                      for x in regression['components']],
                credits=dict(id='english.lang:330', totalLines=1277,
                             exactReadLineIndices=list(range(1277)), trackedSourceSpans=201,
                             scope='Entire source and target, not a heading-only excerpt.'),
                introSubtitles=dict(parents={'english.lang:22046':17,'english.lang:22047':15,
                                             'english.lang:22048':21,'english.lang:22049':6},
                                    cues=59, indicesAndTimingsRead=True),
                cinematics=dict(units=840, actualPartIndices=list(range(212)),
                                basketSlotReferences=219, typedTextParameters=9,
                                originalMissingSlides=3,
                                rawConditionsRead=True, reachabilityOrTimingInterpreted=False),
                glossary=dict(entries=328, completeCompactReferenceRead=True,
                              canonicalIntegrationUnchanged=True),
                findings=len(findings),
                affectedSourceIds=sorted({i for f in findings for i in f['sourceIds']}),
                limits='Read coverage is not a clean acceptance claim. Classified original source defects and runtime questions remain explicit. No independent-diff or runtime acceptance.')
(OUT / 'coverage.json').write_text(json.dumps(coverage, indent=2) + '\n')
print(json.dumps(dict(findings=len(findings), affected=len(coverage['affectedSourceIds']),
                      read=len(by_id), unread=len(missing), regressions=4153,
                      quantityValues=len(quantity_ids), whitespaceValues=len(whitespace))))
