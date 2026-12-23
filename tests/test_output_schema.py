"""Pinned-schema compatibility and strict output validation at the SDK boundary."""

import json
import subprocess
import sys

import pytest
from agents import AgentOutputSchema, ModelBehaviorError
from test_trader import _decision_payload

from app.domain.models import TradeDecision
from app.execution.output_schema import StrictOutputSchema, StructuredOutputError
from app.options import entry_reasoning
from app.options.judgment import CandidateChoice
from app.options.position_reasoning import PositionPlan

MODELS = [getattr(entry_reasoning, name) for name in (
    'EntryPlan', 'CarryEntryPlan', 'SharedScopeEntryPlan', 'SharedScopeCarryEntryPlan',
    'ScopeShortlistPlan', 'ScopeCarryShortlistPlan', 'MixedEntryPlan', 'MixedShortlistPlan',
)] + [PositionPlan, CandidateChoice, TradeDecision]


@pytest.mark.parametrize('model', MODELS, ids=lambda model: model.__name__)
def test_responses_schema_is_identical_to_pinned_agents_schema(model):
    expected = AgentOutputSchema(model).json_schema()
    assert StrictOutputSchema(model).json_schema() == expected
    # A caller cannot mutate a schema used by another retained request.
    changed = StrictOutputSchema(model).json_schema()
    changed.clear()
    assert StrictOutputSchema(model).json_schema() == expected


@pytest.mark.parametrize('value', ['123.456789123456789', 123.25, None])
def test_strict_parsing_preserves_original_decimal_and_model_validation(value):
    raw = json.dumps(_decision_payload(invalidation_price=value))
    assert StrictOutputSchema(TradeDecision).validate_json(raw) == AgentOutputSchema(TradeDecision).validate_json(raw)


@pytest.mark.parametrize('updates', [
    {'invalidation_price': 'NaN'}, {'invalidation_price': 'Infinity'},
    {'invalidation_price': -1}, {'confidence': '0.5'}, {'confidence': 1.1},
    {'action': 'OPEN_LONG', 'symbol': None, 'invalidation_price': '100'},
    {'thesis': ' '}, {'why_now': 'x' * 301}, {'evidence': ['x'] * 7},
    {'unexpected': 'private-provider-content'},
])
def test_invalid_outputs_remain_rejected_without_disclosing_provider_text(updates):
    raw = json.dumps(_decision_payload(**updates))
    with pytest.raises(ModelBehaviorError):
        AgentOutputSchema(TradeDecision).validate_json(raw)
    with pytest.raises(StructuredOutputError) as caught:
        StrictOutputSchema(TradeDecision).validate_json(raw)
    assert str(caught.value) == 'Invalid structured model output'
    assert caught.value.__context__ is None


def test_model_worker_import_does_not_initialize_agents_runtime():
    child = subprocess.run([sys.executable, '-I', '-c',
        "import sys;import app.options.entry_judgment_worker;"
        "assert not any(k=='agents' or k.startswith('agents.') for k in sys.modules)"],
        capture_output=True, text=True, timeout=20)
    assert child.returncode == 0, child.stderr
