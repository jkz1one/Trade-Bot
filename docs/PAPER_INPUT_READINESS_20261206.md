# Bounded DEGEN input check — December 6, 2026

Implementation of step 1B in [the approved delivery plan](DELIVERY_PLAN.md).
Base commit: `5af6fb28f5ced202cd0c59779d2ecac6b5f0b8e8`. This advances the early
provider check alongside the unfinished financial-history work. No strategy,
enrollment, risk limit, trading deadline or milestone order changes.

## Problem, decision and discriminating check

The last authentic catalog captures proved schema/discovery compatibility but
reported stale books and unknown entitlement. They did not exercise the complete
DEGEN cycle's completed five-minute histories followed by equity and option quotes.
Waiting for another history/recovery or endurance run cannot answer whether these
required inputs arrive fresh. Repeating catalog capture alone cannot answer it
either. Use the existing reader, native read-plan builder and native mappings in
a short isolated diagnostic before spending on further host qualification.

`app.mixed.feed_readiness` derives an explicitly declared DEGEN read policy from
the original base stock universe and reviewed target-session catalog. It reuses
`simulation_catalog.instruments`; simulated contract terms remain assumptions,
not broker-verified terms. It never writes that policy into enrollment. It needs
no owner database, collector database, model credential or execution process.

For each of at most three samples it requests, in the existing native order:

1. Complete original regular-session, split-adjusted five-minute bars.
2. Exact reviewed SPY/QQQ equity identities and quotes.
3. Exact catalog option identities and quotes for that session.

Original capture, plan, source/receipt clocks and per-read failure diagnostics are
retained in a new private directory. Native mappings reject wrong identities,
future clocks and invalid payloads; incomplete/interpolated histories and stale
quotes remain unavailable. Public output includes clocks, coverage, latency,
stage/error codes and counts, without raw provider text or credentials. No time
is refreshed to make an old quote usable.

The diagnostic checks source age at the end of the capture against five seconds,
the existing delivery-plan target. It also reports source age at each original
receipt. These are **not** order-admission ages, a measured p95 or execution
permission. `trading_ready=false`, `entitlement=UNKNOWN` and `live_enabled=false`
remain explicit even when all three samples are observed.

| Outcome | Meaning and next decision |
| --- | --- |
| `INPUTS_OBSERVED` | All three short samples mapped complete required inputs within the diagnostic age target. Continue sustained freshness and loaded lifecycle work; this is not connected PAPER acceptance. |
| `INPUTS_UNAVAILABLE` | Stop on the first unavailable sample. Use its retained original capture and exact failure stage/coverage to repair the concrete cause before another trial. Prior successes and the planned/attempted denominators remain visible. |
| `NOT_TESTED` | Closed market, wrong session, or no completed five-minute bar yet. No provider read is issued. |

The bound is three captures, at most nine requested market-tool calls, original
capture timeout at most 30 seconds, and two enrolled poll intervals at most
30 seconds each. All nine calls must fit the enrolled minute quota even if reads
return immediately. There is no automatic retry. The host wrapper allows 240
seconds including startup/cleanup overhead, then explicitly removes its own named
container. This is a diagnostic process bound, not a longer trading deadline.

`scripts/connected-session-host.py check-degen-inputs` requires a target session
and original catalog directory. It uses a pinned runtime image, refuses an active
connected session, mounts configuration/catalog read-only and no owner/model files,
and allows the existing OAuth directory to refresh tokens and hold read leases.
It validates terminal status, exit code and all three success receipts before
reporting success. Host timeout results retain the evidence directory and image.
It neither builds/deploys a release nor resumes daily PAPER.

The only operator procedure remains [PAPER_NEXT_SESSION.md](PAPER_NEXT_SESSION.md).
No server operation or actual provider request was performed for this change.

## Validation and review

[Validation record](PAPER_INPUT_READINESS_VALIDATION_20261206.json): **403 unique
installed-package checks passed**, with zero failures/skips in the selected final
checks. The initial selection passed 398 tests. After tightening terminal host
report and argument validation, ten relevant host cases passed; five supersede
the earlier host cases and five are additional. The 345 installed application
files/resources and all 60 runtime dependency pins matched the source.

Coverage includes complete samples, stale/future/missing/wrong-identity quotes,
missing/interpolated bars, original receipt clocks, partial captures, changed
capture binding, failed CONNECT diagnostics without secret text, cancellation,
close during a capture, closed/wrong sessions, low quota, expired catalogs,
success/failure denominators, private create-only evidence, host mounts, timeout
cleanup and rejection of inconsistent terminal reports. Regression coverage uses
the existing native feed, reader, catalog and reviewed schema cases. Synthetic
wire responses and retained old catalog fixtures do not establish current provider
operation or entitlement.

Two setup limitations are retained in the record: the first isolated test
collection omitted the explicitly required AnyIO plugin (corrected before any
tests ran); an initial broader host unit run reached an unchanged test that
requires root-owned files in this non-root environment. The final host selection
tests the changed diagnostic command with explicit local-user filesystem doubles.
It is not root-host/Docker acceptance. No production ownership check was weakened.

The implementing assistant reviewed correctness, complexity, source-clock and
identity preservation, quota/deadline behavior, cancellation, data access, failure
redaction and artifact/terminal evidence. This is not an independent audit.

## Remaining boundaries

Step 1A is still incomplete: full journal scans around financial writes and
history reconstruction remain. Packet normalization alone does not prove bounded
working state or repair the retained-history host deadline failures. Complete
that boundary and equivalence proof, then repeated loaded entry/exit/recovery on
one immutable artifact, before another long host qualification. Duration and
full-release gates remain refused. No account migration or live pilot activation
is introduced by this diagnostic.

## Primary behavior references

- [Python 3.12 asynchronous timeouts](https://docs.python.org/3.12/library/asyncio-task.html#timeouts):
  cancellation must propagate so the existing reader can run its cleanup. The
  diagnostic does not catch `CancelledError` or use timeouts to renew a quote lease.
- [Python 3.12 subprocess communication](https://docs.python.org/3.12/library/asyncio-subprocess.html#asyncio.subprocess.Process.wait):
  waiting alone can deadlock on full pipes. The reused read-capture/process modules
  retain their bounded stdout/stderr drain and process-group cleanup; this change
  does not introduce another transport implementation.

The protocol/runtime pins are unchanged. The test evidence is local engineering
evidence, not Docker/network-namespace or server performance qualification.
