from proof.archive import read_issued_proof
from tests import RIGHT, WorkshopTestCase


class ProofTests(WorkshopTestCase):
    def test_handoff_keeps_old_proof(self):
        self.register_fixture('four-cells.json')
        blue = self.complete_sample().one('sample-result').attrs
        red = self.complete_sample(colour='red').one('sample-result').attrs
        old = self.browser.issue()
        self.assertEqual(old.status, 201)
        self.assertEqual(old.proof_colours(), [['1,1', 'red'], ['1,2', 'red']])
        self.assertEqual(old.values('data-cell', 'blank-cells'), RIGHT)
        self.assertEqual(old.values('data-origin'), [blue['data-sample'], red['data-sample']])
        self.assertEqual(old.values('data-receipt'), [blue['data-receipt'], red['data-receipt']])
        self.assertEqual(self.browser.guide(action='remove').status, 200)
        yellow = self.complete_sample(colour='yellow').one('sample-result').attrs
        current = self.browser.issue()
        self.assertEqual(current.status, 201)
        self.assertEqual(current.proof_colours(), [['1,1', 'yellow'], ['1,2', 'yellow'],
                                                   ['1,3', 'yellow'], ['1,4', 'yellow']])
        self.assertEqual(current.values('data-origin'),
                         [blue['data-sample'], red['data-sample'], yellow['data-sample']])
        old_id = old.one('proof-result').attrs['data-proof']
        self.assertNotEqual(old_id, current.one('proof-result').attrs['data-proof'])
        self.assertEqual(self.browser.proof(old_id).source, old.source)

    def test_reopen_archive(self):
        self.register_fixture('four-cells.json')
        first = self.complete_sample().one('sample-result').attrs
        old = self.browser.issue()
        old_id = old.one('proof-result').attrs['data-proof']
        self.complete_sample(colour='yellow')
        self.boot()
        self.assertEqual(self.browser.proof(old_id).source, old.source)
        with self.database() as database:
            recovered = read_issued_proof(database, int(old_id[2:]))
        self.assertEqual([(item.cell, item.colour) for item in recovered.colours],
                         [((1, 1), 'blue'), ((1, 2), 'blue')])
        self.assertEqual([(item.sample_id, item.receipt, item.cells) for item in recovered.origins],
                         [(first['data-sample'], first['data-receipt'], ((1, 1), (1, 2)))])

    def test_unknown_proof(self):
        result = self.browser.proof('Q-999')
        self.assertEqual(result.status, 404)
        self.assertIn('无此清样', result.source)
        self.assertEqual(result.values('data-proof'), [])

    def test_preview_only_cannot_issue(self):
        self.register_fixture('four-cells.json')
        self.assertEqual(self.browser.preview().status, 200)
        rejected = self.browser.issue()
        self.assertEqual(rejected.status, 409)
        self.assertIn('尚无成立的实涂', rejected.source)
        self.assertEqual(rejected.values('data-proof'), [])
        masked = self.register(paper='blank', paintable=[])
        self.assertEqual(masked.status, 201)
        self.assertEqual(self.browser.issue('blank').status, 409)
        with self.database() as database:
            self.assertEqual(database.execute('SELECT COUNT(*) FROM issued_proofs').fetchone()[0], 0)
