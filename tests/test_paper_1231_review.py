import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

scripts = Path(__file__).resolve().parents[1] / 'scripts'
review = runpy.run_path(str(scripts / 'paper-1231-review.py'))
follow = runpy.run_path(str(scripts / 'paper-follow.py'))


class Review(unittest.TestCase):
    def setUp(self):
        stem = review['STEM']
        self.row = dict(chain_id='private', chain_symbol='SPY', type='call', id='secret',
                        underlying_type='equity', trade_value_multiplier='100', strike_price='500',
                        expiration_date='2026-12-31', state='active', tradability='tradable')
        args = {k:self.row[k] for k in ('chain_id','expiration_date','state','tradability')}
        args['expiration_dates'] = args.pop('expiration_date')
        call = dict(tool='get_option_instruments',label='spy-paired-listed-strikes',arguments=args)
        plan = dict(calls=[call])
        self.rows = [self.row]
        raw = dict(structuredContent=dict(data=dict(instruments=self.rows, next='private_cursor')))
        receipt = dict(tool=call['tool'],label=call['label'],completed=True,raw=raw)
        self.result = dict(plan=plan,observations=[receipt],status='COMPLETE')
        self.files = {'result':dict(step=stem,reason='STRIKE_LISTING_INVALID',live_enabled=False),
                      'reservation':dict(revision='b7e4c04e81306b78113603c53230872e49b71c3e'),
                      stem+'-plan':plan, stem:dict(operation='capture',status='COMPLETE',
                                                 execution_authority=False,result=self.result)}

    def check(self, expected):
        with patch.dict(review['listing'].__globals__,load=self.files.__getitem__):
            out = review['listing']()
        self.assertEqual(out['check'], expected)
        self.assertNotRegex(json.dumps(out),'secret|private')
        return out

    def test_nullable_instruments_preserve_other_findings_and_first_failure(self):
        schemas = json.loads((scripts.parent/'tests/fixtures/robinhood_read_schemas.json').read_text())
        schema = schemas['tools']['get_option_instruments']['outputSchema']
        self.assertIn('null',schema['properties']['data']['properties']['instruments']['items']['type'])
        self.rows.extend([None, self.row, None])
        result = self.check('null_row')
        self.assertEqual(result['mismatches'], {'null_row':2, 'duplicate_id':1})
        self.assertEqual(result['sides'], {'call':2,'other':2})
        self.rows.extend([None]*253)
        self.assertEqual(self.check('PAGE_LIMIT')['mismatches']['null_row'], 255)

    def test_bounds(self):
        self.rows.clear()
        self.check('EMPTY')
        self.rows.extend(dict(self.row,id=str(i)) for i in range(256))
        self.check('UNEXPLAINED')
        self.rows.append(self.row)
        self.check('PAGE_LIMIT')

    def test_first_check(self):
        self.rows.append(self.row)
        self.check('duplicate_id')
        self.row['strike_price'] = 'NaN'
        self.check('strike')
        self.row['chain_symbol'] = 'other'
        self.check('chain_symbol')
        self.result['plan'] = {}
        self.check('PLAN_OR_PAGE_COUNT')

    def test_timer_guard_keeps_blocking(self):
        for name, tag in [('NextElapseUSecRealtime','NEXT'),('LastTriggerUSec','LAST')]:
            for wire in ('t 0','t 18446744073709551615','s 42'):
                with patch.object(follow['host'],'command',return_value=wire), self.assertRaisesRegex(ValueError,tag):
                    follow['upgrade_time'](name)
        with self.assertRaisesRegex(ValueError,'INTERVAL'):
            follow['upgrade_delay'](999,998)

    def test_journal_projection(self):
        lines = [dict(_SYSTEMD_UNIT=review['UNIT'],MESSAGE='PAPER_OFFLINE {"step":"BLOCKED"}'),
                 dict(UNIT='apt-daily-upgrade.service',MESSAGE='Finished private'),
                 dict(UNIT='apt-daily-upgrade.service',MESSAGE='private')]
        wire = '\n'.join(json.dumps(dict(row,__REALTIME_TIMESTAMP='1000000')) for row in lines)
        with patch.dict(review['events'].__globals__,read=lambda *a: wire):
            self.assertEqual([row[1] for row in review['events']()],['BLOCKED','service_Finished'])


if __name__ == '__main__':
    unittest.main()
