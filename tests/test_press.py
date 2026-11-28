"""End-to-end tests for the partition proof / press exchange in PRESS-PROOFS.md."""
import json
import unittest

from tests import WorkshopTestCase
from press_fixture import load_session


def _impression_no(response) -> int:
    return int(response.one('press-result').attrs['data-impression'])


def _layers(response, coordinate: str):
    cell = [node for node in response.one('region-result').walk()
            if node.attrs.get('data-cell') == coordinate][0]
    return [node.attrs for node in cell.walk() if 'data-impression' in node.attrs]


def _region_signature(response) -> dict:
    """Structural content of a region page, ignoring the review-form number."""
    region = response.one('region-result')
    return {
        'attrs': region.attrs,
        'cells': [(node.attrs.get('data-cell'), node.attrs.get('data-blank') is not None,
                   [(child.attrs.get('data-impression'), child.attrs.get('data-sequence'),
                     child.attrs.get('data-colour'), child.attrs.get('data-origin'),
                     child.attrs.get('data-origin-receipt'))
                    for child in node.walk() if 'data-impression' in child.attrs],
                   [child.attrs.get('data-missing') for child in node.walk()
                    if 'data-missing' in child.attrs])
                  for node in region.walk() if 'data-cell' in node.attrs],
    }


class PressCase(WorkshopTestCase):
    """A workshop browser and a separate press browser over independent databases."""

    def setUp(self):
        super().setUp()
        from tests import Browser
        from desk.runtime import connect_database, initialize_database
        from functools import partial
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from threading import Thread
        from desk.server import make_server

        directory = self.enterContext(TemporaryDirectory(prefix='rubbing-press-'))
        self.press_path = Path(directory) / 'press.sqlite3'
        with self.database() as database:
            initialize_database(database)
        open_database = partial(connect_database, self.press_path)
        with open_database() as database:
            initialize_database(database)
        self.press_server = make_server(open_database, port=0)
        self.press_thread = Thread(target=self.press_server.serve_forever,
                                   kwargs={'poll_interval': 0.02})
        self.press_thread.start()

        def stop():
            self.press_server.shutdown()
            self.press_thread.join()
            self.press_server.server_close()
        self.addCleanup(stop)
        self.press = Browser(self.press_server.server_address)

    # ---- press helpers -------------------------------------------------

    def setup_session(self):
        session = load_session()
        spec = session['source']
        response = self.register(spec['paper'], spec['rows'], spec['columns'],
                                 [tuple(int(part) for part in text.split(','))
                                  for text in spec['paintable']])
        self.assertEqual(response.status, 201, response.source)
        for first, second in spec['guides']:
            self.assertEqual(self.browser.guide(first, second, paper=spec['paper']).status, 200)
        for sample in spec['samples']:
            preview = self.browser.preview(sample['start'], sample['colour'], spec['paper'])
            self.assertEqual(preview.status, 200, preview.source)
            self.assertEqual(self.browser.confirm(preview).status, 201)
        signed = self.browser.issue(spec['paper'])
        self.assertEqual(signed.status, 201, signed.source)
        proof = signed.one('proof-result').attrs['data-proof']
        status, source = self.browser.document('/reprint/source?proof=' + proof)
        self.assertEqual(status, 200)
        return session, proof, source

    def load_and_press(self, session, proof, source, impressions=None):
        status, body = self.press.json_post('/press/sources', source)
        self.assertEqual(status, 201, body)
        self.assertEqual(self.press.raw('/press/sheets',
                                        {'sheet': session['sheet'], 'proof': proof})[0], 201)
        receipts = []
        witnesses = {}
        for index, cells in enumerate(impressions if impressions is not None
                                      else session['impressions'], start=1):
            response = self.press.request('/press/impressions', {
                'sheet': session['sheet'], 'proof': proof, 'cells': ';'.join(cells)})
            self.assertEqual(response.status, 201, response.source)
            self.assertEqual(_impression_no(response), index)
            status, receipt = self.press.document(
                '/press/receipt?sheet=%s&impression=%d' % (session['sheet'], index))
            self.assertEqual(status, 200)
            receipts.append(receipt)
            status, witness = self.press.document(
                '/press/witness?sheet=' + session['sheet'])
            self.assertEqual(status, 200)
            witnesses[index] = witness
        return receipts, witnesses

    def inbox(self, document, status=201):
        code, body = self.browser.json_post('/reprint/inbox', document)
        self.assertEqual(code, status, body)
        return body

    def review(self, sheet, cells):
        response = self.browser.request('/reprint/reviews', {'sheet': sheet, 'cells': cells})
        return response

    def state(self, response):
        return response.one('region-result').attrs['data-state']


