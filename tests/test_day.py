import json
import unittest

from tests import FULL, LEFT, RIGHT, WorkshopTestCase


class WorkshopDayTests(WorkshopTestCase):
    def test_workshop_day(self):
        fixture = self.register_fixture('four-cells.json')
        self.assertEqual(self.browser.workspace().values('data-edge'), ['1,2|1,3'])
        first_student, second_student = self.peer(), self.peer()
        first_preview = first_student.preview()
        second_preview = second_student.preview()
        self.assertEqual(first_preview.values('data-cell', 'preview-cells'), LEFT)
        self.assertEqual(second_preview.values('data-cell', 'preview-cells'), LEFT)
        self.assertNotEqual(first_preview.form('confirm'), second_preview.form('confirm'))

        first = first_student.confirm(first_preview)
        self.assertEqual(first.status, 201)
        self.assertEqual(first.values('data-cell', 'applied-cells'), LEFT)
        first_id = first.one('sample-result').attrs['data-sample']
        first_proof = self.browser.issue()
        self.assertEqual(first_proof.status, 201)
        first_proof_id = first_proof.one('proof-result').attrs['data-proof']
        first_colours = [['1,1', 'blue'], ['1,2', 'blue']]
        self.assertEqual(first_proof.proof_colours(), first_colours)
        self.assertEqual(first_proof.values('data-origin'), [first_id])

        self.assertEqual(self.browser.guide(action='remove').status, 200)
        workspace = self.browser.workspace()
        left_after_removal = workspace.values('data-cell', first_id + '-cells')
        self.assertEqual(left_after_removal, LEFT)
        self.assertEqual(self.browser.sample(first_id).source, first.source)
        self.assertEqual(self.browser.proof(first_proof_id).source, first_proof.source)

        replacement = second_student.confirm(second_preview)
        self.assertEqual(replacement.status, 409)
        attrs = replacement.one('preview').attrs
        self.assertEqual(attrs['data-state'], 'pending')
        self.assertEqual(attrs['data-colour'], 'blue')
        self.assertEqual(attrs['data-start'], '1,1')
        self.assertEqual(replacement.values('data-cell', 'preview-cells'), FULL)
        self.assertEqual(replacement.values('data-receipt'), [])
        self.assertEqual(self.browser.workspace().values('data-sample'), [first_id])
        second = second_student.confirm(replacement)
        self.assertEqual(second.status, 201)
        second_id = second.one('sample-result').attrs['data-sample']
        self.assertEqual(second.values('data-cell', 'applied-cells'), FULL)
        self.assertEqual(self.browser.workspace().values('data-sample'), [first_id, second_id])

        self.assertEqual(self.browser.guide().status, 200)
        third = self.complete_sample('1,4', 'red')
        third_id = third.one('sample-result').attrs['data-sample']
        self.assertEqual(third.values('data-cell', 'applied-cells'), RIGHT)
        new_proof = self.browser.issue()
        self.assertEqual(new_proof.status, 201)
        new_proof_id = new_proof.one('proof-result').attrs['data-proof']
        expected_colours = [['1,1', 'blue'], ['1,2', 'blue'], ['1,3', 'red'], ['1,4', 'red']]
        self.assertEqual(new_proof.proof_colours(), expected_colours)
        self.assertEqual(new_proof.values('data-origin'), [first_id, second_id, third_id])
        self.assertEqual(new_proof.values('data-cell', 'origin-' + second_id + '-cells'), FULL)
        self.assertEqual(new_proof.values('data-cell', 'blank-cells'), [])
        self.assertEqual(self.browser.workspace().one('workspace').attrs['data-status'], 'open')

        last_preview = self.browser.preview(colour='yellow')
        self.close_paper()
        self.boot()
        self.assertEqual(self.browser.workspace().one('workspace').attrs['data-status'], 'closed')
        self.assertEqual(self.browser.guide(action='remove').status, 409)
        rejected = self.browser.confirm(last_preview)
        self.assertEqual(rejected.status, 409)
        self.assertEqual(rejected.values('data-receipt'), [])
        self.assertEqual(self.browser.workspace().values('data-sample'), [first_id, second_id, third_id])
        self.assertEqual(self.browser.sample(first_id).source, first.source)
        old_readback = self.browser.proof(first_proof_id)
        new_readback = self.browser.proof(new_proof_id)
        self.assertEqual(old_readback.source, first_proof.source)
        self.assertEqual(new_readback.source, new_proof.source)

        print('POINTWISE_SCENARIO ' + json.dumps({
            'case_id': 'v6',
            'input': {'paper': fixture, 'start': '1,1', 'colour': 'blue',
                      'edit': 'remove central guide before second student confirms'},
            'expected': {'old_sample': LEFT, 'state': 'pending', 'offered': FULL, 'receipts': []},
            'actual': {'old_sample': left_after_removal, 'state': attrs['data-state'],
                       'offered': replacement.values('data-cell', 'preview-cells'),
                       'receipts': replacement.values('data-receipt')},
            'downstream_expected': {'confirmed': FULL, 'first_proof': first_colours},
            'downstream_actual': {'confirmed': second.values('data-cell', 'applied-cells'),
                                  'first_proof': old_readback.proof_colours()},
            'code_paths': ['desk/confirmation.py', 'colour/apply.py', 'colour/reach.py',
                           'colour/ledger.py', 'proof/archive.py'],
            'oracle': 'The middle guide cuts the single row into two adjacent pairs. Removing it connects the row while the original blue proof retains its two signed cells.',
        }, ensure_ascii=False))
        print('POINTWISE_SCENARIO ' + json.dumps({
            'case_id': 'v7',
            'input': {'coverage_in_order': [first.values('data-cell', 'applied-cells'),
                                            second.values('data-cell', 'applied-cells'),
                                            third.values('data-cell', 'applied-cells')],
                      'colours_in_order': ['blue', 'blue', 'red']},
            'expected': {'colours': expected_colours, 'origins': [first_id, second_id, third_id]},
            'actual': {'colours': new_proof.proof_colours(), 'origins': new_proof.values('data-origin')},
            'downstream_expected': {'first_proof': first_colours, 'second_proof': expected_colours},
            'downstream_actual': {'first_proof': old_readback.proof_colours(),
                                  'second_proof': new_readback.proof_colours()},
            'code_paths': ['colour/composite.py', 'proof/eligibility.py', 'proof/issue.py',
                           'proof/archive.py', 'proof/print_view.py'],
            'oracle': 'The second blue application covers the whole row. The third application overwrites only the right pair. The first signed paper still has only its initial left pair.',
        }, ensure_ascii=False))


if __name__ == '__main__':
    unittest.main(verbosity=2)
