"""Fixed market-read capability and schema-pinned raw evidence, never execution inputs."""

import hashlib
import json
import re
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Literal
from uuid import UUID

from jsonschema.validators import validator_for
from pydantic import Field, JsonValue, model_validator
from referencing import Registry

from app.domain.models import utc_now
from app.options.models import Name, OptionRecord
from app.robinhood.gateway import UnsafeRobinhoodToolError, _normalize_tool_metadata

ENDPOINT = "https://agent.robinhood.com/mcp/trading"
ReadTool = Literal[
    "get_equity_historicals",
    "get_equity_quotes",
    "get_option_chains",
    "get_option_instruments",
    "get_option_quotes",
    "get_option_historicals",
]
READ_TOOLS = frozenset(ReadTool.__args__)
MAX_SCHEMA_BYTES = 128 * 1024
MAX_SAMPLE_BYTES = 128 * 1024
# Historical receipt identities. Compatibility uses the wire contract below,
# while each original metadata digest still verifies its complete saved evidence.
REVIEWED_SCHEMA_SHA256 = "d6a6d50fb64753b33658f310fcc0ca211ab018194c075fa8f952f5d0597f7a15"
COMPLETED_BARS_DESCRIPTION_SHA256 = "77f5aaac0e67dd9fb194d35bdbfb3779a351f52db8c6594a90dadd4f3fc5e272"
INTERVAL_DESCRIPTION_SHA256 = "dc15d335d30cd024e60910982942cf27d4c51dd83651630630c6b6e1cfa27718"
DATE_AND_CHAIN_DESCRIPTION_SHA256 = "05c635c9451e7257954ba11a111a47323a5ac2c1e743d820a0cc4ca5c2733eff"
REVIEWED_SCHEMA_DIGESTS = frozenset({
    REVIEWED_SCHEMA_SHA256, COMPLETED_BARS_DESCRIPTION_SHA256, INTERVAL_DESCRIPTION_SHA256,
    DATE_AND_CHAIN_DESCRIPTION_SHA256,
})
REVIEWED_SCHEMA_CONTRACT_SHA256 = "4d296d9a045742c42ec8b3bfbf7886ce95e1cbb00c94d40aa8f74f3d0b60bd97"

# Only schema-valued keywords are traversed. A property named 'description',
# a literal default/const value and tool permission annotations are retained.
SCHEMA_MAP_KEYWORDS = frozenset({
    "$defs", "definitions", "properties", "patternProperties", "dependentSchemas", "dependencies",
})
SCHEMA_CHILD_KEYWORDS = frozenset({
    "items", "prefixItems", "additionalItems", "unevaluatedItems", "contains",
    "additionalProperties", "unevaluatedProperties", "propertyNames", "not",
    "if", "then", "else", "allOf", "anyOf", "oneOf", "contentSchema",
})


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def schema_digest(tools):
    return hashlib.sha256(encoded(tools)).hexdigest()


def _schema_contract(node):
    if isinstance(node, list):
        return [_schema_contract(value) for value in node]
    if not isinstance(node, dict):
        return node
    result = {}
    for key, value in node.items():
        if key == "description" and isinstance(value, str):
            continue
        if key in SCHEMA_MAP_KEYWORDS and isinstance(value, dict):
            value = {name: _schema_contract(child) for name, child in value.items()}
        elif key in SCHEMA_CHILD_KEYWORDS:
            value = _schema_contract(value)
        result[key] = value
    return result


@lru_cache(maxsize=32)
def _contract_digest(metadata):
    tools = json.loads(metadata)
    for tool in tools.values():
        if isinstance(tool.get("description"), str):
            del tool["description"]
        for key in ("inputSchema", "outputSchema"):
            if key in tool:
                tool[key] = _schema_contract(tool[key])
    return schema_digest(tools)


def schema_contract_digest(tools):
    return _contract_digest(encoded(tools))


@lru_cache(maxsize=1)
def _consumer_contract():
    tools = json.loads(Path(__file__).with_name('read_contract.json').read_text())
    if schema_contract_digest(tools) != REVIEWED_SCHEMA_CONTRACT_SHA256:
        raise ValueError('Packaged consumer contract identity mismatch')
    return json.loads(_contract_metadata(encoded(tools)))


def _contract_metadata(metadata):
    tools = json.loads(metadata)
    for tool in tools.values():
        if isinstance(tool.get('description'), str):
            del tool['description']
        for key in ('inputSchema', 'outputSchema'):
            if key in tool:
                tool[key] = _schema_contract(tool[key])
    return encoded(tools)


