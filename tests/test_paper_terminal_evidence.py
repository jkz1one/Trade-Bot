"""Terminal receipts revalidate real retained databases; fixture image IDs aren't Docker proof."""

import copy
import hashlib
import importlib.util
import json
import sqlite3
from pathlib import Path

import pytest
from test_detached_timings import financial, seed
from test_option_execution import NOW, enter, ledger
from test_timing_journal import generation, runtime

from app.execution import restore, telemetry_store
from app.options import runtime_timing as timing
from app.options.engine import OptionExecution

SPEC = importlib.util.spec_from_file_location(
    'paper_terminal_evidence', Path(__file__).resolve().parents[1] / 'scripts/paper-terminal-evidence.py')
terminal = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(terminal)


@pytest.fixture
def case(tmp_path):
    state = seed(tmp_path)
    telemetry_store.migrate_stopped(state.journal.path, now=NOW)
    with (OptionExecution.open(state.journal.path, state.limits, state.policy, state.venue, now=NOW) as engine,
          timing.root(runtime(engine), 'TICK')):
        pass
    with state.journal.read(verify_restore=True) as db:
        config = json.loads(db.execute('SELECT config_json FROM execution_control').fetchone()[0])
    state.contract = {'run_id': 'synthetic-terminal-test', 'profile': 'entry', 'release': 'a' * 40,
                      'image_id': 'sha256:' + 'b' * 64, 'application_manifest_sha256': 'c' * 64,
                      'configuration_sha256': hashlib.sha256(terminal.canonical(config)).hexdigest(),
                      'workload_sha256': 'd' * 64,
                      'resources': terminal.resources.limits(terminal.resources.PAPER)}
    state.window = {'start': NOW.isoformat(), 'end': NOW.isoformat()}
    state.receipt = tmp_path / 'terminal.json'
    return state


def seal(s):
    s.result = terminal.seal(s.journal.path, s.receipt, contract=s.contract, window=s.window)
    return s.result


def verify(s, **changes):
    options = {'expected_sha256': s.result['receipt_sha256'],
               'expected_contract': s.contract, 'expected_window': s.window}
    options.update(changes)
    return terminal.verify(s.journal.path, s.receipt, **options)


def test_sealed_terminal_rechecks_complete_traces_without_source_mutation(case):
    before, rev = financial(case.journal), generation(case.journal)
    original = {p: p.read_bytes() for p in (case.journal.path,
                restore.authority_path(case.journal.path), telemetry_store.store_path(case.journal.path))}
    assert seal(case)['status'] == 'TERMINAL_TIMING_SEALED'
    result = verify(case)
    assert result['status'] == 'TERMINAL_TIMING_VERIFIED'
    assert not result['qualification_ready'] and not result['execution_authority']
    assert result['timing']['coverage']['cycles']['committed'] == 1
    assert result['timing']['trace_storage'] == {'COALESCED': 1, 'DETACHED': 1}
    assert financial(case.journal) == before and generation(case.journal) == rev
    assert all(p.read_bytes() == data for p, data in original.items())
    with pytest.raises(FileExistsError):
        seal(case)


@pytest.mark.parametrize('phase', ['ENTRY_MODEL_ADMISSION', 'TICK_PACKET_VALIDATION', 'NATIVE_ACCEPT'])
def test_complete_evidence_preserves_handled_subphase_failures_without_qualifying_health(case, phase):
    with sqlite3.connect(telemetry_store.store_path(case.journal.path)) as db:
        row = db.execute('SELECT id,payload_json FROM execution_runtime_timings WHERE id>1').fetchone()
        payload = json.loads(row[1])
        payload['spans'].append({'phase': phase, 'status': 'FAILED', 'elapsed_seconds': .1})
        db.execute('UPDATE execution_runtime_timings SET payload_json=? WHERE id=?', (json.dumps(payload), row[0]))
    seal(case)
    result = verify(case)
    assert result['timing']['by_status'][phase + ':FAILED'] == 1
    assert result['qualification_ready'] is False and result['execution_authority'] is False
    if phase == 'NATIVE_ACCEPT':
        from soak_worker import reject_recorded_failure

        with pytest.raises(AssertionError, match='Native acceptance failure'):
            reject_recorded_failure({'runtime_timing': result['timing']})


