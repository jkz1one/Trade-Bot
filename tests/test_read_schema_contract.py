"""Description edits preserve wire validation and complete original evidence."""
import asyncio
import copy
import json
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_robinhood_read_mapping import schemas as schemas  # noqa: PLC0414

from app.options.read_gateway import ReadSchemas, same_schema_contract, schema_digest


@pytest.fixture
def description_schemas():
    return ReadSchemas.model_validate_json((Path(__file__).parent / 'fixtures' /
        'robinhood_read_schemas_20261104.json').read_text())


def apply_delta(base, filename):
    delta = json.loads((Path(__file__).parent / 'fixtures' / filename).read_text())
    value = base.model_dump()
    assert value['sha256'] == delta['base_sha256']
    for change in delta['changes']:
        node = value['tools']
        for key in change['path'][:-1]:
            node = node[key]
        node[change['path'][-1]] = change['value']
    value['sha256'] = schema_digest(value['tools'])
    assert value['sha256'] == delta['observed_sha256']
    return ReadSchemas.model_validate(value)


@pytest.fixture
def interval_description_schemas(description_schemas):
    return apply_delta(description_schemas, 'robinhood_read_schema_delta_20261112.json')


@pytest.fixture
def date_and_chain_schemas(interval_description_schemas):
    return apply_delta(interval_description_schemas, 'robinhood_read_schema_delta_20261114.json')


@pytest.fixture
def bar_limit_schemas(date_and_chain_schemas):
    return apply_delta(date_and_chain_schemas, 'robinhood_read_schema_delta_20261117.json')


@pytest.fixture
def future_description_schemas(bar_limit_schemas):
    value = bar_limit_schemas.model_dump()
    value['tools']['get_option_quotes']['description'] += ' Further documentation clarification.'
    value['tools']['get_equity_quotes']['inputSchema']['description'] = 'Quote request documentation.'
    value['sha256'] = schema_digest(value['tools'])
    return ReadSchemas.model_validate(value)


@pytest.fixture
def notice_schemas(bar_limit_schemas):
    value = bar_limit_schemas.model_dump()
    data = value['tools']['get_equity_historicals']['outputSchema']['properties']['data']
    data['properties']['notice'] = {'description': 'Why results is empty when no complete bar falls in the range. Absent otherwise.', 'type': 'string'}
    value['sha256'] = schema_digest(value['tools'])
    assert value['sha256'] == '26f5fd99c50998f9633917b6b0348bf23c5385b1975315cb4aec658f22702899'
    return ReadSchemas.model_validate(value)


@pytest.fixture
def quote_symbol_schemas(notice_schemas):
    # Reconstruct the observed wire contract, not missing description text.
    # Its structural digest matches the operator's failed December 3 capture.
    from app.options.read_gateway import schema_contract_digest
    value = notice_schemas.model_dump()
    row = value['tools']['get_equity_quotes']['outputSchema']['properties']['data']['properties']['results']['items']
    row['properties']['symbol'] = {'description': 'Ticker symbol of this entry, the same as quote.symbol.', 'type': 'string'}
    row['required'] = ['symbol', 'quote']
    value['sha256'] = schema_digest(value['tools'])
    assert value['sha256'] == '096a87e7b1b510032065b35a039fbf7bf102495c54122cd53f38b4822f020500'
    assert schema_contract_digest(value['tools']) == 'e4a6e019cf8379b944bc26068f5a831b8a977c90a175c6640c76fa692d676895'
    return ReadSchemas.model_validate(value)


@pytest.fixture
def quote_not_found_schemas(quote_symbol_schemas):
    # Use the reviewed history field to reconstruct the December 21 structure.
    # Descriptions in this fixture are synthetic, not a raw provider receipt.
    from app.options.read_gateway import schema_contract_digest
    value = quote_symbol_schemas.model_dump()
    tools = value['tools']
    quotes = tools['get_equity_quotes']['outputSchema']['properties']['data']
    history = tools['get_equity_historicals']['outputSchema']['properties']['data']
    quotes['properties']['not_found'] = copy.deepcopy(history['properties']['not_found'])
    value['sha256'] = schema_digest(tools)
    assert schema_contract_digest(tools) == '14fcc6a7745ee3920709df5ad5f48d539ff4c47b4ccc54f2dcff503b7898524e'
    return ReadSchemas.model_validate(value)


