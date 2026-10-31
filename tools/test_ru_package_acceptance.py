"""Test the release gate, not the editorial truth of synthetic reviewer records."""
import copy
import hashlib
from pathlib import Path
import tempfile
import unittest

from build_ru_text_package import ROOT, validate_acceptance


class AcceptanceGate(unittest.TestCase):
    def setUp(self):
        parent = ROOT/'localization/tmp'
        parent.mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix='acceptance-gate-fixture-', dir=parent)
        self.addCleanup(self.temp.cleanup)
        proofs = {}
        for name in ('semantic', 'independent', 'closure', 'regressions'):
            p = Path(self.temp.name)/(name+'.json')
            p.write_bytes(b'{"testFixtureOnly":true}\n')
            proofs[name] = {'path': str(p.relative_to(ROOT)), 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}
        self.expected = {'editorialUnits': 23479, 'inputHashes': {'lang': 'fixture-lang', 'native': 'fixture-native'},
                         'coordinatorSession': 'root-fixture'}
        self.acceptance = {'schemaVersion': 1, 'locale': 'ru', 'status': 'passed',
                           'editorial': {'completeSemanticUnits': 23479, 'independentClean': True,
                                         'regressionCatalogClean': True, 'unresolvedObjectiveFindings': 0,
                                         'semanticReviewerSession': 'semantic-fixture',
                                         'independentReviewerSession': 'independent-fixture'},
                           'inputHashes': dict(self.expected['inputHashes']), 'proofs': proofs}

    def test_matching_guard_fields_and_proof_bytes_pass(self):
        validate_acceptance(self.acceptance, self.expected)

    def test_pending_verdict_rejected_with_all_other_fields_valid(self):
        validate_acceptance(self.acceptance, self.expected)
        changed = copy.deepcopy(self.acceptance)
        changed['status'] = 'needs-review'
        with self.assertRaisesRegex(ValueError, 'not passed'):
            validate_acceptance(changed, self.expected)

    def test_incomplete_semantic_independent_regression_or_findings_rejected(self):
        validate_acceptance(self.acceptance, self.expected)
        for key, value in [('completeSemanticUnits', 23478), ('independentClean', False),
                           ('regressionCatalogClean', False), ('unresolvedObjectiveFindings', 1)]:
            changed = copy.deepcopy(self.acceptance)
            changed['editorial'][key] = value
            with self.assertRaisesRegex(ValueError, 'acceptance is incomplete'):
                validate_acceptance(changed, self.expected)

    def test_stale_payload_and_proof_bindings_rejected(self):
        validate_acceptance(self.acceptance, self.expected)
        changed = copy.deepcopy(self.acceptance)
        changed['inputHashes']['native'] = 'wrong'
        with self.assertRaisesRegex(ValueError, 'input hashes differ'):
            validate_acceptance(changed, self.expected)
        changed = copy.deepcopy(self.acceptance)
        changed['proofs']['closure']['sha256'] = '0'*64
        with self.assertRaisesRegex(ValueError, 'evidence identity differs'):
            validate_acceptance(changed, self.expected)

    def test_same_reviewer_or_coordinator_cannot_be_independent(self):
        validate_acceptance(self.acceptance, self.expected)
        for identity in ('semantic-fixture', 'root-fixture'):
            changed = copy.deepcopy(self.acceptance)
            changed['editorial']['independentReviewerSession'] = identity
            with self.assertRaisesRegex(ValueError, 'Distinct independent reviewer'):
                validate_acceptance(changed, self.expected)


if __name__ == '__main__':
    unittest.main()