@pytest.mark.parametrize('root,subphase', [('FAILED', 'COMPLETE'), ('INTERRUPTED', 'COMPLETE'),
                                         ('COMPLETE', 'INTERRUPTED')])
def test_failed_root_or_interrupted_measurement_never_seals(case, root, subphase):
    with sqlite3.connect(telemetry_store.store_path(case.journal.path)) as db:
        row = db.execute('SELECT id,payload_json FROM execution_runtime_timings WHERE id>1').fetchone()
        payload = json.loads(row[1])
        payload['status'] = root
        payload['spans'].append({'phase': 'TICK_PACKET_VALIDATION', 'status': subphase, 'elapsed_seconds': .1})
        db.execute('UPDATE execution_runtime_timings SET payload_json=? WHERE id=?', (json.dumps(payload), row[0]))
    with pytest.raises(ValueError, match='TIMING_INCOMPLETE'):
        seal(case)
    assert not case.receipt.exists()


@pytest.mark.parametrize('field', ['release', 'image_id', 'workload_sha256',
                                  'application_manifest_sha256', 'configuration_sha256', 'resources'])
def test_receipt_cannot_transfer_to_another_artifact_configuration_or_workload(case, field):
    seal(case)
    expected = copy.deepcopy(case.contract)
    if field == 'resources':
        expected[field] = terminal.resources.limits(terminal.resources.BASELINE)
    else:
        expected[field] = expected[field].replace(expected[field][-1], 'e')
    with pytest.raises(ValueError, match='CONTRACT_OR_WINDOW'):
        verify(case, expected_contract=expected)


def test_window_or_receipt_pin_cannot_be_taken_from_the_receipt_itself(case):
    seal(case)
    with pytest.raises(ValueError, match='PIN_MISMATCH'):
        verify(case, expected_sha256='0' * 64)
    with pytest.raises(ValueError, match='CONTRACT_OR_WINDOW'):
        verify(case, expected_window={'start': NOW.isoformat(), 'end': '2026-10-10T14:00:00+00:00'})
    changed = json.loads(case.receipt.read_text())
    changed['timing']['measured'] = 999
    case.receipt.write_bytes(terminal.canonical(changed))
    with pytest.raises(ValueError, match='PIN_MISMATCH'):
        verify(case)
    # Even a new pin cannot make a fabricated complete result match the databases.
    with pytest.raises(ValueError, match='EVIDENCE_CHANGED'):
        verify(case, expected_sha256=hashlib.sha256(case.receipt.read_bytes()).hexdigest())


@pytest.mark.parametrize('change', ['valid_trace_edit', 'trace_delete', 'writer_drop', 'foreign',
                                   'missing_store', 'journal_edit', 'later_commit'])
def test_retained_proof_is_invalidated_when_any_bound_source_changes(case, change):
    seal(case)
    path = telemetry_store.store_path(case.journal.path)
    if change == 'missing_store':
        path.unlink()
    elif change == 'later_commit':
        with (OptionExecution.open(case.journal.path, case.limits, case.policy, case.venue, now=NOW) as e,
              e.journal.write() as db):
            e.journal.event(db, NOW, 'LATER_OBSERVATION', {})
    else:
        with sqlite3.connect(case.journal.path if change == 'journal_edit' else path) as db:
            commands = {
                'valid_trace_edit': "UPDATE execution_runtime_timings SET payload_json=json_set(payload_json,'$.elapsed_seconds',0.25) WHERE id>1",
                'trace_delete': 'DELETE FROM execution_runtime_timings WHERE id>1',
                'writer_drop': 'UPDATE telemetry_writers SET dropped=1',
                'foreign': "UPDATE telemetry_identity SET telemetry_id='foreign'",
                'journal_edit': "UPDATE execution_control SET halt_reason='changed'",
            }
            db.execute(commands[change])
    with pytest.raises((ValueError, FileNotFoundError)):
        verify(case)


@pytest.mark.parametrize('change', ['running', 'drop', 'failed_write', 'pending', 'no_writer',
                                   'no_cycle_trace', 'unfinished', 'unmatched_slot', 'duplicate_cycle'])
