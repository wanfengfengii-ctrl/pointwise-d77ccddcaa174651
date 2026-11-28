"""The PRESS-PROOFS.md walkthrough as a runnable demonstration.

Uses the real pages of two independently backed desks: a workshop database and a
press database, each behind its own loopback HTTP server. The demonstration freezes
a proof, stops the workshop, drives the press from the frozen sample, then receives
the receipts and witnesses out of order at the workshop and signs the selected cells.
"""
import json

from press_fixture import load_session, running_desk, seed_workshop


def _impression(response) -> int:
    return int(response.one('press-result').attrs['data-impression'])


def _state(page) -> str:
    return page.one('region-result').attrs['data-state']


def _cell(page, coordinate: str):
    return [node for node in page.one('region-result').walk()
            if node.attrs.get('data-cell') == coordinate][0]


def _layers(page, coordinate: str) -> list[dict]:
    return [node.attrs for node in _cell(page, coordinate).walk()
            if 'data-impression' in node.attrs]


def _missing(page) -> list[str]:
    return page.values('data-missing')


def run(directory) -> dict:
    """Drive both desks on independent databases; return a printable report."""
    from pathlib import Path

    workshop_path = Path(directory) / 'workshop.sqlite3'
    press_path = Path(directory) / 'press.sqlite3'
    session = load_session()

    with running_desk(workshop_path) as workshop:
        proof = seed_workshop(workshop, session)
        status, source = workshop.document('/reprint/source?proof=' + proof)
        assert status == 200, source

        # The press loads the frozen source and registers a blank sheet while the
        # workshop is stopped: we shell out of the workshop server context next.
        with running_desk(press_path) as press:
            assert press.json_post('/press/sources', source)[0] == 201
            assert press.raw('/press/sheets', {'sheet': session['sheet'],
                                               'proof': proof})[0] == 201
            receipts, witnesses = [], {}
            for index, cells in enumerate(session['impressions'], start=1):
                response = press.request('/press/impressions', {
                    'sheet': session['sheet'], 'proof': proof, 'cells': ';'.join(cells)})
                assert response.status == 201, response.source
                assert _impression(response) == index
                status, document = press.document(
                    '/press/receipt?sheet=%s&impression=%d' % (session['sheet'], index))
                assert status == 200
                receipts.append(document)
                status, document = press.document('/press/witness?sheet=' + session['sheet'])
                assert status == 200
                witnesses[index] = document

            # 1. Out-of-order receipt W3 then I3: cell 1,1 owes I1.
            workshop.json_post('/reprint/inbox', witnesses[3])
            workshop.json_post('/reprint/inbox', receipts[2])
            page = workshop.request('/reprint/reviews',
                                    {'sheet': session['sheet'], 'cells': '1,1'})
            report_1 = {'state': _state(page), 'cutoff': page.one('region-result').attrs['data-cutoff'],
                        'missing': _missing(page)}
            workshop.json_post('/reprint/inbox', receipts[0])
            page = workshop.request('/reprint/reviews',
                                    {'sheet': session['sheet'], 'cells': '1,1'})
            report_1['after_i1'] = {
                'state': _state(page),
                'layers': [(layer['data-impression'], layer['data-colour'])
                           for layer in _layers(page, '1,1')],
            }
            action, fields = page.form('region-sign')
            signed = workshop.request(action, fields)
            report_1['signed'] = signed.one('region-result').attrs['data-signature']

            # 2. Two windows take the still-complete review of 1,1, then the press
            # continues while the first page signs at cutoff 4 and the second is stale.
            first_page = workshop.request('/reprint/reviews',
                                          {'sheet': session['sheet'], 'cells': '1,1'})
            second_page = workshop.request('/reprint/reviews',
                                           {'sheet': session['sheet'], 'cells': '1,1'})
            workshop.json_post('/reprint/inbox', receipts[3])
            workshop.json_post('/reprint/inbox', witnesses[4])
            action, fields = first_page.form('region-sign')
            first_signed = workshop.request(action, fields)
            workshop.json_post('/reprint/inbox', witnesses[5])
            action, fields = second_page.form('region-sign')
            stale = workshop.request(action, fields)

            # 3. Re-send identical material, then attempt to alter I3 and W2.
            replay_receipt = workshop.json_post('/reprint/inbox', receipts[2])[0]
            replay_witness = workshop.json_post('/reprint/inbox', witnesses[5])[0]
            variant = json.loads(json.dumps(receipts[2]))
            variant['cells'].append({'cell': [1, 3], 'colour': 'blue',
                                     'origin': {'sample': 'S-1', 'receipt': 'R-000001'}})
            altered = workshop.json_post('/reprint/inbox', variant)[0]
            clash = json.loads(json.dumps(witnesses[3]))
            clash['cutoff'] = 4
            for entry in clash['evidence']['cells']:
                if entry['cell'] == [1, 2]:
                    entry['layers'].insert(0, {
                        'impression': 1, 'sequence': 1, 'proof': proof, 'colour': 'red',
                        'origin': {'sample': 'S-2', 'receipt': 'R-000002'}})
                elif entry['cell'] == [1, 1]:
                    entry['layers'].append({
                        'impression': 4, 'sequence': 4, 'proof': proof, 'colour': 'red',
                        'origin': {'sample': 'S-2', 'receipt': 'R-000002'}})
                elif entry['cell'] == [1, 3]:
                    entry['layers'].append({
                        'impression': 1, 'sequence': 1, 'proof': proof, 'colour': 'blue',
                        'origin': {'sample': 'S-1', 'receipt': 'R-000001'}})
            contradictory = workshop.json_post('/reprint/inbox', clash)[0]

            # 4. Blank cell proof; late W2 does not roll the cutoff back.
            blank = workshop.request('/reprint/reviews',
                                     {'sheet': session['sheet'], 'cells': '1,3'})
            workshop.json_post('/reprint/inbox', witnesses[2])
            late = workshop.request('/reprint/reviews',
                                    {'sheet': session['sheet'], 'cells': '1,3'})
            signature_id = first_signed.one('region-result').attrs['data-signature']
            reopened = workshop.request('/reprint/sign?signature=' + signature_id)

        # Workshop restarted on the same database: signature and proof still read back.
        with running_desk(workshop_path) as reopened_workshop:
            status, readback = reopened_workshop.document('/reprint/source?proof=' + proof)
            again = reopened_workshop.request('/reprint/sign?signature=' + signature_id)
            restarted_signature = again.one('region-result').attrs.get('data-signature')
            original = reopened_workshop.proof(proof)
            proof_colours = original.proof_colours()
            proof_origins = original.values('data-origin')
            workspace = reopened_workshop.workspace(session['source']['paper'])
            trial_samples = workspace.values('data-sample')

    return {
        'proof': proof,
        'sheet': session['sheet'],
        'source': source,
        'ordinary': {
            'trial_samples': trial_samples,
            'proof_colours': proof_colours,
            'proof_origins': proof_origins,
        },
        'receipts': [{'impression': receipt['impression'], 'cells': receipt['cells']}
                     for receipt in receipts],
        'walkthrough': {
            'step1': report_1,
            'step2': {
                'first_sign_status': first_signed.status,
                'first_cutoff': first_signed.one('region-result').attrs['data-cutoff'],
                'stale_status': stale.status,
                'stale_state': _state(stale),
                'stale_impressions': [layer['data-impression'] for layer in _layers(stale, '1,1')],
            },
            'step3': {'replay_receipt': replay_receipt, 'replay_witness': replay_witness,
                      'altered_status': altered, 'contradictory_status': contradictory},
            'step4': {'blank_state': _state(blank),
                      'blank': 'data-blank' in _cell(blank, '1,3').attrs,
                      'after_late_state': _state(late),
                      'late_cutoff': late.one('region-result').attrs['data-cutoff'],
                      'signature_id': signature_id,
                      'reopened_cutoff': reopened.one('region-result').attrs['data-cutoff']},
        },
        'restart': {'signature_id': restarted_signature,
                    'proof_still_readable': original.status == 200},
    }


def run_in_temporary_directory() -> dict:
    from tempfile import TemporaryDirectory

    with TemporaryDirectory(prefix='rubbing-reprint-') as directory:
        return run(directory)


def main() -> int:
    print(json.dumps(run_in_temporary_directory(), ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
