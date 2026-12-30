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
            dict(issues=[], version='degen-completed-bars-v1', symbol='SPY', last_close='599', evaluated_at=at,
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

    def summary(self, **changes):
        folder = self.path.parent
        day = dict(run_id='daily-20261229', container_id='c', image_id='i', done=True)
        report = dict(day, live_enabled=False, status='SAVED_SESSION_REPORT',
                      window_start='2026-12-29T15:01:11+00:00', window_end='2026-12-29T21:00:00+00:00',
                      decision_count=1, cycle_count=18,
                      cycle_outcomes=[dict(status=['SKIPPED'], count=6), dict(status=['COMPLETE'], count=12)],
                      operation=dict(reasons=['BOUNDED_SESSION_ENDED']))
        report.update(changes)
        (folder / 'state.json').write_text(json.dumps(dict(days={at[:10]: day})))
        (folder / 'daily-20261229-report.json').write_text(json.dumps(report))
        return audit['closing_review'](folder, self.path, 'a'*64)

    def test_session_denominators(self):
        self.result['scans'][0]['observations'] *= 2
        self.result['scans'].append(dict(self.result['scans'][0], symbol='QQQ', observations=[dict(status='WATCHING')]))
        self.result['read_plans'].append(dict(self.result['read_plans'][0], symbol='QQQ'))
        self.write(gap=True)
        before = self.path.read_bytes()
        coverage = self.summary(cycle_outcomes=[dict(status=['SKIPPED'], count=7),
                                                dict(status=['COMPLETE'], count=11)])['coverage']
        self.assertEqual(coverage['by_symbol']['SPY']['PUT_delta_only'], 1)
        self.assertEqual(coverage['by_symbol']['QQQ']['no_setup'], 1)
        self.assertEqual(coverage['missing'], 60)
        self.assertEqual(coverage['slots'], {'SKIPPED': 1, 'COMPLETE': 11})
        self.assertEqual(before, self.path.read_bytes())
        self.assertNotIn('private-', json.dumps(coverage))

    def test_additional_rejection(self):
        self.result['read_plans'][0]['exclusions']['private-PUT'].append('STRIKE_TOO_DISTANT')
        self.write()
        coverage = self.summary()['coverage']
        self.assertEqual(coverage['by_symbol']['SPY']['PUT_other_block'], 1)
        self.assertEqual(coverage['other_blocks'], [(at, 'SPY', 'PUT', [audit['DELTA'], 'STRIKE_TOO_DISTANT'])])
        self.assertNotIn('private-', json.dumps(coverage))

    def test_missing_metadata_and_collector_sample(self):
        self.result['read_plans'][0].update(issues=['INVENTORY_BINDING_COVERAGE_OR_FRESHNESS'], exclusions={})
        self.write()
        result = self.summary(collection=[dict(status='FAILED', attempts=50)], collector_failures=[
            dict(error_class='ValueError', message='private-message',
                 source_capture=dict(stage='MARKET_READ', causes=[dict(error_class='HTTPStatusError', http_status=429)]))])
        self.assertEqual(result['collector']['attempts'], {'FAILED': 50})
        self.assertEqual(result['collector']['sampled'], 1)
        self.assertEqual(result['coverage']['other_blocks'][0][-1], ['INVENTORY_BINDING_COVERAGE_OR_FRESHNESS'])
        self.assertNotIn('private-', json.dumps(result))

    def test_low_delta(self):
        self.frame['inventories'][0]['contracts'][1]['delta'] = '-.1'
        self.write()
        self.assertEqual(self.summary()['coverage']['by_symbol']['SPY']['PUT_delta_low'], 1)

    def test_retained_planned(self):
        self.result['read_plans'][0].update(issues=[], instruments=[dict(contract=dict(right='PUT'))])
        self.write()
        self.assertEqual(self.summary()['coverage']['by_symbol']['SPY']['PUT_planned'], 1)

    def test_wrong_sign_is_not_delta_band(self):
        self.frame['inventories'][0]['contracts'][1]['delta'] = '.9'
        self.write()
        self.assertEqual(self.summary()['coverage']['by_symbol']['SPY']['PUT_other_block'], 1)

    def test_active_or_wrong_run(self):
        with self.assertRaisesRegex(ValueError, 'STOPPED_REPORT_REQUIRED'):
            self.summary(status='CURRENT_SESSION_REPORT')
        with self.assertRaisesRegex(ValueError, 'SESSION_MISMATCH'):
            self.summary(container_id='other')

    def test_stale_projection_retains_terminal_result(self):
        self.write()
        out = self.summary(decision_count=2, container_exit_code=2)
        self.assertEqual(out['reason'], 'DECISION_COUNT_MISMATCH')
        self.assertEqual(out['container_exit_code'], 2)
        self.assertNotIn('coverage', out)

    def test_stale_slot_status(self):
        self.write(gap=True)
        self.assertEqual(self.summary()['reason'], 'SLOT_STATUS_MISMATCH')

    def test_full_session(self):
        from datetime import datetime, timezone
        self.write()
        with closing(sqlite3.connect(self.path)) as db:
            for i in range(6, 78):
                if i >= 18:
                    db.execute("INSERT INTO execution_option_runtime_slots VALUES(?,'COMPLETE',NULL)", (start+i,))
                if i != 17:
                    stamp = datetime.fromtimestamp((start+i)*300+90, tz=timezone.utc).isoformat()
                    db.execute('INSERT INTO execution_option_opportunities VALUES(?,?,?,?,?)',
                               (f'degen:{start+i}', stamp, 'COMPLETE', json.dumps(self.frame), json.dumps(self.result)))
            db.commit()
        out = self.summary(decision_count=72, cycle_count=78,
                           cycle_outcomes=[dict(status=['COMPLETE'], count=72), dict(status=['SKIPPED'], count=6)])
        self.assertEqual(out['coverage']['missing'], 0)
        self.assertEqual(out['coverage']['by_symbol']['SPY']['PUT_delta_only'], 72)

    def test_second_day_selects_only_matching_session(self):
        self.write()
        self.summary()
        folder = self.path.parent
        day = '2026-12-30'
        with self.assertRaises(KeyError):
            audit['closing_review'](folder, self.path, 'a'*64, day)
        def advance(text):
            return text.replace('2026-12-29', day).replace('20261229', '20261230')
        for name in ('state.json', 'daily-20261229-report.json'):
            (folder / advance(name)).write_text(advance((folder / name).read_text()))
        first = audit['opening_slot'](day)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("UPDATE dashboard_snapshot SET payload=replace(payload,'2026-12-29',?)", (day,))
            db.execute('INSERT INTO execution_option_runtime_slots SELECT slot+288,status,reason '
                       'FROM execution_option_runtime_slots')
            db.execute('INSERT INTO execution_option_opportunities VALUES(?,?,?,?,?)',
                       (f'degen:{first+17}', advance(at), 'COMPLETE', advance(json.dumps(self.frame)),
                        advance(json.dumps(self.result))))
            db.commit()
        result = audit['closing_review'](folder, self.path, 'a'*64, day)
        self.assertEqual(result['session'], day)
        self.assertEqual(result['coverage']['by_symbol']['SPY']['PUT_delta_high'], 1)
        with self.assertRaisesRegex(ValueError, 'UNREVIEWED_SESSION'):
            audit['opening_slot']('2026-12-24')

    def test_wrong_scan(self):
        self.result['scans'][0]['symbol'] = 'QQQ'
        self.write()
        with self.assertRaises(ValueError):
            audit['inspect'](self.path, 'a'*64)


if __name__ == '__main__':
    unittest.main()