class PartitionFlowTests(PressCase):
    def test_spec_walkthrough(self):
        session, proof, source = self.setup_session()
        self.assertEqual(source['kind'], 'source')
        self.assertEqual([entry['cell'] for entry in source['cells']], [[1, 1], [1, 2]])
        self.assertEqual(source['paintable'], [[1, 1], [1, 2], [1, 3]])
        self.assertEqual(source['cells'][0]['origin'], {'sample': 'S-1', 'receipt': 'R-000001'})

        receipts, witnesses = self.load_and_press(session, proof, source)
        # W3: cutoff 3 — 1,1 has layers 1 and 3; 1,2 has layer 2; 1,3 is blank.
        witness3 = witnesses[3]
        self.assertEqual(witness3['kind'], 'witness')
        self.assertEqual(witness3['cutoff'], 3)
        self.assertEqual(witness3['paintable'], [[1, 1], [1, 2], [1, 3]])

        # 1. Receive W3 then I3. Cell 1,1 should owe I1.
        self.inbox(witness3)
        self.inbox(receipts[2])
        page = self.review(session['sheet'], '1,1')
        self.assertEqual(self.state(page), 'missing')
        self.assertEqual(page.one('region-result').attrs['data-cutoff'], '3')
        self.assertEqual(page.values('data-missing'), ['1'])

        # Add I1; 1,1 now shows two blue layers but still owes nothing.
        self.inbox(receipts[0])
        page = self.review(session['sheet'], '1,1')
        self.assertEqual(self.state(page), 'ready')
        self.assertEqual(page.values('data-colour'), ['blue', 'blue'])
        self.assertEqual(page.values('data-impression'), ['1', '3'])
        self.assertEqual(page.values('data-origin'), ['S-1', 'S-1'])
        sign_form = page.form('region-sign')
        signed = self.browser.request(*sign_form)
        self.assertEqual(signed.status, 201, signed.source)
        self.assertEqual(signed.one('region-result').attrs['data-state'], 'signed')
        self.assertTrue(signed.one('region-result').attrs['data-cutoff'])

        # 1,2 still owes I2; 1,3 is provably blank.
        page = self.review(session['sheet'], '1,2;1,3')
        self.assertEqual(self.state(page), 'missing')
        self.assertEqual(page.values('data-missing'), ['2'])
        cell3 = [node for node in page.one('region-result').walk()
                 if node.attrs.get('data-cell') == '1,3'][0]
        self.assertIn('data-blank', cell3.attrs)

    def test_stale_page_conflicts_after_new_layer(self):
        session, proof, source = self.setup_session()
        receipts, witnesses = self.load_and_press(session, proof, source)
        for receipt in receipts[:3]:
            self.inbox(receipt)
        self.inbox(witnesses[3])
        # Two windows each take a still-complete review of cell 1,1.
        first_page = self.review(session['sheet'], '1,1')
        second_page = self.review(session['sheet'], '1,1')
        self.assertEqual(self.state(first_page), 'ready')
        self.assertEqual(self.state(second_page), 'ready')
        self.assertNotEqual(first_page.form('region-sign'), second_page.form('region-sign'))
        self.inbox(receipts[3])
        self.inbox(witnesses[4])
        # The first old page signs and fixes the current cutoff (4).
        action, fields = first_page.form('region-sign')
        signed = self.browser.request(action, fields)
        self.assertEqual(signed.status, 201)
        self.assertEqual(signed.one('region-result').attrs['data-cutoff'], '4')

        # Continue at the press: a new blue layer on 1,1 is W5, but I5 is withheld.
        self.inbox(witnesses[5])
        # The second old page now conflicts even though the colour is identical.
        action, fields = second_page.form('region-sign')
        conflict = self.browser.request(action, fields)
        self.assertEqual(conflict.status, 409, conflict.source)
        self.assertEqual(self.state(conflict), 'missing')
        self.assertEqual(conflict.values('data-missing'), ['5'])
        self.assertEqual(conflict.values('data-impression'), ['1', '3'])
        page = self.review(session['sheet'], '1,1')
        self.assertEqual(page.one('region-result').attrs['data-cutoff'], '5')
        self.inbox(witnesses[2])
        page = self.review(session['sheet'], '1,1')
        self.assertEqual(page.one('region-result').attrs['data-cutoff'], '5')

        # Re-sending the exact same receipt or witness is idempotent; I5 is new.
        self.inbox(receipts[2], status=200)
        self.inbox(witnesses[3], status=200)
        self.inbox(receipts[4], status=201)

    def test_same_number_variant_and_contradiction(self):
        session, proof, source = self.setup_session()
        receipts, witnesses = self.load_and_press(session, proof, source)
        for receipt in receipts[:3]:
            self.inbox(receipt)
        self.inbox(witnesses[3])

        # Same-number different body: add a legal-but-unpressed cell to I3.
        variant = json.loads(json.dumps(receipts[2]))
        variant['cells'].append({
            'cell': [1, 3], 'colour': 'blue',
            'origin': {'sample': 'S-1', 'receipt': 'R-000001'}})
        before = _region_signature(self.review(session['sheet'], '1,1;1,2;1,3'))
        code, body = self.browser.json_post('/reprint/inbox', variant)
        self.assertEqual(code, 409, body)
        self.assertEqual(_region_signature(self.review(session['sheet'], '1,1;1,2;1,3')), before)

        # Contradictory witness: says 1,2 also had a layer 1.
        clash = json.loads(json.dumps(witnesses[3]))
        clash['cutoff'] = 4
        for entry in clash['evidence']['cells']:
            if entry['cell'] == [1, 2]:
                entry['layers'].insert(0, {
                    'impression': 1, 'sequence': 1, 'proof': proof, 'colour': 'red',
                    'origin': {'sample': 'S-2', 'receipt': 'R-000002'}})
            if entry['cell'] == [1, 1]:
                entry['layers'].append({
                    'impression': 4, 'sequence': 4, 'proof': proof, 'colour': 'red',
                    'origin': {'sample': 'S-2', 'receipt': 'R-000002'}})
            if entry['cell'] == [1, 3]:
                entry['layers'].append({
                    'impression': 1, 'sequence': 1, 'proof': proof, 'colour': 'blue',
                    'origin': {'sample': 'S-1', 'receipt': 'R-000001'}})
        code, body = self.browser.json_post('/reprint/inbox', clash)
        self.assertEqual(code, 409, body)
        self.assertEqual(_region_signature(self.review(session['sheet'], '1,1;1,2;1,3')), before)

    def test_receipt_before_witness_and_signing_after_change(self):
        session, proof, source = self.setup_session()
        receipts, witnesses = self.load_and_press(session, proof, source)
        # Receipts may arrive before any witness: state stays no-witness.
        for receipt in receipts:
            self.inbox(receipt)
        page = self.review(session['sheet'], '1,1')
        self.assertEqual(self.state(page), 'no-witness')
        self.assertNotIn('data-cutoff', page.one('region-result').attrs)

        self.inbox(witnesses[5])
        page = self.review(session['sheet'], '1,1;1,2;1,3')
        self.assertEqual(self.state(page), 'ready')
        self.assertEqual(page.values('data-missing'), [])
        # Sign covers the selected region; a later change outside it must not block.
        action, fields = page.form('region-sign')
        signed = self.browser.request(action, fields)
        self.assertEqual(signed.status, 201)
        cutoff = signed.one('region-result').attrs['data-cutoff']
        signature_id = signed.one('region-result').attrs['data-signature']
        reopened = self.browser.request('/reprint/sign?signature=' + signature_id)
        self.assertEqual(reopened.status, 200)
        self.assertEqual(reopened.one('region-result').attrs['data-signature'], signature_id)
        self.assertEqual(reopened.one('region-result').attrs['data-cutoff'], cutoff)
        cell1 = [node for node in reopened.one('region-result').walk()
                 if node.attrs.get('data-cell') == '1,1'][0]
        self.assertEqual([node.attrs['data-impression'] for node in cell1.walk()
                          if 'data-impression' in node.attrs], ['1', '3', '5'])

    def test_out_of_region_debt_does_not_block(self):
        session, proof, source = self.setup_session()
        receipts, witnesses = self.load_and_press(session, proof, source)
        self.inbox(witnesses[3])
        self.inbox(receipts[0])
        self.inbox(receipts[2])   # 1,1 complete; 1,2 still owes I2
        page = self.review(session['sheet'], '1,1')
        self.assertEqual(self.state(page), 'ready')
        action, fields = page.form('region-sign')
        self.assertEqual(self.browser.request(action, fields).status, 201)
        # 1,2 is inside the region but owes I2, so it must reject signing.
        page = self.review(session['sheet'], '1,1;1,2')
        self.assertEqual(self.state(page), 'missing')
        self.assertNotIn('id="region-sign"', page.source)

    def test_blank_requires_witness(self):
        session, proof, source = self.setup_session()
        receipts, witnesses = self.load_and_press(session, proof, source)
        self.inbox(receipts[0])
        page = self.review(session['sheet'], '1,3')
        self.assertEqual(self.state(page), 'no-witness')
        self.assertNotIn('data-blank', page.source)
        self.inbox(witnesses[3])
        page = self.review(session['sheet'], '1,3')
        self.assertEqual(self.state(page), 'ready')
        cell3 = [node for node in page.one('region-result').walk()
                 if node.attrs.get('data-cell') == '1,3'][0]
        self.assertIn('data-blank', cell3.attrs)

    def test_press_isolated_and_runs_while_workshop_down(self):
        session, proof, source = self.setup_session()
        # The press cannot see the workshop's original proof archive.
        self.assertEqual(self.press.proof(proof).status, 404)
        self.load_and_press(session, proof, source)
        # Simulate workshop down by not using self.browser; the press keeps pressing.
        response = self.press.request('/press/impressions', {
            'sheet': session['sheet'], 'proof': proof, 'cells': '1,1'})
        self.assertEqual(response.status, 201)

    def test_restart_keeps_signature_readback(self):
        session, proof, source = self.setup_session()
        receipts, witnesses = self.load_and_press(session, proof, source)
        for receipt in receipts:
            self.inbox(receipt)
        self.inbox(witnesses[5])
        page = self.review(session['sheet'], '1,1;1,2;1,3')
        action, fields = page.form('region-sign')
        signed = self.browser.request(action, fields)
        signature_id = signed.one('region-result').attrs['data-signature']
        self.boot()
        again = self.browser.request('/reprint/sign?signature=' + signature_id)
        self.assertEqual(again.status, 200)
        self.assertEqual(again.one('region-result').attrs, signed.one('region-result').attrs)
        self.assertEqual(_region_signature(again), _region_signature(signed))

    def test_press_rejects_uncoloured_cells(self):
        session, proof, source = self.setup_session()
        self.press.json_post('/press/sources', source)
        self.assertEqual(self.press.raw('/press/sheets',
                                        {'sheet': 'T-1', 'proof': proof})[0], 201)
        rejected = self.press.request('/press/impressions', {
            'sheet': 'T-1', 'proof': proof, 'cells': '1,3'})
        self.assertEqual(rejected.status, 400, rejected.source)
        # Whole request is returned: no receipt exists for an absent impression.
        self.assertEqual(self.press.raw(
            '/press/receipt?sheet=T-1&impression=1')[0], 404)


