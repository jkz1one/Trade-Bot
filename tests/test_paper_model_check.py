"""Native frozen model enrollment and metadata-only SDK doubles, no API calls."""

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_robinhood_read_mapping import AT
from test_robinhood_read_mapping import schemas as schemas  # noqa: PLC0414

from app.mixed import host_bundle
from app.mixed.simulation_profile import configuration

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('paper_model_check', ROOT / 'scripts/paper-model-check.py')
check = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check)


@pytest.fixture
def enrollment(tmp_path, schemas):
    tmp_path.chmod(0o700)
    settings, policy = configuration()
    paths = [tmp_path / n for n in ('runtime-original.json', 'policy-original.json', 'schemas-original.json')]
    for path, value in zip(paths, (settings, policy, schemas), strict=True):
        path.write_text(value.model_dump_json())
        path.chmod(0o600)
    review = host_bundle.prepared(*paths, clock_source=lambda: AT)[0]
    config = tmp_path / 'config'
    host_bundle.create(config, *paths, expected_review=review['review_sha256'], clock_source=lambda: AT)
    key = tmp_path / 'model_key'
    key.write_text('private-test-model-key')
    key.chmod(0o600)
    return config, key, settings.key_file, settings.execution.cost_policy.model


def client_double(model, calls, failure=None):
    class Client:
        def __init__(self, **kwargs):
            calls.append(('client', kwargs))
            self.models = SimpleNamespace(retrieve=self.retrieve)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            calls.append(('closed',))

        def retrieve(self, requested, **kwargs):
            calls.append(('retrieve', requested, kwargs))
            if failure:
                raise failure
            return SimpleNamespace(id=model)

    return Client


def test_metadata_uses_exact_enrolled_model_with_no_generation_or_retry(enrollment):
    config, key, expected, model = enrollment
    before = {p: p.read_bytes() for p in config.iterdir()}
    calls = []
    result = check.probe(config, key, expected, client_factory=client_double(model, calls), clock_source=lambda: AT)
    assert result['status'] == 'MODEL_METADATA_AUTHENTICATED'
    assert result['model'] == model and result['authentication'] == 'METADATA_AUTHENTICATED'
    assert result['structured_response_capability'] == 'UNVERIFIED'
    assert result['metadata_requests'] == 1 and result['model_calls'] == result['generated_tokens'] == 0
    assert result['owner_modified'] is result['live_enabled'] is result['trading_ready'] is False
    assert calls[0][1]['max_retries'] == 0 and calls[0][1]['base_url'] == 'https://api.openai.com/v1'
    assert calls[0][1]['timeout'] <= 20
    assert calls[1] == ('retrieve', model, {'timeout': calls[0][1]['timeout']})
    assert calls[-1] == ('closed',)
    assert 'private-test-model-key' not in json.dumps(result)
    assert {p: p.read_bytes() for p in before} == before


@pytest.mark.parametrize('damage', ['wrong_host_key', 'changed_settings', 'missing_key', 'public_key'])
def test_invalid_enrollment_or_credential_never_calls_sdk(enrollment, damage):
    config, key, expected, model = enrollment
    if damage == 'wrong_host_key':
        expected = '/another/key'
    elif damage == 'changed_settings':
        path = config / 'runtime.json'
        value = json.loads(path.read_text())
        value['execution']['cost_policy']['model'] = 'another-model'
        path.write_text(json.dumps(value))
    elif damage == 'missing_key':
        key.unlink()
    else:
        key.chmod(0o644)
    calls = []
    result = check.probe(config, key, expected, client_factory=client_double(model, calls), clock_source=lambda: AT)
    assert result['status'] == 'MODEL_METADATA_UNAVAILABLE' and result['metadata_requests'] == 0
    assert calls == []


@pytest.mark.parametrize('status', [401, 403, 429, 500])
def test_provider_failure_keeps_only_class_status_and_no_retry(enrollment, status):
    config, key, expected, model = enrollment
    class Rejected(Exception):
        status_code = status
        def __init__(self, message):
            super().__init__(message)
            self.body = {'secret': 'private-provider-body'}
    calls = []
    result = check.probe(config, key, expected,
        client_factory=client_double(model, calls, Rejected('private-provider-body')),
        clock_source=lambda: AT)
    assert result['status'] == 'MODEL_METADATA_UNAVAILABLE' and result['metadata_requests'] == 1
    assert result['http_status'] == status and result['error_class'] == 'Rejected'
    assert len([c for c in calls if c[0] == 'retrieve']) == 1
    assert 'private' not in json.dumps(result)


def test_wrong_returned_model_does_not_authenticate_enrolled_identity(enrollment):
    config, key, expected, _ = enrollment
    result = check.probe(config, key, expected, client_factory=client_double('wrong-model', []), clock_source=lambda: AT)
    assert result['status'] == 'MODEL_METADATA_UNAVAILABLE' and result['authentication'] == 'UNVERIFIED'