def equity_row(schemas, quote):
    row = {'quote': quote}
    shape = schemas.tools['get_equity_quotes']['outputSchema']['properties']['data']['properties']['results']['items']
    if 'symbol' in shape['properties']:
        row['symbol'] = quote['symbol']
    return row


REVISIONS = ['schemas' , 'description_schemas', 'interval_description_schemas', 'date_and_chain_schemas',
             'bar_limit_schemas', 'future_description_schemas', 'notice_schemas', 'quote_symbol_schemas',
             'quote_not_found_schemas']


@pytest.fixture(params=REVISIONS[1:])
def compatible_schemas(request):
    return request.getfixturevalue(request.param)


@pytest.mark.parametrize('left', REVISIONS)
@pytest.mark.parametrize('right', REVISIONS)
def test_reviewed_revision_pairs_preserve_original_metadata(request, left, right):
    from app.options.read_mapping import reviewed_schemas
    a, b = request.getfixturevalue(left), request.getfixturevalue(right)
    before = a.model_dump_json(), b.model_dump_json()
    assert reviewed_schemas(a) == a and reviewed_schemas(b) == b
    assert same_schema_contract(a, b)
    assert (a.model_dump_json(), b.model_dump_json()) == before


def test_interval_revision_changes_only_two_parameter_descriptions(
        description_schemas, interval_description_schemas):
    old = description_schemas.model_dump()['tools']
    new = interval_description_schemas.model_dump()['tools']
    for name in ('get_equity_historicals', 'get_option_historicals'):
        node = old[name]['inputSchema']['properties']['interval']
        node['description'] += " There is no '15minute' bar. For 15-minute bars, request '5minute' and combine every three bars."
    assert old == new


def test_discovery_time_is_retained_but_not_part_of_contract_identity(schemas):
    before = schemas.model_dump_json()
    later = schemas.model_copy(update={'captured_at': schemas.captured_at + timedelta(days=30)})
    original_later = later.model_dump_json()
    assert later != schemas
    assert same_schema_contract(later, schemas)
    assert schemas.model_dump_json() == before
    assert later.model_dump_json() == original_later


def test_changed_schema_with_valid_new_digest_still_rejected(schemas):
    value = schemas.model_dump()
    tool = next(iter(value['tools']))
    value['tools'][tool]['inputSchema']['additionalProperties'] = True
    value['sha256'] = schema_digest(value['tools'])
    changed = ReadSchemas.model_validate(value)
    assert not same_schema_contract(changed, schemas)


def test_missing_schema_or_tampered_digest_never_matches(schemas):
    assert not same_schema_contract(None, schemas)
    assert not same_schema_contract(schemas, None)
    with pytest.raises(ValueError):
        same_schema_contract(schemas.model_copy(update={'sha256': '0' * 64}), schemas)


def test_supplied_revision_changes_exactly_one_top_level_description(schemas, description_schemas):
    from app.options.read_mapping import reviewed_schemas
    old, new = schemas.model_dump(), description_schemas.model_dump()
    expected = copy.deepcopy(old['tools'])
    before = expected['get_equity_historicals']['description']
    after = new['tools']['get_equity_historicals']['description']
    assert after.startswith(before + '\n- Only completed bars are returned.')
    expected['get_equity_historicals']['description'] = after
    assert expected == new['tools']
    assert schemas.sha256 != description_schemas.sha256
    assert same_schema_contract(schemas, description_schemas)
    assert same_schema_contract(description_schemas, schemas)
    assert reviewed_schemas(description_schemas) == description_schemas
    assert schemas.model_dump() == old and description_schemas.model_dump() == new


@pytest.mark.parametrize('damage', ['input', 'output', 'annotation', 'name', 'required', 'argument_type',
                                    'description_property', 'invalid_description', 'enum', 'default'])
