from contextlib import redirect_stderr
from io import StringIO

from desk.runtime import main
from guides.view import guide_view_at
from paper.catalog import get_paper
from tests import SAMPLES, WorkshopTestCase


class InitializeTests(WorkshopTestCase):
    def test_repeat_init_keeps_user_work(self):
        command = ['--db', str(self.db_path)]
        self.assertEqual(main(command + ['load', str(SAMPLES / 'four-cells.json')]), 0)
        self.assertEqual(main(command + ['load', str(SAMPLES / 'masked-cells.json')]), 0)
        self.assertEqual(self.browser.guide(action='remove').status, 200)
        sample = self.complete_sample()
        proof = self.browser.issue()
        workspace = self.browser.workspace()
        masked = self.browser.workspace('M')
        self.assertEqual(main(command + ['init']), 0)
        self.assertEqual(main(command + ['init']), 0)
        with redirect_stderr(StringIO()) as errors:
            duplicate = main(command + ['load', str(SAMPLES / 'four-cells.json')])
        self.assertEqual(duplicate, 1)
        self.assertIn('已登记', errors.getvalue())
        self.boot()
        self.assertEqual(self.browser.workspace().source, workspace.source)
        self.assertEqual(self.browser.workspace('M').source, masked.source)
        self.assertEqual(self.browser.sample(sample.values('data-sample')[0]).source, sample.source)
        self.assertEqual(self.browser.proof(proof.values('data-proof')[0]).source, proof.source)
        with self.database() as database:
            self.assertEqual(get_paper(database, 'M').paintable, {(1, 1), (1, 2), (2, 1)})
            self.assertEqual(guide_view_at(database, 'P', 1).edges, {((1, 2), (1, 3))})
            self.assertEqual(guide_view_at(database, 'P', 2).edges, set())
