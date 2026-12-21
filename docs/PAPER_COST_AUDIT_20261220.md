# December 20 • separate cold model-cost validation from the account read

## Decision before implementation

[R3](PAPER_DURATION_R3_HOST_20261219.json) completed the full duration on
0126433, image ac2738fce3ec, harness 0a2a497, two CPUs and 2 GiB. Keep
the candidate, worker, all six overlays, stopped sources and holds.
The [original exit](PAPER_DURATION_R3_VERIFIER_HOST_20261220.json) identified
the failed assertion. The [fresh diagnostic](PAPER_STOPPED_ACCOUNTING_HOST_20261220.json)
reproduced it. Twelve approval replays took 0.257 seconds. The report took
3.541 wall and 3.242 thread CPU seconds. SQLite interrupted at the next
opportunity lookup in [model costs](../app/mixed/paid_costs.py) line 124.
The diagnostic control finished the activity in the same process and read
12 fills and no positions in 0.604 seconds. The failed first reconstruction
did not return an activity record to compare. Neither read qualifies R3.

[Portfolio history](../app/mixed/portfolio_store.py) builds a new owner
for each accounting snapshot. Paid cost validation additionally reuses
process-local proofs keyed by raw strategy, configuration, call and
opportunity evidence. A first process must validate the stored requests
and frames, including HOLDs. The next SQLite callback can observe the
deadline after substantial Python work between queries. The stack names
the interruption site, not the time spent on that individual query.
The old verifier's inner exception was never logged. The relative costs
of request validation, imports and I/O still need measurement.

## Change to the verification sequence

Do not repeat the same read on failure, trust the warm diagnostic, change
the trading runtime, add a cache or increase the two-second observer
limit. More CPU cores would not directly shorten serialized validation.
Another six hours would replace the exact failing input. Instead spend
one fresh verifier startup testing the same stopped rows. Validate every
charge independently through the installed records function before calling
the unchanged mounted verify function. Reconcile identities and amounts
with the native calls. Require the cost history returned during the one
actual account read to agree in full with that cold result. The report
must still verify flat within two seconds and all original proof, timing,
activity, receipt, worker and file checks remain mandatory.

Use the existing read-only checkpoint database path and a 15-second cold
audit budget inside the unchanged 60-second container allowance. The
terminal proof retains its 30-second bound. No additional mounts. Retain
the verifier source digest, audit size and timings. Reject missing,
duplicate, changed, late or incomplete evidence. Stop on failure. This
measures an offline staged validation and cannot establish a fast cold
interactive read or connected health. If the new first report still
times out, examine remaining work without qualifying the prior control.

[Python 3.12 SQLite](https://docs.python.org/3.12/library/sqlite3.html#sqlite3.Connection.set_progress_handler)
documents interruption on a nonzero progress callback. Check
[monotonic time](https://docs.python.org/3.12/library/time.html#time.monotonic)
also after validation because SQLite cannot interrupt arbitrary Python
work between queries. [runpy](https://docs.python.org/3.12/library/runpy.html#runpy.run_path)
loads the original script in a fresh namespace in this interpreter.
[Local Python monitoring events](https://docs.python.org/3.12/library/sys.monitoring.html)
provide entry and return of the two selected functions without replacing
either. Drop callbacks and events before releasing the tool ID.

## Implementation and scope

The [cost verifier](../scripts/paper-cost-audit.py) runs as the inspected
Python command of the usual v4 activity-duration container. The host
passes only the program, seal digest and time window. The mounted proof
rebuilds its contract, including effective runtime files and fixture
identity. The separate cold transaction is read-only and checks the
journal identity at both ends, with the existing value and row limits.
It derives the native policy from the stopped journal. The installed
model-cost reader validates original evidence and reconstructs charges.
The audit rejects missing or duplicate calls, missing amounts, unexpected
kinds and mismatching IDs or amounts. The subsequent report rereads
the rows using the original observer and its own transaction. Only the
existing validator can reuse a proof for matching raw inputs. A single
return from that reader inside a single report must equal the cold tuple,
including evidence hashes, clocks, amounts and entry references. The
mounted verifier still checks the original orders, clock margins, 72
decisions, six round trips, flat accounting and terminal timing seal.

The [host](../scripts/paper-soak-host.py) checks the cost count against
the verified activity count and binds the new program hash and timings in
the qualification digest. The retained checker of a future duration
receives its own program copy. Historical overlays stay unchanged. The
[one-time R3 command](../scripts/paper-stopped-accounting.py) requires the
exact prior failed diagnostic and raw probe JSON, then rechecks the
original R3 evidence, predecessor attempts and capacity. It claims a
separate directory. No successful warm result reaches the verifier.
After reacquiring its host lock, the verifier checks the original receipt,
worker identity and file inventory before launch. It checks for changed
inputs again before publishing. A successful independent proof can update
the duration host receipt only. The follow stays failed and a separate
duration recheck must pass before this command reports verification.
A previous claim permits only a historical result. Preserve original logs
and the new measurements on failure.

## Review and local validation

The implementing agent reviewed accounting equivalence, lock transitions,
read-only bindings, interpreter scope, timers, timeout cleanup, retained
output and recovery paths. The independent proof still requires its own
fresh container. The change carries one additional cold cost traversal,
a repeated fixture contract check and a small amount of local monitoring.
No changes to installed application code, database schema, active session
deadlines, risk controls, strategy, deployment or enrollment.

On a partial hash-checked checkout with Python 3.12.16 and warnings as
errors, 538 selected tests passed. This includes 20 [audit cases](../tests/test_paper_cost_audit.py),
the [R3 simulator](../tests/test_paper_stopped_accounting.py), host,
resources, harness, follow and selected duration and qualification checks.
The model-cost test used real SQLite and the original paid-cost module,
with fixture substitutes for request validation, the observer and outer
proof. It validated 66 distinct requests and observed reuse on the exact
second read. Changing one request forced validation and rejection.
Other cases covered receipt disagreement, deadlines, source substitution,
previous log changes, a second report and partial results.

An earlier test exposed a dependency on the new audit file in a legacy
log reader. It now reads that file only for cost verification. In an
expanded run five tests could not import their dependencies. After
restoring the missing candidate test helper two passed. Three older
detached-timing tests were deselected in the final run because the full
worker and FastAPI dependency set was unavailable in the test environment.
Their three rejection cases also passed separately using the actual
worker guard function body and host classifier. No Docker engine, pinned
server image execution or server qualification is claimed locally.