def test_unreviewed_metadata_cannot_use_description_exception(schemas, compatible_schemas, damage):
    from app.options.read_gateway import CapturePlan, OptionReadGateway, ReadSample
    from app.options.read_mapping import reviewed_schemas
    value = compatible_schemas.model_dump()
    tool = value['tools']['get_equity_historicals']
    if damage in {'input', 'output'}:
        tool[damage + 'Schema']['additionalProperties'] = True
    elif damage == 'annotation':
        tool['annotations']['readOnlyHint'] = False
    elif damage == 'required':
        tool['inputSchema']['required'] = []
    elif damage == 'argument_type':
        tool['inputSchema']['properties']['interval']['type'] = 'integer'
    elif damage == 'description_property':
        tool['inputSchema']['properties']['description'] = {'type': 'string'}
    elif damage == 'invalid_description':
        tool['inputSchema']['description'] = {'private': 'malformed metadata'}
    elif damage in {'enum', 'default'}:
        tool['inputSchema']['properties']['interval'][damage] = ['minute'] if damage == 'enum' else 'minute'
    else:
        tool[damage] += ' unreviewed'
    value['sha256'] = schema_digest(value['tools'])
    current = ReadSchemas.model_validate(value)
    assert not same_schema_contract(current, schemas)
    assert not same_schema_contract(current, compatible_schemas)
    with pytest.raises(ValueError, match='Unreviewed'):
        reviewed_schemas(current)
    gateway = OptionReadGateway(None)
    gateway.schemas = current
    call = ReadSample(label='book', tool='get_equity_quotes', arguments={'symbols': ['SPY']})
    with pytest.raises(ValueError, match='schemas changed'):
        gateway.validate_plan(CapturePlan(purpose='SCHEMA_MAPPING_EVIDENCE', symbols=('SPY',),
                                         calls=(call,)), schemas)


@pytest.mark.parametrize('path', [
    ('get_equity_historicals',),
    ('get_equity_historicals', 'inputSchema'),
    ('get_equity_historicals', 'inputSchema', 'properties', 'interval'),
    ('get_option_chains', 'outputSchema', 'properties', 'guide'),
])
@pytest.mark.parametrize('description', ['A later provider documentation edit.', None])
def test_unseen_description_edits_require_no_new_metadata_allowlist(schemas, path, description):
    from app.options.read_gateway import REVIEWED_SCHEMA_DIGESTS
    from app.options.read_mapping import reviewed_schemas
    value = schemas.model_dump()
    node = value['tools']
    for key in path:
        node = node[key]
    if description is None:
        node.pop('description', None)
    else:
        node['description'] = description
    value['sha256'] = schema_digest(value['tools'])
    current = ReadSchemas.model_validate(value)
    before = current.model_dump_json()
    assert current.sha256 not in REVIEWED_SCHEMA_DIGESTS or current.sha256 == schemas.sha256
    assert same_schema_contract(schemas, current)
    assert same_schema_contract(current, schemas)
    assert reviewed_schemas(current) == current
    assert current.model_dump_json() == before


def test_contract_digest_preserves_properties_literals_and_unknown_keywords():
    from app.options.read_gateway import schema_contract_digest
    tools = {'read': {'description': 'Tool documentation', 'annotations': {'readOnlyHint': True},
        'inputSchema': {'type': 'object', 'description': 'Input documentation',
            'properties': {'description': {'type': 'string', 'description': 'Field documentation'}},
            'default': {'description': 'literal'}, 'const': {'description': 'constant'},
            'vendor': {'description': 'unknown keyword'},
            '$defs': {'description': {'type': 'string', 'description': 'Definition documentation'}},
            'anyOf': [{'description': 'Branch documentation', 'required': ['description']}]}}}
    before = copy.deepcopy(tools)
    digest = schema_contract_digest(tools)
    for field in ('default', 'const', 'vendor', 'properties', '$defs'):
        changed = copy.deepcopy(tools)
        changed['read']['inputSchema'][field]['description'] = 'different'
        assert schema_contract_digest(changed) != digest
    changed = copy.deepcopy(tools)
    changed['read']['inputSchema']['anyOf'][0]['description'] = 'Updated branch documentation'
    changed['read']['inputSchema']['properties']['description']['description'] = 'Updated field documentation'
    changed['read']['inputSchema']['$defs']['description']['description'] = 'Updated definition documentation'
    assert schema_contract_digest(changed) == digest
    assert tools == before


