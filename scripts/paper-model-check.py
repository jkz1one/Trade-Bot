#!/usr/bin/env python3
"""Authenticate the enrolled model's metadata endpoint; never generate tokens."""

import argparse
import json
import re
from datetime import UTC, datetime
from pathlib import Path

ENDPOINT = 'https://api.openai.com/v1'


def probe(config, key_file, expected_host_key, *, client_factory=None, clock_source=None):
    from openai import OpenAI

    from app.execution.runtime import model_key
    from app.mixed.host_bundle import verify
    from app.options.runtime_cli import load

    clock_source = clock_source or (lambda: datetime.now(UTC))
    started = clock_source()
    result = {'version': 'paper-model-metadata-v1', 'status': 'MODEL_METADATA_UNAVAILABLE',
              'authentication': 'UNVERIFIED', 'structured_response_capability': 'UNVERIFIED',
              'endpoint': ENDPOINT, 'operation': 'GET_MODEL_METADATA', 'metadata_requests': 0,
              'model_calls': 0, 'generated_tokens': 0, 'orders_submitted': 0,
              'owner_modified': False, 'live_enabled': False, 'trading_ready': False,
              'started_at': started.isoformat()}
    try:
        config = Path(config)
        manifest = verify(config, clock_source=clock_source)
        settings = load(config / 'runtime.json')
        if (settings.key_file != '/run/secrets/model' or settings.execution.cost_policy is None
                or settings.judgment_limits is None
                or manifest['binding']['secret_files'].get('model') != expected_host_key):
            raise ValueError('ENROLLED_MODEL_AND_STAGED_KEY_REQUIRED')
        model = settings.execution.cost_policy.model
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}', model):
            raise ValueError('EXACT_ENROLLED_MODEL_ID_REQUIRED')
        result.update(model=model, settings_sha256=manifest['binding']['settings_sha256'],
                      configuration_review_sha256=manifest['review_sha256'])
        timeout = min(20, settings.judgment_limits.request_timeout_seconds)
        result['request_timeout_seconds'] = timeout
        # Match the native judgment worker's pinned origin and no-retry policy.
        # The installed SDK implements this as GET /models/{model}; there is no
        # responses/generation, token count, owner, budget or journal operation.
        with (client_factory or OpenAI)(api_key=model_key(key_file), base_url=ENDPOINT,
                                       timeout=timeout, max_retries=0) as client:
            result['metadata_requests'] = 1
            metadata = client.models.retrieve(model, timeout=timeout)
            if getattr(metadata, 'id', None) != model:
                raise ValueError('MODEL_METADATA_IDENTITY_MISMATCH')
        result.update(status='MODEL_METADATA_AUTHENTICATED', authentication='METADATA_AUTHENTICATED')
    except Exception as exc:  # noqa: BLE001 -- No provider body, header, message or key is emitted.
        result['error_class'] = type(exc).__name__
        status = getattr(exc, 'status_code', None)
        if type(status) is int and 100 <= status <= 599:
            result['http_status'] = status
        result['reason'] = 'MODEL_METADATA_CHECK_REJECTED'
    result['checked_at'] = clock_source().isoformat()
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('config', 'key-file', 'expected-host-key'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args(argv)
    result = probe(args.config, args.key_file, args.expected_host_key)
    print(json.dumps(result, sort_keys=True))
    return 0 if result['status'] == 'MODEL_METADATA_AUTHENTICATED' else 1


if __name__ == '__main__':
    raise SystemExit(main())
