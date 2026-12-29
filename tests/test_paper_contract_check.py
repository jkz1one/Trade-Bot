import json
import runpy
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

audit = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/paper-contract-check.py'))
at, start = audit['AT'], audit['OPEN']


class ContractCheck(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name).resolve() / 'options.db'
        self.config = dict(engine=dict(limits=dict(mode='PAPER')),
                           strategy=dict(selection=dict(minimum_abs_delta='.3', maximum_abs_delta='.6')))
        self.frame = dict(inventories=[dict(symbol='SPY', expiration=at[:10], contracts=[
            dict(instrument=dict(instrument_id='private-' + side, contract=dict(
                underlying='SPY', expiration=at[:10], right=side, strike='600')),
                delta=d, greek_provenance='OBSERVED')
            for side, d in [('CALL', '.5'), ('PUT', '-.7')]])])
        self.result = dict(reason='NO_ADMITTED_CONTRACT', scans=[
            dict(version='degen-completed-bars-v1', symbol='SPY', last_close='599', evaluated_at=at,
                 observations=[dict(status='CONFIRMED', family='ORB_CONTINUATION', right='PUT')])],
            read_plans=[dict(symbol='SPY', evaluated_at=at, instruments=[], issues=['NO_ELIGIBLE_METADATA'],
                             exclusions={'private-CALL': [audit['IDENTITY']], 'private-PUT': [audit['DELTA']]})])

    def write(self, gap=False):
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript("""
            CREATE TABLE dashboard_snapshot(id,payload);
            CREATE TABLE execution_option_runtime(id,config_json);
            CREATE TABLE execution_option_runtime_slots(slot,status,reason);
            CREATE TABLE execution_option_opportunities(cycle_key,started_at,status,inputs_json,result_json);
            """)
            db.execute('INSERT INTO dashboard_snapshot VALUES(1,?)',
                       (json.dumps(dict(binding_sha256='a'*64, published_at=at)),))
            db.execute('INSERT INTO execution_option_runtime VALUES(1,?)', (json.dumps(self.config),))
            for i in range(18):
                skip = i < 6 or (gap and i == 14)
                db.execute('INSERT INTO execution_option_runtime_slots VALUES(?,?,?)',
                           (start+i, 'SKIPPED' if skip else 'COMPLETE', 'RUNTIME_SLOT_NOT_OBSERVED'))
            db.execute('INSERT INTO execution_option_opportunities VALUES(?,?,?,?,?)',
                       (f'degen:{start+17}:portfolio:12', at, 'COMPLETE',
                        json.dumps(self.frame), json.dumps(self.result)))
            db.commit()

    def test_bound_copy_and_split_exclusions(self):
        self.write()
        before = self.path.read_bytes()
        value = audit['inspect'](self.path, 'a'*64)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertNotIn('private-', json.dumps(value))
        self.assertTrue(value['opening_six_skipped'] and value['next_twelve_complete'])
        call, put = value['contracts']
        self.assertTrue(call['identity_exclusion'] and call['same_day'] and not call['matches_setup'])
        self.assertTrue(put['matches_setup'] and put['sign_ok'] and put['delta_exclusion'] and not put['in_band'])

    def test_real_gap_and_sign(self):
        self.frame['inventories'][0]['contracts'][1]['delta'] = '.3'
        self.write(gap=True)
        value = audit['inspect'](self.path, 'a'*64)
        self.assertFalse(value['next_twelve_complete'])
        self.assertFalse(value['contracts'][1]['sign_ok'])
        self.assertTrue(value['contracts'][1]['in_band'])

    def test_wrong_publication(self):
        self.write()
        with self.assertRaisesRegex(ValueError, 'PUBLICATION_MISMATCH'):
            audit['inspect'](self.path, 'b'*64)

    def test_wrong_mode(self):
        self.config['engine']['limits']['mode'] = 'LIVE'
        self.write()
        with self.assertRaisesRegex(ValueError, 'PAPER_REQUIRED'):
            audit['inspect'](self.path, 'a'*64)

    def test_wrong_scan(self):
        self.result['scans'][0]['symbol'] = 'QQQ'
        self.write()
        with self.assertRaises(ValueError):
            audit['inspect'](self.path, 'a'*64)


if __name__ == '__main__':
    unittest.main()
