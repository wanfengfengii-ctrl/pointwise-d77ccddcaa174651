from guides.view import GuideRevisionNotFound, guide_view_at
from tests import FULL, WorkshopTestCase


class PrepareTests(WorkshopTestCase):
    def test_prepare_shows_valid_edges(self):
        self.register_fixture('four-cells.json')
        view = self.browser.workspace()
        self.assertEqual(view.status, 200)
        self.assertEqual(view.values('data-cell', 'paper-cells'), FULL)
        self.assertEqual(view.values('data-edge', 'guide-edges'), ['1,2|1,3'])
        self.assertEqual(view.one('workspace').attrs['data-revision'], '1')
        self.assertIn('blue', view.source)
        with self.database() as database:
            self.assertEqual(guide_view_at(database, 'P', 0).edges, frozenset())
            self.assertEqual(guide_view_at(database, 'P', 1).edges, {((1, 2), (1, 3))})
            with self.assertRaises(GuideRevisionNotFound):
                guide_view_at(database, 'P', 2)

    def test_duplicate_paper_keeps_mask_and_guide_revision(self):
        self.register_fixture('four-cells.json')
        before = self.browser.workspace()
        duplicate = self.register(rows=2, columns=2, paintable=[(2, 2)])
        self.assertEqual(duplicate.status, 409)
        self.assertIn('已登记', duplicate.source)
        self.assertEqual(self.browser.workspace().source, before.source)

    def test_reversed_edge_keeps_existing_revision(self):
        self.register_fixture('four-cells.json')
        duplicate = self.browser.guide('1,3', '1,2')
        self.assertEqual(duplicate.status, 200)
        self.assertEqual(duplicate.one('workspace').attrs['data-revision'], '1')
        self.assertEqual(duplicate.values('data-edge'), ['1,2|1,3'])
        removed = self.browser.guide('1,3', '1,2', 'remove')
        self.assertEqual(removed.one('workspace').attrs['data-revision'], '2')
        absent = self.browser.guide(action='remove')
        self.assertEqual(absent.one('workspace').attrs['data-revision'], '2')
        self.assertEqual(absent.values('data-edge'), [])
        with self.database() as database:
            self.assertEqual(guide_view_at(database, 'P', 1).edges, {((1, 2), (1, 3))})
            self.assertEqual(guide_view_at(database, 'P', 2).edges, frozenset())

    def test_invalid_registration_keeps_number_available(self):
        self.assertEqual(self.register(rows=0).status, 400)
        self.assertEqual(self.register(paintable=[(2, 1)]).status, 400)
        self.assertEqual(self.browser.workspace().status, 404)
        self.assertEqual(self.register(paintable=[]).status, 201)
        workspace = self.browser.workspace()
        self.assertEqual(workspace.values('data-cell', 'paper-cells'), [])
        self.assertEqual(self.browser.preview().status, 400)

    def test_closed_workspace_remains_readable(self):
        self.register_fixture('four-cells.json')
        self.close_paper()
        view = self.browser.workspace()
        self.assertEqual(view.status, 200)
        self.assertEqual(view.one('workspace').attrs['data-status'], 'closed')
        self.assertEqual(view.values('data-cell', 'paper-cells'), FULL)
        self.assertEqual(view.values('data-edge'), ['1,2|1,3'])
        self.assertNotIn('id="edit-guide"', view.source)
        self.assertNotIn('id="preview-start"', view.source)
        self.close_paper()
        self.assertEqual(self.browser.workspace().source, view.source)

    def test_unknown_paper(self):
        result = self.browser.workspace('无此纸样')
        self.assertEqual(result.status, 404)
        self.assertIn('无法打开纸样', result.source)

    def test_rejects_diagonal_edge(self):
        self.assertEqual(self.register(rows=2, columns=2).status, 201)
        self.assertEqual(self.browser.guide('1,1', '1,2').status, 200)
        before = self.browser.workspace()
        invalid = self.browser.guide('1,1', '2,2')
        self.assertEqual(invalid.status, 400)
        self.assertIn('共享一条边', invalid.source)
        self.assertEqual(self.browser.workspace().source, before.source)

    def test_rejects_masked_endpoint(self):
        self.register_fixture('masked-cells.json')
        before = self.browser.workspace('M')
        invalid = self.browser.guide('1,2', '2,2', paper='M')
        self.assertEqual(invalid.status, 400)
        self.assertIn('可涂格', invalid.source)
        self.assertEqual(self.browser.workspace('M').source, before.source)

    def test_closed_paper_rejects_guide_edit(self):
        self.register_fixture('four-cells.json')
        self.close_paper()
        before = self.browser.workspace()
        self.assertEqual(self.browser.guide(action='remove').status, 409)
        self.assertEqual(self.browser.guide('1,1', '1,2').status, 409)
        self.assertEqual(self.browser.workspace().source, before.source)