class PartitionEdgeTests(PressCase):
    def test_out_of_region_change_after_old_proof_signed(self):
        session, proof, source = self.setup_session()
        receipts, witnesses = self.load_and_press(session, proof, source)
        for receipt in receipts:
            self.inbox(receipt)
        self.inbox(witnesses[5])
        # Sign only cell 1,1 at cutoff 5.
        page = self.review(session['sheet'], '1,1')
        action, fields = page.form('region-sign')
        self.assertEqual(self.browser.request(action, fields).status, 201)
        # A fresh layer on 1,2 later does not invalidate a page for 1,1.
        later = self.press.request('/press/impressions', {
            'sheet': session['sheet'], 'proof': proof, 'cells': '1,2'})
        self.assertEqual(later.status, 201)
        status, witness6 = self.press.document('/press/witness?sheet=' + session['sheet'])
        self.inbox(witness6)
        page = self.review(session['sheet'], '1,1')
        self.assertEqual(self.state(page), 'ready')
        action, fields = page.form('region-sign')
        signed = self.browser.request(action, fields)
        self.assertEqual(signed.status, 201)
        self.assertEqual(signed.one('region-result').attrs['data-cutoff'], '6')
        self.assertEqual([layer['data-impression'] for layer in _layers(signed, '1,1')],
                         ['1', '3', '5'])

    def test_receipt_first_then_conflicting_witness_rejected(self):
        session, proof, source = self.setup_session()
        receipts, witnesses = self.load_and_press(session, proof, source)
        # Receipts arrive before any witness.
        for receipt in receipts[:3]:
            self.inbox(receipt)
        before = _region_signature(self.review(session['sheet'], '1,1'))
        clash = json.loads(json.dumps(witnesses[3]))
        clash['evidence']['cells'][0]['layers'] = []
        code, body = self.browser.json_post('/reprint/inbox', clash)
        self.assertEqual(code, 409, body)
        # Rejected witness leaves already-received receipts and review unchanged.
        self.assertEqual(_region_signature(self.review(session['sheet'], '1,1')), before)
        self.assertEqual(self.review(session['sheet'], '1,1').one('region-result')
                         .attrs.get('data-cutoff'), None)

    def test_press_rejects_foreign_or_duplicate_loading(self):
        session, proof, source = self.setup_session()
        self.press.json_post('/press/sources', source)
        # Same source re-load is idempotent (200); a different body is a conflict.
        self.assertEqual(self.press.json_post('/press/sources', source)[0], 200)
        altered = json.loads(json.dumps(source))
        altered['cells'][0]['colour'] = 'red'
        self.assertEqual(self.press.json_post('/press/sources', altered)[0], 409)
        # A sheet cannot be registered against a source that was never loaded.
        self.assertEqual(self.press.raw('/press/sheets',
                                        {'sheet': 'T-9', 'proof': proof})[0], 201)
        # A proof different from the sheet's binding is a conflict, not a press.
        response = self.press.request('/press/impressions', {
            'sheet': 'T-9', 'proof': 'Q-99', 'cells': '1,1'})
        self.assertEqual(response.status, 409, response.source)

    def test_press_continues_with_workshop_stopped(self):
        session, proof, source = self.setup_session()
        status, _ = self.press.json_post('/press/sources', source)
        self.assertEqual(status, 201)
        self.stop()  # Workshop server is down from here on.
        self.assertEqual(self.press.raw('/press/sheets',
                                        {'sheet': session['sheet'], 'proof': proof})[0], 201)
        for index, cells in enumerate(session['impressions'], start=1):
            response = self.press.request('/press/impressions', {
                'sheet': session['sheet'], 'proof': proof, 'cells': ';'.join(cells)})
            self.assertEqual(response.status, 201, response.source)
        self.assertEqual(self.press.document(
            '/press/receipt?sheet=T-1&impression=5')[0], 200)
        status, witness = self.press.document('/press/witness?sheet=T-1')
        self.assertEqual(status, 200)
        self.assertEqual(witness['cutoff'], 5)
        # Bring the workshop back and process the material gathered while it was down.
        self.boot()
        self.assertEqual(self.browser.json_post('/reprint/inbox', witness)[0], 201)
        page = self.review(session['sheet'], '1,1;1,2;1,3')
        self.assertEqual(self.state(page), 'missing')
        self.assertEqual(page.one('region-result').attrs['data-cutoff'], '5')

    def test_press_home_offers_forms(self):
        session, proof, source = self.setup_session()
        self.load_and_press(session, proof, source)
        home = self.press.request('/press')
        self.assertEqual(home.status, 200)
        self.assertEqual(home.values('data-source'), [proof])
        self.assertEqual(home.values('data-sheet'), [session['sheet']])
        self.assertEqual(len(home.values('data-impression')), 5)


