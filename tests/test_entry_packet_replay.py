"""Cold entry replay retains fresh nested validation and exact original identities."""

import asyncio
from decimal import Decimal, localcontext

import pytest
from test_mixed_entry import owner
from test_mixed_selection import stock_frame

from app.mixed.models import CostRecord
from app.options import entry_judgment
from app.options.engine import fingerprint
from app.options.entry_reasoning import EntryPacket


@pytest.fixture
def original_request(tmp_path, monkeypatch):
    with owner(tmp_path, monkeypatch, mode="HOLD", portfolio=True) as (c, venue, _, state):
        outcome = asyncio.run(c.cycle(stock_frame()))
        assert outcome['entries'][0]['reason'] == 'ENTRY_MODEL_HOLD_OR_REJECTED'
        assert venue.submit_count == 0
        return state['request']


def test_json_and_python_replay_keep_identical_packet_and_wire_hashes(original_request):
    request = original_request
    packet = request.packet
    with localcontext() as context:
        context.prec = 3
        python = EntryPacket.model_validate(packet.model_dump())
        wire = EntryPacket.model_validate_json(packet.model_dump_json())
    assert python == wire == packet
    assert fingerprint(wire) == fingerprint(packet)
    content = entry_judgment.request_content(request)
    replay = entry_judgment.EntryRequest.model_validate_json(request.model_dump_json())
    assert entry_judgment._request_content(replay, fingerprint(replay.packet)) == content
    assert fingerprint(entry_judgment.request_content(replay)) == fingerprint(content)


@pytest.mark.parametrize('form', ['instance', 'nested_instances', 'json'])
@pytest.mark.parametrize('damage', ['money_type', 'policy', 'clock', 'admission', 'account'])
def test_replay_rejects_unchecked_nested_history_and_candidate_changes(original_request, form, damage):
    packet = original_request.packet
    history = packet.portfolio_history
    if damage == 'money_type':
        cost = CostRecord(cost_id='bad-cost', kind='DATA', occurred_at=packet.as_of,
                          amount='0.01', evidence_hash='a' * 64)
        cost = cost.model_copy(update={'amount': .01})
        history = history.model_copy(update={'costs': (cost,)})
    elif damage == 'policy':
        history = history.model_copy(update={'policy': history.policy.model_copy(update={'max_plays': 999})})
    elif damage == 'clock':
        history = history.model_copy(update={'captured_at': history.captured_at.replace(tzinfo=None)})
    elif damage == 'admission':
        option = packet.opportunities[0]
        option = option.model_copy(update={'candidate': option.candidate.model_copy(update={
            'admission': option.candidate.admission.model_copy(update={'quantity': 999})})})
        packet = packet.model_copy(update={'opportunities': (option,)})
    else:
        packet = packet.model_copy(update={'account': packet.account.model_copy(update={'cash': Decimal(999999)})})
    packet = packet.model_copy(update={'portfolio_history': history})
    with pytest.raises((ValueError, TypeError)):
        if form == 'json':
            EntryPacket.model_validate_json(packet.model_dump_json(warnings=False))
        else:
            value = packet if form == 'instance' else {
                **packet.model_dump(warnings=False), 'portfolio_history': history,
                'opportunities': packet.opportunities, 'account': packet.account,
            }
            EntryPacket.model_validate(value)
    # A failed validation cannot seed a proof for the next call.
    assert EntryPacket.model_validate_json(original_request.packet.model_dump_json()) == original_request.packet
