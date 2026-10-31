import copy
import hashlib
import unittest

from ru_editorial_review_sets import build_closure, compare_corpora, delta_review, ids_hash


def row(i, key, source, target):
    return {'id': i, 'key': key, 'role': 'display', 'source': source, 'target': target,
            'sourceUtf16Sha256': hashlib.sha256(source.encode('utf-16le')).hexdigest(),
            'targetUtf16Sha256': hashlib.sha256(target.encode('utf-16le')).hexdigest()}


class EditorialSets(unittest.TestCase):
    def setUp(self):
        self.before = [row('a', 'D/Entries/First', 'own value', 'own value'),
                       row('b', 'D/Entries/First/Body', 'same source', 'old'),
                       row('c', 'D/Entries/First/Title', 'title', 'title'),
                       row('d', 'D/Entries/Other/Body', 'same source', 'other'),
                       row('e', 'UI/Label', 'different', 'old'),
                       row('f', 'UI/Other', 'different source', 'extra'),
                       row('native:1', None, 'fallback', 'fallback')]
        self.after = copy.deepcopy(self.before)
        self.after[1] = row('b', self.before[1]['key'], 'same source', 'new')

    def test_complete_parent_exact_repetitions_and_mandatory_union(self):
        out = build_closure(self.before, self.after, {}, ['f'])
        self.assertEqual(out['changedIds'], ['b'])
        self.assertEqual(out['components']['context']['ids'], ['a', 'b', 'c'])
        self.assertEqual(out['components']['repetitions']['ids'], ['b', 'd', 'e'])
        self.assertEqual(out['closureIds'], ['a', 'b', 'c', 'd', 'e', 'f'])
        self.assertFalse(out['semanticCoverageInferred'])

    def test_source_or_alignment_change_requires_full_restart(self):
        changed = copy.deepcopy(self.after)
        changed[0]['source'] = 'changed'
        with self.assertRaisesRegex(ValueError, 'Full semantic restart'):
            compare_corpora(self.before, changed)
        with self.assertRaisesRegex(ValueError, 'Full semantic restart'):
            compare_corpora(self.before, list(reversed(self.after)))

    def test_unknown_or_empty_semantic_selectors_rejected(self):
        for plan, message in [({'contextIds': ['unknown']}, 'Unknown review'),
                              ({'completeGroups': ['missing']}, 'Unknown complete'),
                              ({'selectors': [{'id': 'risk', 'reason': 'facts', 'sourceRegex': ['not present']}]}, 'Empty semantic')]:
            with self.assertRaisesRegex(ValueError, message):
                build_closure(self.before, self.after, plan, [])

    def test_native_change_needs_actual_nonunit_consumer_component(self):
        changed = copy.deepcopy(self.before)
        changed[-1] = row('native:1', None, 'fallback', 'localized')
        with self.assertRaisesRegex(ValueError, 'explicit consumer context'):
            build_closure(self.before, changed, {}, [])
        plan = {'nativeContext': {'native:1': {'unitIds': ['f'], 'files': ['consumer.json']}},
                'contextFiles': [{'path': 'consumer.json', 'sha256': '0'*64, 'reason': 'actual source consumer'}]}
        out = build_closure(self.before, changed, plan, [])
        self.assertEqual(out['closureIds'], ['f', 'native:1'])

    def test_delta_is_corrected_plus_new_plus_explicitly_invalidated(self):
        order = ['a', 'b', 'c', 'd', 'e']
        old = {'closureIds': ['a', 'b', 'c'], 'closureIdsSha256': ids_hash(['a', 'b', 'c'])}
        new = {'closureIds': ['b', 'c', 'd', 'e'], 'closureIdsSha256': ids_hash(['b', 'c', 'd', 'e'])}
        out = delta_review(order, old, new, ['b'], ['c'], {'a': 'source-bound dependency retired unchanged'})
        self.assertEqual(out['reviewIds'], ['b', 'c', 'd', 'e'])
        self.assertEqual(out['removedDependencyIds'], ['a'])
        with self.assertRaisesRegex(ValueError, 'retirement reason'):
            delta_review(order, old, new, ['b'], ['c'], {})
        corrupted = copy.deepcopy(old); corrupted['closureIdsSha256'] = 'bad'
        with self.assertRaisesRegex(ValueError, 'reconstruct or reread'):
            delta_review(order, corrupted, new, [], [], {'a': 'retired'})

    def test_nonentry_context_and_empty_hash_convention(self):
        changed = copy.deepcopy(self.before)
        changed[4] = row('e', 'UI/Label', 'different', 'new')
        with self.assertRaisesRegex(ValueError, 'explicit complete group'):
            build_closure(self.before, changed, {}, [])
        out = build_closure(self.before, changed, {'completeGroups': ['UI']}, [])
        self.assertEqual(out['components']['context']['ids'], ['e', 'f'])
        self.assertEqual(ids_hash([]), hashlib.sha256(b'').hexdigest())


if __name__ == '__main__':
    unittest.main()