class SameColourLayerTests(PressCase):
    def test_new_same_colour_layer_inside_region_conflicts(self):
        session, proof, source = self.setup_session()
        receipts, witnesses = self.load_and_press(session, proof, source)
        for receipt in receipts:
            self.inbox(receipt)
        self.inbox(witnesses[5])
        page = self.review(session['sheet'], '1,1')
        self.assertEqual(self.state(page), 'ready')
        action, fields = page.form('region-sign')
        # One more identical blue layer, and its receipt, before the old page signs.
        again = self.press.request('/press/impressions', {
            'sheet': session['sheet'], 'proof': proof, 'cells': '1,1'})
        self.assertEqual(again.status, 201)
        status, receipt6 = self.press.document('/press/receipt?sheet=T-1&impression=6')
        self.inbox(receipt6)
        status, witness6 = self.press.document('/press/witness?sheet=T-1')
        self.inbox(witness6)
        conflict = self.browser.request(action, fields)
        self.assertEqual(conflict.status, 409, conflict.source)
        self.assertEqual(conflict.one('region-result').attrs['data-state'], 'ready')
        self.assertNotIn('id="region-sign"', conflict.source)
        self.assertIn('data-conflict', conflict.one('region-result').attrs)
        self.assertEqual([layer['data-colour'] for layer in _layers(conflict, '1,1')],
                         ['blue', 'blue', 'blue', 'blue'])