def test_incomplete_evidence_never_gets_a_pin(case, change):
    path = telemetry_store.store_path(case.journal.path)
    if change == 'unmatched_slot':
        with (OptionExecution.open(case.journal.path, case.limits, case.policy, case.venue, now=NOW) as e,
              e.journal.write() as db):
            db.execute("INSERT INTO execution_option_runtime_slots VALUES(8,'fixture','COMPLETE',NULL,?,?)",
                       (NOW.isoformat(), NOW.isoformat()))
    else:
        with sqlite3.connect(path) as db:
            commands = {
                'running': "UPDATE telemetry_writers SET status='RUNNING'",
                'drop': 'UPDATE telemetry_writers SET dropped=1',
                'failed_write': 'UPDATE telemetry_writers SET failures=1',
                'pending': 'UPDATE telemetry_writers SET pending=1',
                'no_writer': 'DELETE FROM telemetry_writers',
                'no_cycle_trace': 'DELETE FROM execution_runtime_timings WHERE id=1',
                'unfinished': "UPDATE execution_runtime_timings SET payload_json=json_set(payload_json,'$.status','RUNNING') WHERE id>1",
                'duplicate_cycle': "UPDATE execution_runtime_timings SET payload_json=json_set(payload_json,'$.kind','CYCLE','$.slot',7) WHERE id>1",
            }
            if change == 'no_cycle_trace':
                db.execute('DROP TRIGGER archive_no_delete')
            db.execute(commands[change])
    with pytest.raises(ValueError):
        seal(case)
    assert not case.receipt.exists()


def test_active_owner_and_too_short_deadline_cannot_seal(case):
    with (OptionExecution.open(case.journal.path, case.limits, case.policy, case.venue, now=NOW),
          pytest.raises(BlockingIOError)):
        seal(case)
    with pytest.raises((TimeoutError, sqlite3.OperationalError)):
        terminal.seal(case.journal.path, case.receipt, contract=case.contract,
                      window=case.window, timeout_seconds=1e-9)
    assert not case.receipt.exists()


def test_read_transactions_prevent_diagnostic_commits_during_hashing(case, monkeypatch):
    original = terminal.file_digest
    attempted = []
    def checked(path, deadline):
        if not attempted:
            with sqlite3.connect(telemetry_store.store_path(case.journal.path), timeout=0) as writer:
                writer.execute("UPDATE telemetry_writers SET status='RUNNING'")
                with pytest.raises(sqlite3.OperationalError, match='locked'):
                    writer.commit()
                writer.rollback()
            attempted.append(True)
        return original(path, deadline)
    monkeypatch.setattr(terminal, 'file_digest', checked)
    seal(case)
    assert attempted and verify(case)['status'] == 'TERMINAL_TIMING_VERIFIED'


@pytest.mark.parametrize('change', ['truncated', 'duplicate_key', 'symlink'])
def test_malformed_or_redirected_receipt_cannot_verify(case, change):
    seal(case)
    if change == 'truncated':
        case.receipt.write_bytes(case.receipt.read_bytes()[:80])
    elif change == 'duplicate_key':
        raw = case.receipt.read_bytes()
        case.receipt.write_bytes(b'{"version":"other",' + raw[1:])
    else:
        retained = case.receipt.with_suffix('.retained')
        case.receipt.rename(retained)
        case.receipt.symlink_to(retained)
    pin = hashlib.sha256(case.receipt.read_bytes()).hexdigest()
    with pytest.raises((ValueError, OSError)):
        verify(case, expected_sha256=pin)


def test_diagnostics_certificate_does_not_claim_flat_accounting_or_trading_qualification(case):
    with (OptionExecution.open(case.journal.path, case.limits, case.policy, case.venue, now=NOW) as e,
          timing.root(runtime(e), 'TICK')):
        enter(e, case.venue, case.data)
        assert ledger(e).position is not None
    seal(case)
    result = verify(case)
    assert result['status'] == 'TERMINAL_TIMING_VERIFIED'
    assert not result['qualification_ready']
    assert 'final_accounting' not in result
    assert financial(case.journal)['execution_orders']


def test_receipt_write_failure_keeps_original_account_and_creates_no_accepted_proof(case, monkeypatch):
    before, rev = financial(case.journal), generation(case.journal)
    monkeypatch.setattr(terminal.os, 'fsync', lambda fd: (_ for _ in ()).throw(OSError('disk full')))
    with pytest.raises(OSError, match='disk full'):
        seal(case)
    assert financial(case.journal) == before and generation(case.journal) == rev
    assert not hasattr(case, 'result')  # No pin was issued, even if bytes reached disk.