@pytest.mark.anyio
@pytest.mark.parametrize('invalid_output', [False, True])
async def test_native_worker_and_parent_accept_reviewed_revision_only(
        tmp_path, schemas, compatible_schemas, monkeypatch, invalid_output):
    from test_option_read_capture import oauth
    from test_robinhood_read_mapping import envelope, equity

    from app.options import read_capture, read_worker
    from app.options.read_gateway import CapturePlan, ReadSample
    seen = []
    class Client:
        async def list_tools(self):
            return list(compatible_schemas.tools.values())
        async def call_tool(self, name, arguments):
            seen.append((name, arguments))
            raw = equity('SPY')
            if invalid_output:
                raw['bid_price'] = {'not': 'a price'}
            return envelope([equity_row(compatible_schemas, raw)])
    @asynccontextmanager
    async def client():
        yield Client()
    monkeypatch.setattr(read_worker, 'connection', lambda _: SimpleNamespace(client=client))
    monkeypatch.setattr(read_capture, '_read', read_worker.collect)
    policy = read_capture.CapturePolicy(oauth_file=str(oauth(tmp_path)), timeout_seconds=5)
    call = ReadSample(label='book', tool='get_equity_quotes', arguments={'symbols': ['SPY']})
    plan = CapturePlan(purpose='SCHEMA_MAPPING_EVIDENCE', symbols=('SPY',), calls=(call,))
    result = await read_capture.collect(policy, schemas=schemas, plan=plan)
    assert result.status == ('FAILED' if invalid_output else 'COMPLETE')
    assert result.schemas.sha256 == compatible_schemas.sha256
    assert result.plan == plan and len(seen) == 1
    assert result.observations[0]['completed'] is not invalid_output
    assert not result.execution_authority and not result.normalized_data_verified


def test_collector_keeps_enrollment_and_raw_new_digest_across_restart(tmp_path, schemas, compatible_schemas):
    from test_portfolio_feed import policy, reader
    from test_robinhood_read_mapping import AT, instrument

    from app.mixed.continuous_feed import ContinuousFeed
    from app.options.runtime import read_packet
    p = policy()
    path = tmp_path / 'feed'
    seen = []
    for n in range(2):
        at = AT + timedelta(seconds=n * p.poll_seconds)
        base = reader(at, seen, source_shift=n * p.poll_seconds)
        async def capture(cp, _base=base, _at=at, **kwargs):
            result = await _base(cp, **kwargs)
            # Synthetic advancing provider clock, retained verbatim by delivery.
            for row in result.observations:
                if row['tool'] == 'get_option_quotes':
                    row['raw']['structuredContent']['data']['results'][0]['quote']['updated_at'] = _at.isoformat()
                elif row['tool'] == 'get_equity_quotes':
                    data = row['raw']['structuredContent']['data']
                    data['results'] = [equity_row(compatible_schemas, item['quote']) for item in data['results']]
            return result.model_copy(update={'schemas': compatible_schemas})
        feed = ContinuousFeed(path, p, schemas, create=n == 0)
        try:
            before = feed.db.execute('SELECT sql FROM sqlite_master ORDER BY name').fetchall()
            result = asyncio.run(feed.tick(now=at, held=(p.stocks[0], instrument()), reader=capture))
            assert result['status'] == 'DELIVERED', result
            raw = json.loads(feed.db.execute('SELECT raw_json FROM attempts WHERE sequence=?',
                                            (result['sequence'],)).fetchone()[0])
            assert raw['schemas']['sha256'] == compatible_schemas.sha256
            assert feed.schemas == schemas and feed.policy == p
            assert before == feed.db.execute('SELECT sql FROM sqlite_master ORDER BY name').fetchall()
        finally:
            feed.close()
        packet = read_packet(path / 'feed.json')
        assert packet.frame.held_quotes[0].source_at == at
        assert packet.recorded_at == at + timedelta(seconds=2)
        assert packet.frame.underlyings[0].source_at == at
    assert [p.calls[0].tool for p in seen] == ['get_equity_quotes'] * 2


@pytest.mark.parametrize('mode', ['absent', 'present', 'empty', 'malformed'])
def test_optional_notice_preserves_history_validation_and_original_receipt(notice_schemas, mode):
    from test_robinhood_read_mapping import history, AT
    from app.options.read_mapping import equity_history
    from jsonschema.exceptions import ValidationError
    call, raw = history()
    data = raw['structuredContent']['data']
    if mode != 'absent':
        data['notice'] = 'No complete bars' if mode != 'malformed' else {'unexpected': True}
    if mode == 'empty':
        data['results'] = []
    original = copy.deepcopy(raw)
    if mode in {'empty', 'malformed'}:
        with pytest.raises((ValueError, ValidationError)):
            equity_history(notice_schemas, call, raw, received_at=AT + timedelta(minutes=27))
    else:
        result, = equity_history(notice_schemas, call, raw, received_at=AT + timedelta(minutes=27))
        assert len(result.bars) == 5 and result.complete
    assert raw == original