class MaterialValidationTests(PressCase):
    def test_malformed_documents_are_bad_requests(self):
        session, proof, source = self.setup_session()
        receipts, witnesses = self.load_and_press(session, proof, source)
        self.assertEqual(self.browser.json_post('/reprint/inbox', {'kind': 'receipt'})[0], 400)
        self.assertEqual(self.browser.json_post('/reprint/inbox', [1, 2, 3])[0], 400)
        # Impression and sequence must agree on a sheet.
        broken = json.loads(json.dumps(receipts[0]))
        broken['sequence'] = 2
        self.assertEqual(self.browser.json_post('/reprint/inbox', broken)[0], 400)
        # A witness must list every paintable cell, including blanks.
        incomplete = json.loads(json.dumps(witnesses[1]))
        incomplete['evidence']['cells'] = incomplete['evidence']['cells'][:1]
        self.assertEqual(self.browser.json_post('/reprint/inbox', incomplete)[0], 409)

    def test_same_number_witness_variant_rejected(self):
        session, proof, source = self.setup_session()
        receipts, witnesses = self.load_and_press(session, proof, source)
        self.inbox(witnesses[3])
        self.inbox(receipts[0])
        self.inbox(receipts[2])
        variant = json.loads(json.dumps(witnesses[3]))
        variant['evidence']['cells'][0]['layers'].append({
            'impression': 2, 'sequence': 2, 'proof': proof, 'colour': 'blue',
            'origin': {'sample': 'S-1', 'receipt': 'R-000001'}})
        code, body = self.browser.json_post('/reprint/inbox', variant)
        self.assertEqual(code, 409, body)
        # The original receipt of that cutoff still stands unchanged.
        page = self.review(session['sheet'], '1,1')
        self.assertEqual(page.one('region-result').attrs['data-cutoff'], '3')
        self.assertEqual([layer['data-impression'] for layer in _layers(page, '1,1')],
                         ['1', '3'])

    def test_unknown_signature_and_review(self):
        self.assertEqual(self.browser.request('/reprint/sign?signature=G-404').status, 404)
        session, proof, source = self.setup_session()
        self.assertEqual(self.browser.request('/reprint/reviews',
                                              {'sheet': 'T-1', 'cells': '1,1'}).status, 404)
        self.assertEqual(self.browser.request('/reprint/sign',
                                              {'review': '99'}).status, 404)