@lru_cache(maxsize=32)
def _compatible_contract(metadata):
    """Compare the reviewed consumer shapes without changing saved schemas.

    Support optional scalar metadata, the reviewed redundant equity symbol
    and the equity missing-symbol list. All other constraints remain exact.
    Responses still validate against their original discovered schema; equity
    mapping also requires the result symbol to agree with the nested quote.
    """
    candidate = json.loads(_contract_metadata(metadata))
    baseline = _consumer_contract()
    for name, original in baseline.items():
        try:
            data = candidate[name]['outputSchema']['properties']['data']
            expected = original['outputSchema']['properties']['data']
            properties = data['properties']
            if name == 'get_equity_quotes':
                # Only the comparison copy loses this optional field. Reserve its
                # name even for scalars because it affects quote availability.
                if 'not_found' in properties:
                    if (properties['not_found'] != {'type': ['null', 'array'], 'items': {'type': 'string'}}
                            or 'not_found' in data.get('required', [])):
                        return False
                    del properties['not_found']
                row = properties['results']['items']
                if (row['properties'].get('symbol') == {'type': 'string'}
                        and row.get('required') == ['symbol', 'quote']):
                    del row['properties']['symbol']
                    row['required'] = expected['properties']['results']['items']['required']
            for field in properties.keys() - expected['properties'].keys():
                value = properties[field]
                if (re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]{0,63}', field)
                        and isinstance(value, dict) and set(value) == {'type'}
                        and isinstance(value['type'], str)
                        and value['type'] in {'string', 'boolean', 'integer', 'number', 'null'}
                        and field not in data.get('required', [])):
                    del properties[field]
        except (KeyError, TypeError, AttributeError):
            return False
    return candidate == baseline


def compatible_schema_contract(tools):
    return _compatible_contract(encoded(tools))


def schema_contract_changes(tools):
    """Bounded public paths, never arbitrary provider values or descriptions."""
    changes = []
    def visit(old, new, path=()):
        if len(changes) >= 20:
            return
        if isinstance(old, dict) and isinstance(new, dict):
            for key in sorted(old.keys() | new.keys()):
                safe = key if re.fullmatch(r'[A-Za-z_$][A-Za-z_0-9$-]{0,63}', key) else 'OTHER_FIELD'
                if key not in old or key not in new:
                    if len(changes) < 20:
                        changes.append({'path': list((*path, safe)), 'change': 'ADDED' if key not in old else 'REMOVED'})
                else:
                    visit(old[key], new[key], (*path, safe))
        elif type(old) is not type(new) or old != new:
            changes.append({'path': list(path), 'change': 'CHANGED'})
    visit(_consumer_contract(), json.loads(_contract_metadata(encoded(tools))))
    return {'compatible': compatible_schema_contract(tools), 'changes': changes,
            'limit_reached': len(changes) >= 20}


class SchemaContractChanged(ValueError):
    """Fixed diagnostic name for a rejected provider contract."""


class ReadSchemas(OptionRecord):
    endpoint: Literal[ENDPOINT] = ENDPOINT
    captured_at: datetime
    tools: dict[str, dict[str, JsonValue]]
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    missing_tools: tuple[Name, ...]
    missing_input_schemas: tuple[Name, ...]
    missing_output_schemas: tuple[Name, ...]

    @model_validator(mode="after")
    def binding(self):
        if (
            set(self.tools) - READ_TOOLS
            or len(encoded(self.tools)) > MAX_SCHEMA_BYTES
            or schema_digest(self.tools) != self.sha256
        ):
            raise ValueError("Bounded fixed read schemas and matching digest required")
        if set(self.missing_tools) != READ_TOOLS - self.tools.keys():
            raise ValueError("Missing-tool evidence mismatch")
        for field, key in (
            (self.missing_input_schemas, "inputSchema"),
            (self.missing_output_schemas, "outputSchema"),
        ):
            if set(field) != {n for n, t in self.tools.items() if not isinstance(t.get(key), dict)}:
                raise ValueError("Missing-schema evidence mismatch")
        return self


def same_schema_contract(left, right):
    """Retain raw identity while admitting explicitly compatible consumer contracts."""
    if left is None or right is None:
        return False
    left = ReadSchemas.model_validate(left.model_dump(warnings=False))
    right = ReadSchemas.model_validate(right.model_dump(warnings=False))
    return (left.sha256 == right.sha256 or
            compatible_schema_contract(left.tools) and compatible_schema_contract(right.tools))


class ReadSample(OptionRecord):
    label: Name
    tool: ReadTool
    arguments: dict[str, JsonValue]

    @model_validator(mode="after")
    def bound(self):
        if len(encoded(self.arguments)) > 8192:
            raise ValueError("Read arguments exceed bound")
        return self


class CapturePlan(OptionRecord):
    purpose: Literal["SCHEMA_MAPPING_EVIDENCE"]
    symbols: tuple[Literal["SPY", "QQQ", "SPX"], ...] = Field(min_length=1, max_length=2)
    instrument_ids: tuple[Name, ...] = Field(default=(), max_length=10)
    calls: tuple[ReadSample, ...] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def distinct(self):
        if (
            len(set(self.symbols)) != len(self.symbols)
            or len(set(self.instrument_ids)) != len(self.instrument_ids)
            or len({c.label for c in self.calls}) != len(self.calls)
        ):
            raise ValueError("Unique declared subjects and call labels required")
        if "SPX" in self.symbols:
            if self.symbols != ("SPX",) or len(self.instrument_ids) != 1:
                raise ValueError("Scope contract capture requires one exact SPX option")
            identity = self.instrument_ids[0]
            expected = [("get_option_chains", {"underlying_symbol": "SPX"}),
                        ("get_option_instruments", {"ids": identity})]
            if str(UUID(identity)) != identity or [(c.tool, c.arguments) for c in self.calls] != expected:
                raise ValueError("Scope contract capture requires the exact chain and instrument reads")
        if any(c.tool == "get_option_quotes" for c in self.calls) and not self.instrument_ids:
            raise ValueError("Declare reviewed exact quote subjects")
        return self


