from colour.ledger import list_applied_samples
from tests import LEFT, WorkshopTestCase


class SamplingTests(WorkshopTestCase):
    def test_preview_and_confirm(self):
        self.register_fixture('four-cells.json')
        preview = self.browser.preview()
        self.assertEqual(preview.status, 200)
        self.assertEqual(preview.values('data-cell', 'preview-cells'), LEFT)
        self.assertEqual(preview.values('data-receipt'), [])
        with self.database() as database:
            self.assertEqual(list_applied_samples(database, 'P'), ())
        result = self.browser.confirm(preview)
        self.assertEqual(result.status, 201)
        self.assertEqual(result.values('data-cell', 'applied-cells'), LEFT)
        sample = result.one('sample-result').attrs
        self.assertEqual(sample['data-colour'], 'blue')
        self.assertTrue(sample['data-receipt'])
        self.assertEqual(self.browser.sample(sample['data-sample']).source, result.source)

    def test_row_major_for_branched_grid(self):
        self.assertEqual(self.register(rows=2, columns=3).status, 201)
        self.assertEqual(self.browser.guide('1,3', '2,3').status, 200)
        expected = ['1,1', '1,2', '1,3', '2,1', '2,2', '2,3']
        preview = self.browser.preview('2,3', 'red')
        self.assertEqual(preview.values('data-cell', 'preview-cells'), expected)
        sample = self.browser.confirm(preview)
        self.assertEqual(sample.status, 201)
        self.assertEqual(sample.values('data-cell', 'applied-cells'), expected)

    def test_unknown_sample(self):
        result = self.browser.sample('S-999')
        self.assertEqual(result.status, 404)
        self.assertIn('无此实涂', result.source)
        self.assertEqual(result.values('data-receipt'), [])

    def test_masked_start(self):
        self.register_fixture('masked-cells.json')
        for start in ('2,2', '3,1', '0,1'):
            with self.subTest(start=start):
                result = self.browser.preview(start, paper='M')
                self.assertEqual(result.status, 400)
                self.assertIn('起格不可涂', result.source)
                self.assertNotIn('id="confirm"', result.source)
                self.assertEqual(result.values('data-receipt'), [])
        with self.database() as database:
            self.assertEqual(list_applied_samples(database, 'M'), ())
            self.assertEqual(database.execute('SELECT COUNT(*) FROM sample_previews').fetchone()[0], 0)

    def test_unknown_colour(self):
        self.register_fixture('four-cells.json')
        result = self.browser.preview(colour='green')
        self.assertEqual(result.status, 400)
        self.assertIn('未知色号', result.source)
        self.assertNotIn('id="confirm"', result.source)
        self.assertEqual(result.values('data-receipt'), [])
        with self.database() as database:
            self.assertEqual(list_applied_samples(database, 'P'), ())
            self.assertEqual(database.execute('SELECT COUNT(*) FROM sample_previews').fetchone()[0], 0)

    def test_read_sample_after_guide_removal(self):
        self.register_fixture('four-cells.json')
        sample = self.complete_sample()
        attrs = sample.one('sample-result').attrs
        self.assertEqual(self.browser.guide(action='remove').status, 200)
        self.boot()
        readback = self.browser.sample(attrs['data-sample'])
        self.assertEqual(readback.status, 200)
        self.assertEqual(readback.values('data-cell', 'applied-cells'), LEFT)
        self.assertEqual(readback.one('sample-result').attrs, attrs)

    def test_workspace_after_reopen(self):
        self.register_fixture('four-cells.json')
        sample = self.complete_sample()
        attrs = sample.one('sample-result').attrs
        self.assertEqual(self.browser.guide(action='remove').status, 200)
        self.boot()
        workspace = self.browser.workspace()
        self.assertEqual(workspace.status, 200)
        self.assertEqual(workspace.values('data-edge'), [])
        self.assertEqual(workspace.one('workspace').attrs['data-revision'], '2')
        self.assertEqual(workspace.values('data-cell', attrs['data-sample'] + '-cells'), LEFT)
        self.assertEqual(workspace.values('data-receipt'), [attrs['data-receipt']])
        self.assertEqual(self.browser.sample(attrs['data-sample']).source, sample.source)