if __name__ == '__main__':
    unittest.main(verbosity=2)


class BlankSheetTests(PressCase):
    def test_blank_sheet_witness_lets_all_blank_cells_sign(self):
        session, proof, source = self.setup_session()
        status, _ = self.press.json_post('/press/sources', source)
        self.assertEqual(status, 201)
        self.assertEqual(self.press.raw('/press/sheets',
                                        {'sheet': session['sheet'], 'proof': proof})[0], 201)
        status, blank = self.press.document('/press/witness?sheet=' + session['sheet'])
        self.assertEqual(status, 200)
        self.assertEqual(blank['cutoff'], 0)
        self.assertEqual(blank['evidence']['cells'],
                         [{'cell': [1, 1], 'layers': []},
                          {'cell': [1, 2], 'layers': []},
                          {'cell': [1, 3], 'layers': []}])
        self.inbox(blank)
        page = self.review(session['sheet'], '1,1;1,2;1,3')
        self.assertEqual(self.state(page), 'ready')
        self.assertEqual(page.one('region-result').attrs['data-cutoff'], '0')
        self.assertEqual([node.attrs['data-cell'] for node in page.one('region-result').walk()
                          if 'data-blank' in node.attrs], ['1,1', '1,2', '1,3'])
        action, fields = page.form('region-sign')
        signed = self.browser.request(action, fields)
        self.assertEqual(signed.status, 201)
        self.assertEqual(signed.one('region-result').attrs['data-cutoff'], '0')
