# December 3 provider quote identity repair

The qualified `fa21f7a` image stopped provider preflight at `VALIDATE_PLAN`, before
any market read. The saved failure is
`/root/trade-bot-options-proof-og3ok5b5/context.json`, reached from
`/root/trade-bot-release-kyiinqo_`. The scheduler was not resumed and the original
account was not migrated. This is a provider-contract failure, not another entry,
memory or telemetry failure.

## Evidence and decision

The operator supplied these definitions from that saved schema, without another
provider request:

| Field | Observed definition |
| --- | --- |
| Equity `data.results.items.properties.symbol` | String; description: `Ticker symbol of this entry, the same as quote.symbol.` |
| Equity `data.results.items.required` | `["symbol", "quote"]` |
| History `data.properties.notice` | Optional string; explains an empty range with no complete bar |
| Raw schema digest | `ef9763b0e483aa4596557f565d05e4363120bf68874c1d75cd7bd248be40d6b3` |
| Structural contract digest | `e4a6e019cf8379b944bc26068f5a831b8a977c90a175c6640c76fa692d676895` |

The previous consumer shape already permits optional scalar metadata beside
`results`, so the history notice requires no further exception. The new required
equity result symbol was the remaining incompatible change. Capacity changes or
repeating a soak cannot resolve this deterministic pre-read rejection.

Support this one reviewed response shape. After removing descriptions in the
existing comparison, the added symbol must be exactly `{"type":"string"}` and
the required list must be exactly `["symbol","quote"]`. Only a temporary copy
used for compatibility comparison removes this addition. All other input/output
fields, constraints, permissions and required lists still match the reviewed
consumer contract. Raw schema artifacts and enrolled digests remain unchanged.

Every response still validates against its actual discovered output schema. The
shared quote mapper additionally checks outer `symbol == quote.symbol`; it never
uses the outer label to replace or repair the quote's identity. Catalog capture
rejects a conflict before contract probing. The continuous collector excludes the
unusable equity and records `UNUSABLE_EQUITY`, while preserving healthy peer and
held-position quotes under its existing partial-coverage behavior. Prices,
source/receipt clocks, entitlements, quote deadlines and strategy rules do not
change. Broadly ignoring required fields or replacing saved discovery is rejected.

## Documentation and implementation checks

- [MCP tools, protocol 2025-06-18](https://modelcontextprotocol.io/specification/2025-06-18/server/tools#output-schema):
  structured results are validated against the tool's output schema. The existing
  gateway and mapping paths retain that validation; compatibility comparison does
  not become the response validator. The runtime lock pins MCP 2.3.0.
- [JSON Schema object validation](https://json-schema.org/understanding-json-schema/reference/object#required):
  `properties` alone does not require a field, and a required string cannot be
  missing or null. Tests exercise both cases using pinned jsonschema 4.26.0.
  The description declaring duplicate identity is not an equality validator;
  application mapping enforces that relationship explicitly.

The synthetic fixture reconstructs the observed **structural** contract exactly.
Its raw digest is
`096a87e7b1b510032065b35a039fbf7bf102495c54122cd53f38b4822f020500`, not the
provider's raw digest: other description text was not supplied. The fixture
asserts the observed structural digest rather than pretending to be the original
capture.

476 focused source tests passed in 32.93 seconds across schema compatibility,
mapping, capture, catalog, continuous feed and schema cache. Coverage includes
old/new schema pairs, worker/parent capture, collector restart, raw receipt
preservation, exact normalized values/clocks, changed permissions/input types,
missing/null quotes, duplicate/unrequested subjects and conflicting symbols.
The first 247-test run exposed an incorrect test expectation that the collector
would fail the entire batch. The corrected test proves the established behavior:
the bad equity is excluded and healthy protection quotes remain available.
No production collector behavior was changed to satisfy that test.

The same 247 schema/capture cases also passed in 8.13 seconds from a separately
installed candidate wheel, with `python -I -W error`, source-app imports disabled
and networking disabled. The first installed run had 243 passes and four test
support import failures; exposing only the test helper package resolved those
without changing production code. Wheel SHA-256:
`7312fd27258c9e7e55b4753ba9df29819721f4a173efbe3c466412ea48b5aaec`.
This verifies installed packaging locally, not a Docker or real-provider run.

Ruff comparison found no new findings in the four modified source/test files;
12 existing findings remain. `git diff --check` passed. The implementing agent
completed a separate diff review of contract scope, identity ambiguity, partial
feed/protection behavior, raw evidence preservation and installed integration.
The change adds no state writes, accounting/recovery mutations or extra provider
requests. This review is not an independent audit or host proof.

## Next boundary

Build the repaired production image and run bounded real-provider catalog reads
for the scheduler-selected next session and enrolled Swing expiration. Retain the
image ID and capture directories. Do this before spending time on a new entry or
long-duration run. This diagnostic does not install the candidate, alter the
account/enrollment, publish an account snapshot, clear a halt or resume the timer.
It may refresh the existing read OAuth token.

Success is `CATALOG_CAPTURED` for each requested date. A failure stops the action
and retains its structured stage/reason; do not retry unchanged. The build is
bounded to 1,200 seconds; each capture to 210 seconds. Catalog success does not
establish sustained quote freshness, strategy readiness or daily operation.

The app changed, so old `fa21f7a` entry/recovery/migration passes remain evidence
for that image. They are not silently transferred to this candidate. Preserve
them. Qualification and promotion must identify the repaired image explicitly;
history/endurance and original-account handoff remain open in the delivery plan.
The exact current host command is in [PAPER_NEXT_SESSION.md](PAPER_NEXT_SESSION.md).