@pytest.mark.parametrize('damage', ['required', 'existing_type', 'constraint', 'nested', 'input', 'permission', 'reference'])
def test_additive_output_policy_does_not_hide_other_contract_changes(schemas, notice_schemas, damage):
    from app.options.read_mapping import reviewed_schemas
    value = notice_schemas.model_dump()
    tool = value['tools']['get_equity_historicals']
    data = tool['outputSchema']['properties']['data']
    if damage == 'required':
        data['required'].append('notice')
    elif damage == 'existing_type':
        data['properties']['results'] = {'type': 'string'}
    elif damage == 'constraint':
        data['maxProperties'] = 1
    elif damage == 'nested':
        data['properties']['notice'] = {'type': 'object', 'properties': {'price': {'type': 'string'}}}
    elif damage == 'input':
        tool['inputSchema']['required'].append('notice')
    elif damage == 'permission':
        tool['annotations']['readOnlyHint'] = False
    else:
        data['properties']['notice'] = {'$ref': 'https://invalid.example/schema'}
    value['sha256'] = schema_digest(value['tools'])
    changed = ReadSchemas.model_validate(value)
    assert not same_schema_contract(schemas, changed)
    with pytest.raises(ValueError, match='Unreviewed'):
        reviewed_schemas(changed)


def test_unseen_optional_scalar_metadata_is_compatible_without_hash_enrollment(schemas):
    from app.options.read_gateway import schema_contract_changes
    value = schemas.model_dump()
    value['tools']['get_option_quotes']['outputSchema']['properties']['data']['properties']['future_info'] = {'type': 'boolean'}
    value['sha256'] = schema_digest(value['tools'])
    changed = ReadSchemas.model_validate(value)
    assert same_schema_contract(schemas, changed)
    assert schema_contract_changes(changed.tools) == {'compatible': True, 'limit_reached': False,
        'changes': [{'path': ['get_option_quotes', 'outputSchema', 'properties', 'data', 'properties', 'future_info'], 'change': 'ADDED'}]}


@pytest.mark.parametrize('damage', ['nullable', 'optional', 'quote_optional', 'duplicate_required',
                                  'constraint', 'reference', 'nested_symbol', 'extra_field', 'input', 'permission'])
def test_equity_symbol_revision_is_not_a_general_required_field_exception(schemas, quote_symbol_schemas, damage):
    from app.options.read_mapping import reviewed_schemas
    value = quote_symbol_schemas.model_dump()
    tool = value['tools']['get_equity_quotes']
    row = tool['outputSchema']['properties']['data']['properties']['results']['items']
    if damage == 'nullable':
        row['properties']['symbol']['type'] = ['string', 'null']
    elif damage == 'optional':
        row['required'] = ['quote']
    elif damage == 'quote_optional':
        row['required'] = ['symbol']
    elif damage == 'duplicate_required':
        row['required'].append('symbol')
    elif damage == 'constraint':
        row['properties']['symbol']['pattern'] = 'SPY'
    elif damage == 'reference':
        row['properties']['symbol'] = {'$ref': 'https://invalid.example/schema'}
    elif damage == 'nested_symbol':
        row['properties']['quote']['required'].remove('symbol')
    elif damage == 'extra_field':
        row['properties']['ticker'] = {'type': 'string'}
    elif damage == 'input':
        tool['inputSchema']['required'].append('new_argument')
    else:
        tool['annotations']['readOnlyHint'] = False
    value['sha256'] = schema_digest(value['tools'])
    changed = ReadSchemas.model_validate(value)
    assert not same_schema_contract(schemas, changed)
    with pytest.raises(ValueError, match='Unreviewed'):
        reviewed_schemas(changed)


@pytest.mark.parametrize('problem', [None, 'mismatch', 'missing_symbol', 'null_symbol', 'missing_quote',
                                   'null_quote', 'null_row', 'duplicate', 'unrequested'])
