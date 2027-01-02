"""The reporter-only maintenance transaction has an exact diff and durable rollback."""
import copy
import importlib.util
import json
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
import tempfile

spec = importlib.util.spec_from_file_location('paper_install',
    Path(__file__).parents[1] / 'scripts/paper-report-install.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class InstallTests(TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.old = {'version':'paper-daily-v1','release':m.RELEASE,'image_id':m.IMAGE,
                    'max_feed_recoveries':2,'helper_release':m.BASE,'image_evidence':'image',
                    'release_evidence':'gate','helper_binding':{'helper_release':m.BASE,
                        'fixed_inputs_sha256':'fixed','files':{m.REPORTER:'old','scripts/paper-daily.py':'same'}}}
        self.new_binding = copy.deepcopy(self.old['helper_binding'])
        self.new_binding['helper_release'] = m.PATCH
        self.new_binding['files'][m.REPORTER] = 'new'
        self.day = {'run_id':m.RUN,'image_id':m.IMAGE,'container_id':'a'*64,
                    'launch_attempted':True,'done':True}
        self.state = {'days':{m.SESSION:self.day},'status':'WAITING_NEXT_SESSION','live_enabled':False}
        self.saved = {'run_id':m.RUN,'image_id':m.IMAGE,'container_id':self.day['container_id'],
                      'status':'SAVED_SESSION_REPORT','container_exit_code':0,'live_enabled':False,
                      'provider_calls':False,'state_modified':False,'decision_count':72,'account_total_fills':0,
                      'run_issues':[], 'operation':{'state':'STOPPED','container_running':False,
                                                   'reasons':['BOUNDED_SESSION_ENDED']}}
        self.values = {'config.json':self.old,'state.json':self.state,m.RUN+'-report.json':self.saved}
        self.writes = []
        def save(path,value):
            self.writes.append((path.name,copy.deepcopy(value)))
            self.values[path.name] = copy.deepcopy(value)
        self.worker = SimpleNamespace(enabled=lambda:True,active=lambda:[],verify=Mock(),
           container=lambda *args,**kwargs:{'Id':self.day['container_id'],
              'State':{'Status':'exited','ExitCode':0,'OOMKilled':False}})
        self.daily = SimpleNamespace(HOME=self.home,UNIT='daily',UNIT_HOME=self.home,
            host=SimpleNamespace(STATE=self.home),Backend=lambda _:self.worker,
            read=lambda p:copy.deepcopy(self.values.get(p.name)),save=save,units=lambda _: {},
            module=lambda *args:SimpleNamespace(helper_binding=lambda *args:self.new_binding))
        handoff = self.home/'handoff.json'
        handoff.write_text('{"snapshot":{"binding_sha256":"bound"}}')
        audit = SimpleNamespace(HANDOFF=handoff,stopped_account=lambda *args:
                                {'status':'STOPPED_VIEW_FLAT','fill_count':0})
        self.switch = Mock()
        self.child = Mock(return_value=SimpleNamespace(returncode=0,stdout=json.dumps(self.saved)))
        self.out = {}
        self.patches = patch.multiple(m,now=lambda:m.CLOSED,validate_gate=lambda _:{'verified':True},
            check_diff=lambda:None,audit_module=lambda:audit,switch=self.switch,
            command=lambda *a:'enabled' if 'is-enabled' in a else 'active', lock=lambda *a,**k:nullcontext())
        self.patches.start()
        self.addCleanup(self.patches.stop)
        p = patch.object(m.subprocess,'run',self.child)
        p.start()
        self.addCleanup(p.stop)

    def test_install_exact_binding_and_keeps_all_original_state(self):
        m.install(self.daily,self.out)
        self.switch.assert_called_once_with(m.PATCH)
        self.assertEqual(self.out['status'],'REPORTER_INSTALLED')
        self.assertEqual(self.values['config.json']['release'],m.RELEASE)
        self.assertEqual(self.values['config.json']['helper_release'],m.PATCH)
        self.assertEqual(self.values['config.json']['release_evidence'],self.old['release_evidence'])
        self.assertEqual(self.values['state.json'],self.state)
        self.assertEqual(self.values[m.RUN+'-report.json'],self.saved)
        self.assertEqual(self.values[m.RECEIPT]['status'],'INSTALLED')
        self.assertEqual([name for name,_ in self.writes],
            [m.RECEIPT,m.RECEIPT,'config.json',m.RECEIPT])
        self.assertEqual(self.child.call_args.kwargs['timeout'],40)

    def test_bad_replay_restores_checkout_and_config(self):
        self.child.return_value.stdout=json.dumps(dict(self.saved,decision_count=71))
        with self.assertRaisesRegex(ValueError,'STOPPED_REPORT_CHANGED'):
            m.install(self.daily,self.out)
        self.assertEqual([c.args[0] for c in self.switch.call_args_list],[m.PATCH,m.BASE])
        self.assertEqual(self.values['config.json'],self.old)
        self.assertEqual(self.values[m.RECEIPT]['status'],'ROLLED_BACK')

    def test_unrelated_binding_change_rejected(self):
        self.new_binding['files']['scripts/paper-daily.py']='different'
        with self.assertRaisesRegex(ValueError,'HELPER_BINDING_DELTA_CHANGED'):
            m.install(self.daily,self.out)
        self.child.assert_not_called()
        self.assertEqual(self.values['config.json'],self.old)

    def test_existing_attention_blocks_before_switch(self):
        self.state['attention']='REVIEW'
        with self.assertRaisesRegex(ValueError,'SCHEDULER_NOT_IDLE'):
            m.install(self.daily,self.out)
        self.switch.assert_not_called()
        self.assertEqual(self.writes,[])

    def test_timing_unavailable_may_vary_only(self):
        m.match_report(dict(self.saved,runtime_timing={'status':'PARTIAL'}),
                       dict(self.saved,runtime_timing={'status':'UNAVAILABLE'}))
        with self.assertRaisesRegex(ValueError,'STOPPED_REPORT_CHANGED'):
            m.match_report(self.saved,dict(self.saved,account_total_fills=1))