def _validator(schema):
    # Cache only validation of the schema definition, never market responses or
    # validation results. The canonical bytes bind nested changes too. Each
    # caller still gets its own validator and validates its original payload.
    serialized = encoded(schema)
    if len(serialized) > MAX_SCHEMA_BYTES:
        raise ValueError("Read schema exceeds bound")
    cls = _checked_validator_type(serialized)
    return cls(schema, registry=Registry())


@lru_cache(maxsize=32)
def _checked_validator_type(serialized):
    # At most 32 * MAX_SCHEMA_BYTES of keys; exceptions are never cached.
    schema = json.loads(serialized)
    # Explicit registry disables deprecated automatic remote reference retrieval.
    stack = [schema]
    while stack:
        value = stack.pop()
        if isinstance(value, dict):
            if any(
                k in value and (not isinstance(value[k], str) or not value[k].startswith("#"))
                for k in ("$ref", "$dynamicRef")
            ):
                raise ValueError("Only embedded schema references are supported")
            stack.extend(value.values())
        elif isinstance(value, list):
            stack.extend(value)
    cls = validator_for(schema)
    cls.check_schema(schema)
    return cls


class OptionReadGateway:
    def __init__(self, client):
        self.client = client
        self.schemas = None
        self.inventory = None

    async def discover(self, *, include_inventory=False):
        self.inventory = None
        raw = await self.client.list_tools()
        if not isinstance(raw, list) or len(raw) > 256:
            raise ValueError("Bounded tool inventory required")
        seen, tools = set(), {}
        for item in raw:
            if (
                not isinstance(item, dict)
                or not isinstance(item.get("name"), str)
                or item["name"] in seen
            ):
                raise ValueError("Unique named tool metadata required")
            seen.add(item["name"])
            if item["name"] in READ_TOOLS:
                tools[item["name"]] = _normalize_tool_metadata(item)
        if include_inventory:
            from app.options.capability_inventory import build

            self.inventory = build(raw, READ_TOOLS)
        self.schemas = ReadSchemas(
            captured_at=utc_now(),
            tools=tools,
            sha256=schema_digest(tools),
            missing_tools=tuple(sorted(READ_TOOLS - tools.keys())),
            missing_input_schemas=tuple(
                sorted(n for n, t in tools.items() if not isinstance(t.get("inputSchema"), dict))
            ),
            missing_output_schemas=tuple(
                sorted(n for n, t in tools.items() if not isinstance(t.get("outputSchema"), dict))
            ),
        )
        return self.schemas

    def _pin(self, expected):
        if not same_schema_contract(self.schemas, expected):
            raise SchemaContractChanged("Authenticated read schemas changed or were not discovered")

    def _validate_call(self, call):
        metadata = self.schemas.tools.get(call.tool)
        if metadata is None or not isinstance(metadata.get("inputSchema"), dict):
            raise ValueError("Required read input schema unavailable")
        annotations = metadata.get("annotations", {})
        if not isinstance(annotations, dict) or annotations.get("readOnlyHint") is False:
            raise ValueError("Conflicting read capability metadata")
        _validator(metadata["inputSchema"]).validate(call.arguments)
        if isinstance(metadata.get("outputSchema"), dict):
            _validator(metadata["outputSchema"])

    def validate_plan(self, plan, expected):
        self._pin(expected)
        plan = CapturePlan.model_validate(plan.model_dump(warnings=False))
        # Validate every call before the first request, including an invalid late call.
        for call in plan.calls:
            self._validate_call(call)
        return plan

    async def sample(self, call, expected):
        # Literal capability check precedes all client access, including malformed callers.
        if call.tool not in READ_TOOLS:
            raise UnsafeRobinhoodToolError("Outside fixed option market-read capability")
        call = ReadSample.model_validate(call.model_dump(warnings=False))
        self._pin(expected)
        self._validate_call(call)
        result = await self.client.call_tool(call.tool, call.arguments)
        if (
            not isinstance(result, dict)
            or len(encoded(result)) > MAX_SAMPLE_BYTES
            or not isinstance(result.get("isError", False), bool)
            or result.get("isError", False)
        ):
            raise ValueError("Failed, malformed or oversized MCP read sample")
        schema = self.schemas.tools[call.tool].get("outputSchema")
        checked = isinstance(schema, dict)
        if checked:
            if not isinstance(result.get("structuredContent"), dict):
                raise ValueError("Advertised structured output missing")
            _validator(schema).validate(result["structuredContent"])
        return result, checked