def test_equity_result_symbol_preserves_mapping_and_rejects_ambiguous_subjects(schemas, quote_symbol_schemas, problem):
    from jsonschema.exceptions import ValidationError
    from test_robinhood_read_mapping import AT, call, envelope, equity

    from app.options.read_mapping import equity_quotes
    request = call('get_equity_quotes', symbols=['SPY', 'QQQ'])
    old = envelope([{'quote': equity('QQQ')}, {'quote': equity('SPY')}])
    new = envelope([equity_row(quote_symbol_schemas, equity('QQQ')),
                    equity_row(quote_symbol_schemas, equity('SPY'))])
    rows = new['structuredContent']['data']['results']
    if problem == 'mismatch':
        rows[0]['symbol'] = 'SPY'
    elif problem == 'missing_symbol':
        del rows[0]['symbol']
    elif problem == 'null_symbol':
        rows[0]['symbol'] = None
    elif problem == 'missing_quote':
        del rows[0]['quote']
    elif problem == 'null_quote':
        rows[0]['quote'] = None
    elif problem == 'null_row':
        rows[0] = None
    elif problem == 'duplicate':
        rows[0] = copy.deepcopy(rows[1])
    elif problem == 'unrequested':
        rows[0] = equity_row(quote_symbol_schemas, equity('IWM'))
    before = copy.deepcopy(new)
    at = AT + timedelta(seconds=2)
    if problem:
        with pytest.raises((ValueError, ValidationError)):
            equity_quotes(quote_symbol_schemas, request, new, received_at=at)
    else:
        expected = equity_quotes(schemas, request, old, received_at=at)
        actual = equity_quotes(quote_symbol_schemas, request, new, received_at=at)
        assert actual == expected
        assert [q.symbol for q in actual] == ['SPY', 'QQQ']
    assert new == before


@pytest.mark.parametrize('damage', ['required', 'scalar', 'item_type', 'constraint', 'renamed', 'other_tool'])
def test_not_found_exception_is_local_and_exact(schemas, quote_not_found_schemas, damage):
    value = quote_not_found_schemas.model_dump()
    tools = value['tools']
    data = tools['get_equity_quotes']['outputSchema']['properties']['data']
    field = data['properties']['not_found']
    if damage == 'required':
        data['required'].append('not_found')
    elif damage == 'scalar':
        data['properties']['not_found'] = {'type': 'string'}
    elif damage == 'item_type':
        field['items']['type'] = 'integer'
    elif damage == 'constraint':
        field['maxItems'] = 2
    elif damage == 'renamed':
        data['properties']['other'] = data['properties'].pop('not_found')
    else:
        tools['get_option_quotes']['outputSchema']['properties']['data']['properties']['not_found'] = field
    value['sha256'] = schema_digest(tools)
    assert not same_schema_contract(schemas, ReadSchemas.model_validate(value))


@pytest.mark.parametrize('missing', [None, [], ['SPY'], ['QQQ', 'QQQ'], ['IWM'], [1], 'SPY'])
def test_strict_equity_coverage_requires_no_negative_reports(quote_not_found_schemas, missing):
    from jsonschema.exceptions import ValidationError
    from test_robinhood_read_mapping import AT, call, envelope, equity
    from app.options.read_mapping import equity_quotes

    request = call('get_equity_quotes', symbols=['SPY', 'QQQ'])
    raw = envelope([equity_row(quote_not_found_schemas, equity(s)) for s in ('SPY', 'QQQ')])
    raw['structuredContent']['data']['not_found'] = missing
    before = copy.deepcopy(raw)
    def mapped():
        return equity_quotes(quote_not_found_schemas, request, raw, received_at=AT + timedelta(seconds=2))
    if missing in (None, []):
        assert [q.symbol for q in mapped()] == ['SPY', 'QQQ']
    else:
        with pytest.raises(ValidationError if missing in ([1], 'SPY') else ValueError):
            mapped()
    assert raw == before


@pytest.mark.parametrize('missing', [['QQQ', 'QQQ'], ['IWM']])
def test_partial_equity_rejects_bad_missing_subjects(quote_not_found_schemas, missing):
    from test_robinhood_read_mapping import call, envelope
    from app.mixed.continuous_feed import available_quotes

    request = call('get_equity_quotes', symbols=['SPY', 'QQQ'])
    raw = envelope([])
    raw['structuredContent']['data']['not_found'] = missing
    with pytest.raises(ValueError, match='missing equity'):
        available_quotes(quote_not_found_schemas, request, raw, issues=[])


