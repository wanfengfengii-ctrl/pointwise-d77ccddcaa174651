from colour.ledger import list_applied_samples
from tests import FULL, LEFT, WorkshopTestCase


class DeskTests(WorkshopTestCase):
    def _check_pending(self, preview, expected_cells, colour):
        self.assertEqual(preview.status, 409)
        attrs = preview.one('preview').attrs
        self.assertEqual(attrs['data-state'], 'pending')
        self.assertEqual(attrs['data-paper'], 'P')
        self.assertEqual(attrs['data-start'], '1,1')
        self.assertEqual(attrs['data-colour'], colour)
        self.assertEqual(preview.values('data-cell', 'preview-cells'), expected_cells)
        self.assertEqual(preview.values('data-receipt'), [])
        self.assertEqual(preview.values('data-sample'), [])
        action, fields = preview.form('confirm')
        self.assertEqual(action, '/confirm')
        self.assertIn('preview', fields)

    def test_changed_preview_requires_confirmation(self):
        self.register_fixture('four-cells.json')
        student = self.peer()
        old = student.preview()
        self.assertEqual(old.values('data-cell', 'preview-cells'), LEFT)
        self.assertEqual(self.browser.guide(action='remove').status, 200)
        pending = student.confirm(old)
        self._check_pending(pending, FULL, 'blue')
        self.assertNotEqual(old.form('confirm'), pending.form('confirm'))
        with self.database() as database:
            self.assertEqual(list_applied_samples(database, 'P'), ())
        result = student.confirm(pending)
        self.assertEqual(result.status, 201)
        self.assertEqual(result.values('data-cell', 'applied-cells'), FULL)
        self.assertEqual(result.one('sample-result').attrs['data-colour'], 'blue')
        with self.database() as database:
            self.assertEqual(len(list_applied_samples(database, 'P')), 1)

    def test_range_shrink(self):
        self.assertEqual(self.register().status, 201)
        student = self.peer()
        old = student.preview(colour='red')
        self.assertEqual(old.values('data-cell', 'preview-cells'), FULL)
        self.assertEqual(self.browser.guide().status, 200)
        pending = student.confirm(old)
        self._check_pending(pending, LEFT, 'red')
        with self.database() as database:
            self.assertEqual(list_applied_samples(database, 'P'), ())
        result = student.confirm(pending)
        self.assertEqual(result.status, 201)
        self.assertEqual(result.values('data-cell', 'applied-cells'), LEFT)
        self.assertEqual(result.one('sample-result').attrs['data-colour'], 'red')

    def test_closed_confirmation(self):
        self.register_fixture('four-cells.json')
        old = self.browser.preview()
        self.close_paper()
        result = self.browser.confirm(old)
        self.assertEqual(result.status, 409)
        self.assertIn('已结样', result.source)
        self.assertNotIn('id="confirm"', result.source)
        self.assertEqual(result.values('data-receipt'), [])
        with self.database() as database:
            self.assertEqual(list_applied_samples(database, 'P'), ())

    def test_unrelated_guide_edit_keeps_confirmation(self):
        self.assertEqual(self.register(columns=6).status, 201)
        self.assertEqual(self.browser.guide().one('workspace').attrs['data-revision'], '1')
        student = self.peer()
        old = student.preview()
        self.assertEqual(old.values('data-cell', 'preview-cells'), LEFT)
        edit = self.browser.guide('1,4', '1,5')
        self.assertEqual(edit.one('workspace').attrs['data-revision'], '2')
        result = student.confirm(old)
        self.assertEqual(result.status, 201)
        self.assertEqual(result.values('data-cell', 'applied-cells'), LEFT)
        self.assertTrue(result.one('sample-result').attrs['data-receipt'])

    def test_consumed_form_cannot_create_another_sample(self):
        self.register_fixture('four-cells.json')
        first = self.browser.preview()
        self.assertEqual(self.browser.confirm(first).status, 201)
        second = self.browser.preview(colour='red')
        self.assertNotEqual(first.form('confirm'), second.form('confirm'))
        repeated = self.browser.confirm(first)
        self.assertEqual(repeated.status, 404)
        self.assertEqual(repeated.values('data-receipt'), [])
        with self.database() as database:
            self.assertEqual([sample.colour for sample in list_applied_samples(database, 'P')], ['blue'])
