"""Exercise the real legacy values and rejection boundaries after classification."""
import copy
import json
from pathlib import Path
import unittest

from frostpunk_assets import parse_lang
from frostpunk_source_adjudication import decisions, source_decision
from prepare_source_handoff import classify, spans
from validate_source import validate_target
from rebind_source_classification import (verify_inventory_delta, replace_inventory_binding, write_rebind_outputs, OLD_SHA)

ROOT = Path(__file__).resolve().parents[1]


class SourceAdjudicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = parse_lang((ROOT / 'localization/assets/localizations/english.lang').read_bytes())
        cls.entries = decisions()[0]['entries']

    def test_every_real_member_identity_role_and_prefix(self):
        roles = {'display':0,'mixed':0,'preserve-exactly':0}
        for e in self.entries:
            row = self.source[int(e['id'].split(':')[1])]
            self.assertEqual(row['key'],e['key'])
            self.assertEqual(classify(row)[0],e['role'])
            roles[e['role']] += 1
            marker_spans = [s for s in spans(row) if s['kind']=='source-deprecation-prefix']
            self.assertEqual([s['value'] for s in marker_spans], [e['protectedPrefix']] if e['protectedPrefix'] else [])
        self.assertEqual(roles,{'display':6,'mixed':239,'preserve-exactly':240})

    def test_all_245_prose_edits_pass_and_all_239_prefix_changes_fail(self):
        for e in self.entries:
            if e['role']=='preserve-exactly': continue
            original = self.source[int(e['id'].split(':')[1])]
            target = copy.deepcopy(original)
            prefix = e['protectedPrefix']
            target['value'] = prefix + 'FP-PROBE ' + original['value'][len(prefix):]
            validate_target([original],[target])
            if prefix:
                invalid = copy.deepcopy(target)
                invalid['value'] = 'X' + invalid['value'][1:]
                with self.assertRaisesRegex(ValueError,'^source-deprecation prefix changed$'):
                    validate_target([original],[invalid])

    def test_all_240_whole_locks_reject_changes(self):
        for e in self.entries:
            if e['role']!='preserve-exactly': continue
            original = self.source[int(e['id'].split(':')[1])]
            validate_target([original],[copy.deepcopy(original)])
            invalid = copy.deepcopy(original);invalid['value']+='FP-PROBE'
            with self.assertRaisesRegex(ValueError,'^locked source value changed$'):
                validate_target([original],[invalid])

    def test_changed_source_or_occurrence_cannot_reuse_a_decision(self):
        original = self.source[0]
        changed = copy.deepcopy(original);changed['value']+='FP-PROBE'
        with self.assertRaisesRegex(ValueError,'^Adjudicated source value differs$'):
            source_decision(changed)
        changed = copy.deepcopy(original);changed['ordinal']=99999
        with self.assertRaisesRegex(ValueError,'^Adjudicated source occurrence differs$'):
            source_decision(changed)

    def test_unknown_status_demo_and_do_not_translate_remain_locked(self):
        for key,value in [('UI/UnknownProbe','[NOT USED] New unreviewed prose'),
                          ('DEMO/UnknownProbe','New unreviewed prose'),
                          ('UI/UnknownProbe','[DO NOT TRANSLATE] New unreviewed prose')]:
            source={'ordinal':0,'key':key,'value':value}
            self.assertIn(classify(source)[0],('held-display','preserve-exactly'))
            target=copy.deepcopy(source);target['value']='FP-PROBE'
            with self.assertRaisesRegex(ValueError,'^locked source value changed$'):
                validate_target([source],[target])

    def test_actual_existing_dont_translate_and_conditional_regressions(self):
        original=self.source[288];target=copy.deepcopy(original);target['value']='FP-PROBE'
        with self.assertRaisesRegex(ValueError,'^locked source value changed$'):
            validate_target([original],[target])
        source={'ordinal':0,'key':'UI/BranchProbe','value':'|#if TLA|A {Count}|#else|B {Time}|#endif|'}
        good=copy.deepcopy(source);good['value']='|#if TLA|FP-PROBE {Count}|#else|FP-PROBE {Time}|#endif|'
        validate_target([source],[good])
        bad=copy.deepcopy(good);bad['value']='|#if TLA|FP-PROBE {Time}|#else|FP-PROBE {Count}|#endif|'
        with self.assertRaisesRegex(ValueError,'^conditional-scoped protected token changed$'):
            validate_target([source],[bad])

    def test_real_inventory_rebind_and_wrong_content_or_prefix_rejection(self):
        old_raw=(ROOT/'localization/source/history'/OLD_SHA/'english-occurrences.jsonl').read_bytes()
        new_raw=(ROOT/'localization/source/english-occurrences.jsonl').read_bytes()
        old,new,changed=verify_inventory_delta(old_raw,new_raw,self.entries)
        self.assertEqual(len(changed),485)
        bad=copy.deepcopy(new);bad[0]['value']+='FP-PROBE'
        encoded=lambda rows:b'\n'.join(json.dumps(r,ensure_ascii=True).encode() for r in rows)+b'\n'
        with self.assertRaisesRegex(ValueError,'^Stored English content or identity changed$'):
            verify_inventory_delta(old_raw,encoded(bad),self.entries)
        bad=copy.deepcopy(new);bad[0]['protectedSpans']=[]
        with self.assertRaisesRegex(ValueError,'^Unrelated protected spans changed$'):
            verify_inventory_delta(old_raw,encoded(bad),self.entries)

    def test_single_binding_replacement_preserves_target_and_rejects_replay(self):
        raw=(ROOT/'localization/source/review/held-display-classification-20261031/before-draft-manifest.json').read_bytes()
        source=json.loads(raw)
        # A real authored batch from the preserved previous canonical commit.
        import subprocess
        batch=source['batches'][0]['path']
        original=subprocess.check_output(['git','show','3c8afe338b1df6465aabbc524a4d7f3b7228b559:'+batch],cwd=ROOT)
        replaced=replace_inventory_binding(original,OLD_SHA,'a'*64)
        self.assertEqual(json.loads(original)['translations'],json.loads(replaced)['translations'])
        with self.assertRaisesRegex(ValueError,'^Expected exactly one current inventory binding$'):
            replace_inventory_binding(replaced,OLD_SHA,'b'*64)

    def test_failure_between_writes_leaves_plan_partial_files_and_no_completion(self):
        import tempfile
        with tempfile.TemporaryDirectory(prefix='frostpunk-rebind-boundary-') as directory:
            folder=Path(directory);a=folder/'first.json';b=folder/'second.json'
            a.write_bytes(b'old-a');b.write_bytes(b'old-b')
            receipt=folder/'receipt.json';encoded=b'{"fixture":true}\n'
            def fail_second(path,raw):
                if path==b:raise OSError('injected between writes')
                path.write_bytes(raw)
            with self.assertRaisesRegex(OSError,'injected between writes'):
                write_rebind_outputs({a:b'new-a',b:b'new-b'},{a:b'old-a',b:b'old-b'},receipt,encoded,fail_second)
            self.assertEqual(a.read_bytes(),b'new-a')
            self.assertEqual(b.read_bytes(),b'old-b')
            self.assertFalse(receipt.exists())
            self.assertEqual((folder/'receipt-plan.json').read_bytes(),encoded)
            with self.assertRaisesRegex(ValueError,'^Existing rebind outcome requires reconciliation$'):
                write_rebind_outputs({a:b'new-a',b:b'new-b'},{a:b'old-a',b:b'old-b'},receipt,encoded)
        # Matching success control uses the same real file-writing boundary.
        with tempfile.TemporaryDirectory(prefix='frostpunk-rebind-positive-') as directory:
            folder=Path(directory);a=folder/'first.json';b=folder/'second.json'
            a.write_bytes(b'old-a');b.write_bytes(b'old-b')
            receipt=folder/'receipt.json';encoded=b'{"fixture":true}\n'
            write_rebind_outputs({a:b'new-a',b:b'new-b'},{a:b'old-a',b:b'old-b'},receipt,encoded)
            self.assertEqual(a.read_bytes(),b'new-a');self.assertEqual(b.read_bytes(),b'new-b')
            self.assertEqual(receipt.read_bytes(),encoded)


if __name__=='__main__':unittest.main()