@pytest.mark.parametrize('case', ['mismatch', 'absent', 'contradiction'])
def test_conflicting_equity_result_is_excluded_while_healthy_protection_quotes_continue(
        tmp_path, schemas, quote_symbol_schemas, quote_not_found_schemas, case):
    actual = quote_symbol_schemas if case == 'mismatch' else quote_not_found_schemas
    from test_portfolio_feed import policy, reader
    from test_robinhood_read_mapping import AT, instrument

    from app.mixed.continuous_feed import ContinuousFeed
    from app.options.runtime import read_packet
    p = policy()
    base = reader(AT, [])
    async def capture(cp, **kwargs):
        result = await base(cp, **kwargs)
        for row in result.observations:
            if row['tool'] == 'get_equity_quotes':
                data = row['raw']['structuredContent']['data']
                data['results'] = [equity_row(actual, item['quote']) for item in data['results']]
                if case == 'mismatch':
                    data['results'][0]['symbol'] = 'UNREQUESTED'
                else:
                    data['not_found'] = ['SPY']
                    if case == 'absent':
                        data['results'].pop(0)
        return result.model_copy(update={'schemas': actual})
    feed = ContinuousFeed(tmp_path/'feed', p, schemas, create=True)
    try:
        result = asyncio.run(feed.tick(now=AT, held=(p.stocks[0], instrument()), reader=capture))
        assert result['status'] == 'DELIVERED', result
        packet = read_packet(tmp_path/'feed/feed.json')
        assert [q.symbol for q in packet.frame.underlyings] == ['QQQ']
        assert [s.quote.instrument.symbol for s in packet.frame.stocks] == ['QQQ']
        assert packet.frame.held_quotes[0].instrument == instrument()
        issue = 'MISSING_QUOTE:SPY' if case == 'absent' else 'UNUSABLE_EQUITY:SPY'
        assert issue in packet.coverage_issues
        raw = json.loads(feed.db.execute('SELECT raw_json FROM attempts WHERE sequence=1').fetchone()[0])
        data = raw['observations'][0]['raw']['structuredContent']['data']
        if case == 'mismatch':
            assert data['results'][0]['symbol'] == 'UNREQUESTED'
        else:
            assert data['not_found'] == ['SPY']
            assert len(data['results']) == (1 if case == 'absent' else 2)
        assert feed.schemas == schemas
    finally:
        feed.close()


def test_enrolled_feed_uses_response_schema_for_new_optional_quote_metadata(tmp_path, schemas):
    from test_portfolio_feed import policy, reader
    from test_robinhood_read_mapping import AT, instrument
    from app.mixed.continuous_feed import ContinuousFeed
    from app.options.runtime import read_packet
    value = schemas.model_dump()
    for name in ('get_equity_quotes', 'get_option_quotes'):
        value['tools'][name]['outputSchema']['properties']['data']['properties']['notice'] = {'type': 'string'}
    value['sha256'] = schema_digest(value['tools'])
    actual = ReadSchemas.model_validate(value)
    p = policy()
    base = reader(AT, [])
    async def capture(cp, **kwargs):
        result = await base(cp, **kwargs)
        for row in result.observations:
            row['raw']['structuredContent']['data']['notice'] = 'Informational only'
        return result.model_copy(update={'schemas': actual})
    feed = ContinuousFeed(tmp_path/'feed', p, schemas, create=True)
    try:
        result = asyncio.run(feed.tick(now=AT, held=(p.stocks[0], instrument()), reader=capture))
        assert result['status'] == 'DELIVERED', result
        packet = read_packet(tmp_path/'feed/feed.json')
        assert len(packet.frame.stocks) == 2 and packet.frame.held_quotes[0].source_at == AT
        assert feed.schemas == schemas
    finally:
        feed.close()


def test_swing_cache_replays_new_response_schema_with_original_enrollment(tmp_path, schemas, notice_schemas):
    from test_swing_feed import policy, reader, PREOPEN
    from datetime import date
    from app.mixed.continuous_feed import ContinuousFeed
    p = policy()
    base = reader(PREOPEN, [])
    async def capture(cp, **kwargs):
        result = await base(cp, **kwargs)
        for row in result.observations:
            if row['tool'] == 'get_equity_historicals':
                row['raw']['structuredContent']['data']['notice'] = 'Informational only'
        return result.model_copy(update={'schemas': notice_schemas})
    for create in (True, False):
        feed = ContinuousFeed(tmp_path/'feed', p, schemas, create=create)
        try:
            if create:
                result = asyncio.run(feed.tick(now=PREOPEN, reader=capture))
                assert result['status'] == 'DELIVERED', result
            snapshot = feed.swing_snapshot(date(2026, 11, 30))
            assert snapshot is not None and len(snapshot.daily) == 2
            assert feed.schemas == schemas
        finally:
            feed.close()
