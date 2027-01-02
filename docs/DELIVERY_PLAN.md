# Trade-Bot delivery plan

Approved delivery plan: December 5 New York, 2026. The user explicitly committed
to this path and requested that it change only when a more efficient, logical path
is supported by new evidence. This is the authoritative work order; dated reviews
are supporting evidence. The [operator page](PAPER_NEXT_SESSION.md) is the only
current host procedure.

## December 31 • distinguish incomplete close records

The operator's December 31 close check on 206c5a8 returned
`{"status":"UNAVAILABLE","error":"ValueError","reason":"STOPPED_REPORT_REQUIRED"}`.
Identity checks passed. Account verification never ran. That receipt has
no host timestamp or fields distinguishing the two prerequisites. Locally
the same error covered a current report, a saved report before the day
was marked done, and a current report with the day marked done.

On installed helper 247bdcf, paper-session-report.py marks a running
container CURRENT_SESSION_REPORT. The daily controller saves the report
before it persists the day. Python 3.12 [os.replace](https://docs.python.org/3.12/library/os.html#os.replace)
replaces each file atomically. The pair can still span a transition.
Use those same two reads to report the completion flag, allowlisted
report type and presence of a review hold. [datetime.now(tz)](https://docs.python.org/3.12/library/datetime.html#datetime.datetime.now)
reports the observation in New York time. The comparison with 16:10 ET
explains timing only. Neither the clock nor a second read can substitute
for the saved report and completed day. No retries or controller changes.

Implementer review covered identity checks, stale state, private fields
and refusal before account access. 40/40 focused local close and offline
controller tests passed, including five incomplete CLI cases. An isolated
stdin run on temporary files retained the refusal. Host close, worker exit
and flat account verification remain pending.

## December 31 • maintenance timing and empty SPY page

The [host review](PAPER_REVIEW_HOST_20261231.json) used 6130654 and
made zero provider calls. The journal shows the b8b6a82 controller
blocked at 06:53:41 UTC during the 06:52:52–06:54:04 upgrade. No claim
existed. The actual stop preceded the previously recorded 02:22 ET
estimate. The journal cannot explain that difference or recover the
D-Bus value rejected by the older generic timer check.

The later next deadline was 06:46:31 UTC January 1. At the December 31
16:10 ET review boundary that would leave 34,591 seconds. The 33,780
second follow check alone would pass. After a simulated 5,024 second
candidate, follow would defer another 31,367 seconds with PAPER paused.
Use the same timer helper before any claim with a 44,670 second minimum
for this controller. That covers candidate, follow, 90 seconds of
observation grace and release. Keep the separate January 4 preparation
reserve, including a further follow deferral if the timer shifts.

[Ubuntu](https://ubuntu.com/server/docs/how-to/software/automatic-updates/)
randomizes APT activation. [systemd 255 timers](https://www.freedesktop.org/software/systemd/man/255/systemd.timer.html)
allow scheduling slack. The [unit and timer properties](https://www.freedesktop.org/software/systemd/man/255/org.freedesktop.systemd1.html)
expose service state separately from trigger and next deadline. Keep
the existing 30 minute allowance. At a planned wake only, observe a
busy service every five seconds for up to 120 seconds on a
[monotonic clock](https://docs.python.org/3.12/library/time.html#time.monotonic).
Require inactive, a fresh trigger, safe shutdown state and another full
window. A failed unit, invalid timer or late observation stops the run.
Recheck source, account and all admission gates after waiting. There is
no APT change, pause while waiting, new launch or automatic retry.

The b7e4c04 SPY page matched the saved plan and returned zero rows
with no next page. The diagnostic groups null and empty lists. The old
probe rejected this fixture after one read. The reason for the empty
response remains unknown. A larger page cap cannot recover it. Test
the existing morning call filter followed by an explicit put filter
in the shadow comparison only. The [reviewed instrument schema](../tests/fixtures/robinhood_read_schemas.json)
describes both types and requires verbatim cursors with other arguments
unchanged. Reuse the [MCP structured output](https://modelcontextprotocol.io/specification/2025-11-25/server/tools#structured-content)
validator and require each returned row to match its side. Reset cursors
between sides and share contract IDs and the four-page budget per
symbol. Stop on either empty side or incomplete pagination. Keep 256
rows per page, ten total reads, morning identities and original clocks.
No substitute strikes, trade rule changes or reopened probe window.

Implementer review covered claim order, interrupted waits, stale timers,
cursor isolation, read accounting and bounded failure reporting.
86/86 focused local tests passed with no skips across review, controller,
build, close reporting, probe host and strike comparison. The simulated
23-second overlap cleared on the next five-second poll. Both six-read
and ten-read synthetic comparisons completed. The staged image, provider
behavior and account close still require separate host evidence.

## December 31 • verify the offline controller before a new reservation

On 70ef829 the staging controller calls `status` from its launch tree.
The follow job has its own detached checkout. With the real follow
launcher and a local Git fixture the parent reader raised
`RETAINED_FOLLOW_SOURCE_REQUIRED` on the first read. The previous test
replaced that reader with a mock. The overnight host run stopped earlier
at maintenance, so this is a separate, locally reproduced blocker.

Keep the reader's source check. [Git worktrees](https://git-scm.com/docs/git-worktree)
give each checkout its own HEAD. Verify the candidate suffix, canonical
directory, [Git working tree root](https://git-scm.com/docs/git-rev-parse#Documentation/git-rev-parse.txt---show-toplevel)
and clean helper commit before loading the retained module once. For a
direct script [Python 3.12 run_path](https://docs.python.org/3.12/library/runpy.html#runpy.run_path)
sets the script path in its module globals. Reuse the release loader
there so status resolves its own checkout. Check scope, helper, runtime
and candidate on every read. Only the existing terminal verifier can
supply a duration pin for the separate release check. An interrupted
parent does not cancel children or authorize another launch.

The original build window expired before the December 31 worker started.
Keep that build closed. For the staged 6af426b image only, inspect the
December 31 normal exit and signed flat view after 16:10 ET. Require
the installed 247bdcf helper on 8c2890c to be idle with no review hold
and waiting for January 4 at 09:00 ET. The [NYSE calendar](https://ir.theice.com/press/news-details/2025/NYSE-Group-Announces-2026-2027-and-2028-Holiday-and-Early-Closings-Calendar/default.aspx)
lists January 1 as closed. Allow for the candidate ceiling, maximum
follow deferral and execution time, release checks, observation grace
and one hour before preparation. The preview reports the APT window
without waiting or claiming a run. Every launch guard still applies
after a wait. No automatic resume or installation.

The saved get_option_instruments schema permits a null list member
under [JSON Schema type arrays](https://json-schema.org/draft/2020-12/json-schema-validation#name-type).
The probe rejects it, but the old diagnostic raised AttributeError.
Count nulls while preserving page-limit precedence and all other counts.
This fixture establishes no cause for the host failure. No provider
request, listing limit change or contract admission change.

Implementer review covered source identity, stale close evidence,
single-use claims, timer refusals and interrupted jobs. 48/48 focused
local tests passed across clock build and controller, retained review,
strike host and close reporting. The worktree test uses real Git and
simulated service dispatch. The initial bytecode-enabled fixture needed
the project's cache exclusion. Both interpreter modes passed afterward.
Host qualification and the December 31 close remain unverified.

## December 31 • two separate pre-session failures

On b8b6a82 the offline controller logged WAIT_MAINTENANCE for 02:22 ET,
then UPGRADE_TIMER_UNAVAILABLE without PAUSE_REQUESTED. No qualification
pass or release change. The [systemd 255 timer interface](https://www.freedesktop.org/software/systemd/man/255/org.freedesktop.systemd1.html)
exposes separate unsigned LastTriggerUSec and NextElapseUSecRealtime.
Distinguish invalid last trigger, next deadline and nonfuture interval in
future failures. Keep every existing refusal. The current timer and journal
can corroborate timing but cannot recover a missing historical D-Bus reply.

The b7e4c04 probe failed at the first SPY page before quote comparison.
Inspect the retained [MCP structured result](https://modelcontextprotocol.io/specification/2025-11-25/server/tools#structured-content)
under structuredContent.data, counting plan, size, field and duplicate
violations without returning provider data. Diagnostic only. No schema,
page limit, acceptance or worker change. Stop after one local review.
At 11:07 ET the original session showed fresh feed and heartbeat, 14
completed cycles, six skips and zero fills. Await the saved close.

## December 31 • optional overnight offline qualification

The operator requested unattended qualification before market hours.
The prior bounded checks took about 82 minutes and reporting plus duration
about 367 minutes. APT scheduling and final checks can push completion past
preparation. The [systemd 255 transient service](https://www.freedesktop.org/software/systemd/man/255/systemd-run.html)
runs detached under the service manager so disconnecting SSH does not
terminate the controller. No retry or reboot persistence is assumed.

paper-clock-offline.py links the existing candidate, offline follow and
offline release functions. The older offline-follow CLI binds the December
24 receipts. For this image derive the duration pin from verified_offline
and revalidate in offline_handoff. Keep maintenance checks, service limits
and release identities intact. Require explicit pause selection. A pause
can forfeit the morning probe and session. No automatic resume, provider
reservation, migration of the owner or deployment. Implementer review and
simulated controller tests do not establish host qualification.

## December 31 • staged clock image

[Host build](PAPER_CLOCK_BUILD_HOST_20261231.json) via 1af0641 passed the
isolated tests for 6af426b. Keep 8c2890c installed. The new image needs
its own history/recovery, entry series, reporting, duration, image,
migration and current provider checks. Preserve the existing approvals
until the saved close and rollback readiness have been reviewed.

The [NYSE calendar](https://ir.theice.com/press/news-details/2025/NYSE-Group-Announces-2026-2027-and-2028-Holiday-and-Early-Closings-Calendar/default.aspx)
lists December 24 as the December 2026 early close and January 1 as a
holiday. Extend the existing read-only 72-slot review to December 31
only. Test day isolation and keep unreviewed dates blocked.

## December 30 • isolated image build after ordered replay

6af426b returned CLOCK_SEQUENCE_CLEAR on the host. The candidate clock
check accepted all 2064 delivered and 73 previously failed observations
in order. This establishes neither restored decisions nor deployment.
The host reported 6.8 GiB free on root and 39 GiB on evidence storage.

Stage that immutable commit with paper-artifact.build during the waiting
interval. The [Docker build image ID file](https://docs.docker.com/reference/cli/docker/buildx/build/#write-the-image-id-to-a-file---iidfile)
identifies the new image without moving any service tag. Recheck release,
labels and runtime identity before isolated collector and clock tests.
Retain worktree, image ID, source tar, receipt and logs. Allow 4 GiB
estimated root growth above 2 GiB reserve. This is a forecast, not a
reservation. One build with a 1200 second limit, one credential-free
test container with a 120 second limit. Stop on any failed guard or test.
Implementer review and three simulated build tests covered isolation,
failure handling, schedule window and disk bounds. Host verification pending.

The existing candidate controller requires pause or review hold, and
pause invalidates the resumable approval. Do not enter it during the
scheduled morning run. This build is separate from all release gates.
Keep history, entry, reporting, duration, production, migration and
current-session provider proofs on the exact image before installation.
The provider receipt must be within 300 seconds during its open session.
The 09:50 strike observation uses the previous artifact and cannot count.

## December 30 • validate the changed sequence before building

Operator receipt 006d09d on the pinned runtime classified all 73 original
rejections as cleared at the clock check alone (zero unclassified).
The first comparison used the previous installed delivery for each read.
A newly accepted packet can advance another instrument and make its next
timestamp a regression. This risk requires an ordered comparison.

Use [SQLite ORDER BY](https://sqlite.org/lang_select.html#orderby)
on the sequence key, verify delivered packet fingerprints, and reconstruct
failed observations through the existing replay. Seed each instrument on
first observation within the session. Maintain two histories and advance
all present subjects together only if that packet passes its respective
clock check. Keep absent subjects. Stop on gaps, changed original
outcomes, candidate conflicts or incomplete counts. Require 2064 retained
deliveries and 73 previously failed attempts clear. This checks frozen
inputs only. It cannot establish recovered slots, trade outcomes or
new image qualification. One offline run, 180 seconds, one CPU and
1 GiB, no auth or owner mount. Implementer tests include a synthetic
case where clearing one failure causes a later rejection.

## December 30 • distinguish book identity from revised analytics

Operator replay b7e4c04 on image 592e1c4 attributed all 73 failures from
18:44:29 to 20:58:19 UTC. QQQ calls had 68 equal-clock delta and IV
changes plus three delta changes. SPY calls had one delta and IV change.
All included a nested Greek receipt change. One QQQ put differed only by
that receipt. No price, size or source regression appeared in the replay.
The same image passed all 24 offline strike tests with no provider calls.

The offline catalog already separates analytics. The narrower runtime
candidate uses [Pydantic nested exclusions](https://docs.pydantic.dev/latest/concepts/serialization/#excluding-and-including-specific-fields)
only in the equality comparison for observed SPY/QQQ simulation contracts.
Allow aligned nested receipts and revised non-null observed delta and IV.
Keep the original source, full packet, Greek values, checksums, eligibility
and lag limits. Missing values, changes to theta or provenance and book
conflicts still block. quote_fills continues to count consumed size by
instrument, source timestamp and side. No added execution authority.

Implementer tests exercised native mapped repeats, backward time, stale
receipts, changed terms of the observation, and isolated candidate loading.
One 75-second read-only comparison against the same failed captures tests
whether the candidate removes those specific conflicts. Stop on any
unclassified results. This cannot predict later packets under a changed
delivery history. No installed worker changes or recovery claims.

## December 30 • separate coverage loss from strike eligibility

[Close evidence](PAPER_CLOSE_HOST_20261230.json) on f124fb2 shows a
normal container exit but 17 scheduled decisions lost. Two flat feed
recoveries, 73 failures out of 2137 attempts, 13 sampled at
continuous_feed.py:919. The condition covers regressions and changes at
equal source time. The original top-level exclusions leave the nested
Greek receipt time in the equality test. Identical synthetic provider
rows at two receipts reproduce that difference. No real attribution
until replay. Keep all admission and clock checks intact.

Reuse the pinned mapper and prior fingerprinted packet for each observed
subject (up to 16 envelopes). Count attempts separately from subject
differences. Replay is diagnostic, not a substitute for original capture
or full normalization. Require original counts and use only a read-only
collector mount and [SQLite mode=ro](https://sqlite.org/uri.html).
One isolated reader, 75 seconds. No owner journal, network or credentials.

The first synthetic image rehearsal failed importing test_strike_shadow.
The host tmp bind's visibility was not established. Use [Docker stdin](https://docs.docker.com/reference/cli/docker/container/run/#keep-stdin-open--i---interactive)
to deliver the five Git blobs, verify exact payload digest and names,
then materialize only inside container tmpfs. Use the same transport for
the conditional probe. Implementer review covered corruption, diagnostic
redaction and isolation. Six host tests, a native quote difference test
and 24 shadow tests passed locally including loading the suite through
the new transport. Container and retained evidence verification pending.

## December 30 • verify the stopped account before the strike probe

A clean worker exit with zero fills does not show whether the account
has open commitments. Use the existing PublishedObserver at runtime
8c2890c to check the signed portfolio and compare its fill count and
both final stored clocks with the stopped report. A terminal publication
can precede Docker FinishedAt. Reject stale records instead of guessing
an acceptable time difference. Check the publication binding and
STOPPED state with the existing read_publication guard. Use the full
observer because accounting_only omits cash and outstanding orders.
The [Docker read-only bind](https://docs.docker.com/engine/storage/bind-mounts/#use-a-read-only-bind-mount)
mounts only the published directory. One network-isolated reader, 512 MiB,
20 seconds plus termination grace. No owner mount or provider calls.

STOPPED_VIEW_FLAT describes the matched publication only. Zero positions,
commitments, outstanding orders, reservations and unknown costs are
required. Settled cash may be less than total cash. Review unverified
or nonflat results before a connected probe. Preserve the original
session output on reader failure. This does not qualify execution.
Keep probe diagnostics to known local stage labels and reasons.
Implementer review checked installed image source, read isolation and
failure handling. 20 local close tests and four host guard tests passed
including a simulated reader. Actual host verification remains pending.

## December 30 • one pre-start provider comparison, step 4

Only the operator procedure authorizes host work. The Dec 29 fixed
contracts left nearby delta unknown. To isolate coverage before the
worker starts, use a single morning comparison on Dec 31. Four bars
cannot establish a DEGEN signal. Keep setup and admission code separate.
Use the actual prepared policy fingerprint and morning capture hashes,
the existing bounded reader and native mappings. Compare both sides at
the fixed and nearest paired strike on the same original quote batch.
Count missing delta separately. Equal strikes show no difference.
A difference can motivate a prospective full-session shadow study only.

FEED and auth isolation were reviewed against 247bdcf and 8c2890c.
[Python 3.12 flock](https://docs.python.org/3.12/library/fcntl.html#fcntl.flock)
supports nonblocking exclusive acquisition. Stop on contention at the
controller, host or per-read OAuth lease. While locked, minute ticks
return CONTROLLER_BUSY. The timer stays enabled. The read CLI may
refresh OAuth. No model key, journal or execution worker is mounted.
The only writable host paths are read auth and a new private evidence
directory. No automatic retries. At most eight listing pages, one
historical request and one option request. Require capacity for all
ten in one minute. Keep the prepared feed unchanged. Stop on stale
bars, invalid books, late captures or loss of a baseline identity.
The one-shot Docker command limits the process to 165 seconds plus
five seconds for termination. A failed reservation stays for review.

Implementer review and local synthetic tests covered split pages,
completed history, delta comparison, capacity, time bounds and holds.
24 mapper and selection tests plus three host tests passed. No actual
Docker, OAuth, real quote or connected trading result is implied.

## December 30 • paired strike discovery, step 4

The 24 confirmed symbol scans on December 29
cannot tell us what a nearby contract would have returned. The morning
fallback lists calls only. Reuse its pagination, checked_contract and
capture validation with the optional type filter omitted in shadow.
The reviewed get_option_instruments schema defines next as an opaque
cursor to send unchanged with the same filters. Follow it to exhaustion
within four pages of 256 rows per symbol. Validate structuredContent
against outputSchema per the [MCP tool specification](https://modelcontextprotocol.io/specification/2025-11-25/server/tools#structured-content).
Additionally require the same chain, exact four morning records, unique
IDs and terms, sequential in-window receipts and matching read policy.
Keep original pages with their digests. Never promote a lone side.
No change to morning selection, limits or the deployed worker.

The question for the pinned image is whether split-page pairs normalize
and produce one eight-subject request with the expected identities.
One synthetic run, 45 seconds inside Docker, [network none](https://docs.docker.com/engine/network/drivers/none/)
for loopback only. No auth, account, model or host evidence mounts.
Stop on failed test, skipped test, closed calendar, import or identity
mismatch. Keep the operator receipt. Implementer review covered page
limits, deadline, duplicate and changed records, and separation from
the daily worker. 21 local tests passed. A local harness with simulated
Docker and calendar caught a namespace import issue, now corrected.
Image confirmation and real quote coverage remain pending.

December 31 is a shadow target only. Before 10 ET there are insufficient
completed bars for DEGEN. A separate pre-start sample could establish
quote coverage only. It still needs a quota and lease guarded collector.
Do not invent scans, interrupt the feed or authorize execution.

## December 30 • bound the observed strike comparison, step 4

[Host follow-up](PAPER_COVERAGE_HOST_20261230.json) from 8bd00fe. All 18
delta-only blocks exceeded the upper bound. The remaining six required
an observed delta. None of those six establishes what the missing delta
would have been. read_mapping sets the metadata provenance to UNAVAILABLE
when the returned delta is null. Do not infer it from other Greeks.

One of 2,143 attempts failed. The only sample contains MARKET_READ and
ConnectTimeout. [HTTPX timeout semantics](https://www.python-httpx.org/advanced/timeouts/)
distinguish connection establishment from waiting for a response body.
continuous_feed.py:193 rejects an incomplete required capture. It does
not diagnose bad contract identity. No evidence binds that failure to
the six missing deltas or the controller's earlier CalledProcessError.
Keep timeouts and recovery settings unchanged. December 30 started
without an operator launch. The 11:11 ET snapshot had a fresh feed
and heartbeat and 15 completed cycles. The close remains unverified.

A pre-read decision time cannot admit a later receipt. The new offline
adapter prepares one exact CapturePlan from the comparison, then checks
the original capture and a second scan of the same completed bars.
Require matching subjects, policy, reviewed schema, order of clocks,
bar contents and original deadline. Never edit timestamps. Reuse the
catalog reader, native mapping and observed simulation annotation.
[Pydantic validation](https://docs.pydantic.dev/latest/api/base_model/#pydantic.BaseModel.model_validate)
revalidates the final scans from their dumped values. An absent delta
is reported as unavailable and never counted as a win for either arm.

Implementer review covered clock order, stale and missing observations,
protection subject limits and no execution authority. Fifteen shadow
tests and sixteen retained-report tests passed locally. The initial
wire test environment lacked read_contract.json. Restoring the pinned
file enabled validation without loosening the schema. Synthetic wire
tests are not real provider evidence. A complete paired listing and a
quota-safe prospective capture still need host integration. Never share
the active feed's read lease. No deployment or new spending.

## December 30 • compare strike coverage in shadow, step 4

[December 29 saved report](PAPER_CLOSE_HOST_20261229.json), operator check
3bf6ef4, installed 247bdcf, runtime 8c2890c. Exit zero, 72/72 scheduled
decisions completed, six opening slots excluded. Every decision returned
NO_ADMITTED_CONTRACT. Zero model attempts, costs and fills. SPY had 14
confirmed scans and QQQ had 10. All were puts. Nine per symbol failed
solely on absolute delta. Other blocks affected five SPY and one QQQ
confirmation. Symbol scans can overlap. These are not 24 distinct trades.
Collector failures were recorded despite completion. Inspect the retained
sample and full attempt counts before assigning cause. No full acceptance.

Repeated exclusions meet the condition below for an offline comparison.
Preserve the baseline. More memory and looser risk limits do not address
the missing strike observations. The new strike_shadow module consumes
validated, normalized same-day listings and simultaneous completed scans.
It never discovers instruments, calls providers, changes enrollment or
submits. Use session_capture discovery and simulation_catalog identities
for future inputs. Require complete reviewed listings. The selector cannot
verify pagination from normalized rows alone. Freeze the comparison before
seeing option quotes. [Python 3.12 decimal localcontext](https://docs.python.org/3.12/library/decimal.html#decimal.localcontext)
isolates precision for distance and tie resolution. Both plans reuse
plan_contract_reads with the same symbol inventory, timestamps, observed
Greeks and policy. A planned read still requires independent admission.

For the first prospective test, cap the sample at one synchronized batch
of eight IDs including protected subjects, with no production feed change.
Stop on quota contention, incomplete listing, stale data, mixed clocks,
missing IDs or protection risk. Count paired outcomes and unavailable
observations separately. Do not impute a delta from a later chain.
The collector diagnostic reuses the saved reporter's sanitized first
three and last ten failure records. Groups are sample counts. Use the
collection totals for the denominator. Report side-specific combinations
and high versus low delta separately. No owner DB access or new capture.

Implementer review covered time ordering, coverage, subject capacity,
held and pending instruments, duplicate identities and evidence isolation.
Nine offline comparison and fifteen diagnostic tests passed. The native
planner test initially sat outside discovery. Moving it into the test
class verified actual execution against synthetic metadata. No claim of
provider feasibility, financial reconciliation or increased profitability.
Keep the deployed worker unchanged until connected review.

## December 29 • confirmed SPY put, step 4

[Retained host result](PAPER_CONTRACT_HOST_20261229.json) from f6e2bc1
confirms six opening slots and twelve subsequent completed slots.
At 10:55:16 ET the SPY ORB continuation put faced a single 738 put at
a 736.39 close. Its observed delta was -0.790102. The only exclusion
was the 0.25 to 0.70 absolute delta rule. The opposite call was also
outside the band. Its identity flag is consistent with direction.
This resolves one HOLD. No other strike's quote or fill can be inferred.

Keep 247bdcf and runtime 8c2890c operating. Preserve the frozen gates.
[OIC](https://www.optionseducation.org/news/march-office-hours-faqs-option-pricing-greeks-and-market-dynamics)
explains how rapidly near-expiry delta can change.
[LEAN option universes](https://www.quantconnect.com/docs/v2/writing-algorithms/securities/asset-classes/equity-options/requesting-data/universes)
separate listed strike selection from Greek filtering. Reuse the same
separation with original Robinhood observations. No new dependency.

One frozen pair per symbol remains the baseline. More server capacity
cannot supply absent contract identities. A wider static chain conflicts
with the six-contract daily check and still drifts. If repeated confirmed
sides are blocked solely by delta, compare a rotating pair per symbol
in shadow on untouched data. Reuse session_capture's validated listing,
choose nearest listed paired strike by distance to the last completed
close before requesting quotes and break ties lower. Keep positions and
pending orders independently covered. Preserve the eight-ID quote batch,
quota, time limits and original rejection logic. Require fresh observed
Greeks, identity, liquidity, risk, accounting and protection checks.
Stop on capacity, unavailable identities or delayed protection. Never
rewrite an enrolled policy or infer hypothetical trades.

Extend the existing read-only contract check once at close. Compare
72 post-warm-up slots with the bound terminal report. Count each confirmed
symbol and side once per decision, even if multiple families agree. Require
every matching contract to have only the delta exclusion, correct sign,
same date and observed out-of-band magnitude to attribute delta alone.
A planned contract still needs admission. Keep unscanned decisions visible
via total decisions and scan counts. Falsifier for a persistent coverage
problem is normal contract planning on subsequent confirmations.
[SQLite JSON extraction](https://www.sqlite.org/json1.html#jex)
returns the named arrays without returning full input histories to Python.
[Python 3.12 progress callbacks](https://docs.python.org/3.12/library/sqlite3.html#sqlite3.Connection.set_progress_handler)
interrupt SQL after the existing five-second progress budget. Cap the
operator process at 30 seconds. No provider calls or account writes.

Implementer review covered identity, counts, duplicate confirmations,
sign, missing observations, incomplete copies and failed workers.
13 local tests passed. The first full fixture placed a decision before
worker start and failed count reconciliation. Correcting its timestamp
retained the original report boundary. Host close and financial
reconciliation remain pending. No P&L or connected acceptance claim.

## December 29 • connected PAPER observation, step 4

Operator evidence for daily-20261229, daily helper 247bdcf, runtime 8c2890c.
The 10:57:13 ET dashboard showed fresh feed and heartbeat. The 11:00:12 ET
current report counted 12 completed cycles and six RUNTIME_SLOT_NOT_OBSERVED.
The first decision arrived at 10:01:38 ET and the twelfth at 10:55:16 ET.
All twelve returned NO_ADMITTED_CONTRACT. No calls, settled costs, unknown
charges or fills. One launch review. The 10:01:22 ET CalledProcessError
predates the first decision. The controller retains last_error across
successful ticks. Cause unknown. Active reports defer the collector audit.

The runtime records missing slots from market open even though the daily
worker waits for six bars. Check exact slot IDs before counting lost work.
SPY confirmed ORB_CONTINUATION on the twelfth decision. QQQ had no confirmed
setup. The reporter merges exclusions across symbols and rights. The
selector can flag an opposite right as an identity exclusion. A single
strike per symbol from morning capture might leave no matching delta.
Keep the original selection rules and inspect the recorded plan before
considering a change. Today's chain cannot reproduce a past delta.

Use the existing published tables and frozen strategy. The daily report
omits per-contract deltas and retains only the first three and last five
decision summaries. The diagnostic uses [SQLite URI read-only mode](https://docs.python.org/3.12/library/sqlite3.html#how-to-work-with-sqlite-uris)
to prevent creation or writes. [Query-only](https://www.sqlite.org/pragma.html#pragma_query_only)
also blocks DML but does not alone guarantee read-only access. One transaction
reads the bound publication and exact historical decision with a five-second
SQL progress deadline. This is historical evidence only. No owner lease,
runtime change, new provider data or new qualification. Implementer review
and five synthetic checks covered exclusion attribution, a real slot gap
in the fixture, delta sign, copy integrity, wrong binding, mode and symbol.
Host verification remains pending.

## December 28 • daily schedule resumed, step 4 in progress

[Host results](PAPER_INTRADAY_HOST_20261228.json) confirm the operator
scheduled the resume for 16:02 ET and observed PAPER_SCHEDULE_RESUMED.
The dashboard agreed at 16:20 ET. The owner filesystem had 7.24 GiB
available. Preserve the active timer and review December 29 session evidence
before drawing conclusions about connected operation or storage growth.

## December 28 • reviewed handoff and resume design

[The operator's receipt](PAPER_INTRADAY_HOST_20261228.json) confirms
DAILY_HELPER_INSTALLED_PAUSED from ab744bd. Release gate mkqeu4ql bound
247bdcf to the unchanged runtime, verified the copy of the migrated
account and required new DEGEN observations. The account and backups
matched. Activation stayed held. The daily timer was inactive and LIVE
remained off. The result establishes no connected activity.

Use the [resume helper](../scripts/paper-daily-resume.py) on an explicit
operator request. The ordinary controller refused resume with the
activation marker present. After a normal release the installer would
have cleared that marker. This interrupted deployment needed a verified
reader repair and a separately installed controller. Reinstalling would
repeat completed work. Removing the markers in a shell would lose the
identity and timeout checks. The ordinary resume also writes its audit
over the saved November report. Reuse the installed controller's exact
single-use timeout review with a private output directory. Require that
same stopped owner and no other blocker, outstanding launch, position,
unknown cost, budget breach or existing preparation for the target.
Reconstruct the installed gate as historical evidence only. The scheduled
session must acquire its own catalog and original fresh data.

[systemd 255](https://www.freedesktop.org/software/systemd/man/255/systemd.timer.html)
can immediately run a missed tick on starting a persistent timer. The
operator's December 28 result arrived with enough time for an unwanted
partial session. Use the pinned XNYS calendar to select the next full
session, including early closes and holidays. The [exchange calendar](https://ir.theice.com/press/news-details/2025/NYSE-Group-Announces-2026-2027-and-2028-Holiday-and-Early-Closings-Calendar/default.aspx)
lists the December closures. A dated [systemd-run timer](https://www.freedesktop.org/software/systemd/man/255/systemd-run.html)
starts just the resume service after the close. In an eligible gap before
preparation the operator command waits for the service. Reserve once and
consume the attempt before any change. Reject late wakes. Check maintenance,
the existing CPU and memory contract, and 5.5 GiB of free space including
the 2 GiB reserve. This uses the existing duration allowance and overhead.
It estimates one session. Watch actual growth on the owner filesystem.

Keep the release, gate and dashboard leases through review. The stopped
reporter needs its own owner lease. Recheck the original files and owner
under the controller, connected and owner locks before committing.
Start the unchanged timer under both holds and the controller lock.
[Nonblocking flock](https://man7.org/linux/man-pages/man2/flock.2.html)
keeps catch-up out of the busy controller. Preserve the ordinary pause
using a same-filesystem [atomic rename](https://docs.python.org/3.12/library/os.html#os.rename),
then compare the claimed record and check again for a new pause. Retain
the original state and activation in the private review. Save the checked
timeout approval and invoke the release helper's durable activation clear
last. A [hard link](https://man7.org/linux/man-pages/man2/link.2.html)
can restore a pause without overwriting a later operator stop.

The service has a 600-second ceiling. Wait at most 150 seconds for the
installed timer and the published dashboard status to agree on the next
session. Restore a pause if verification fails. Preserve any interrupted
outcome and inspect before further action. A successful schedule start
still needs the connected evidence below.

126 distinct checks passed across the affected suites, including 23
resume cases. Early fixtures omitted the stopped display adapter and
helper identity, supplied a November receipt to a December session and
omitted the target flag in an assertion. Corrected the fixtures and kept
the checks. Simulated time advanced through one capture, preparation,
one launch and a worker failure that prevented another launch. Tests used
the actual controller, locks, report isolation and dashboard status files
with simulated host boundaries. Local systemd 257 verified the unit syntax.
The implementing engineer reviewed the diff for pause races, budget and
owner checks, evidence preservation, interruptions and duplicate starts.
Host scheduling, provider operation and financial results remain unverified.

## December 28 • step 3, bind the checked daily helper while paused

[The staged review](PAPER_INTRADAY_HOST_20261228.json) confirms
PAUSED_DAILY_CHECKS_PASSED on 247bdcf. The repaired dashboard, account,
backups, stopped reporter, four DEGEN contracts, November timeout and
production image matched. No provider calls ran. The installed controller
is still 93b315c. The old gate names that helper and the pre-migration
owner. Its diagnostic has expired. A regular unit repair rejected a changed
helper, and a bound install rejected an expired check.

Keep runtime 8c2890c and image 592e1c417cbb. A full deployment would
repeat the owner upgrade and reader switch. Changing capacity would leave
the identity mismatch. Use the [one-time handoff](../scripts/paper-daily-handoff.py)
only on explicit operator request. It coordinates the existing release
gate, daily installer and repaired-reader checks. Its own revision has no
runtime role. The gate reads a partial IMAGE_ONLY reference to the checked
image and independently revalidates that receipt and the existing duration.
The prior migration and provider results supply no authority. Rehearse
against a disposable copy of the current owner with the original mounted
read-only. Require all three stores to be ALREADY_MIGRATED. Require fresh
DEGEN inputs on both symbols and one metadata request. OAuth may refresh.
No generation, order, enrollment, account upgrade or endurance run.

Use the installed XNYS calendar with no network or host mounts.
[systemd-run 255](https://www.freedesktop.org/software/systemd/man/255/systemd-run.html)
waits for an immediate service with `--wait`. A dated `--on-calendar`
timer starts only its scheduled service when due. Use one or the other
after saving a private reservation. A separate attempt directory consumes
the request even on lost acknowledgement. Reject a late dispatch, a changed
session, a pending maintenance conflict or insufficient storage. Allow
35 minutes total, including the existing 30-minute gate ceiling.

Hold release and dashboard locks across the handoff. Let the verifier and
installer take their own owner and controller locks. Reacquire the stopped
account locks to compare the original installation, review, holds and
identities before switching. [Git switch](https://git-scm.com/docs/git-switch)
with `--detach` selects the checked revision without advancing a named branch.
Make only the mounted reporter script readable by UID 10001. The installed
helper revalidates the fresh gate. [systemctl 255](https://www.freedesktop.org/software/systemd/man/255/systemctl.html)
enables the existing timer without starting it when `--now` is absent.
Require it enabled and inactive before and after. Keep the original
activation, pause and timeout records. A lost or partial switch requires
inspection. Never replay the installation or restore an account automatically.

342 distinct isolated tests passed with zero failures across ten suites,
including 15 handoff cases. These cover changed evidence, interrupted
installation, the actual gate reuse path, an already migrated copy, clock
boundaries, and a real detached Git switch under umask 077. The implementing
engineer reviewed the diff for lock ownership, recovery, preservation of
accounting and stop conditions. Docker, systemd dispatch and fresh provider
results still require [operator evidence](PAPER_NEXT_SESSION.md).

## December 28 • step 3, verify the paused daily controller

[The repair receipt](PAPER_INTRADAY_HOST_20261228.json) confirms authenticated
stopped records, unchanged workers, matching account and backups, and the
retained reader. The installed controller still uses the old report path.
Its three enrolled families also present a separate problem. With Swing
history enabled the daily regression requested November 9 and November 20
catalogs. The first release qualifies DEGEN on SPY and QQQ only.

Use the existing [session launcher](../scripts/paper-session-start.py)
and [native rollover](../app/mixed/feed_rollover.py) with one same-day
catalog. This removes a second discovery and the separate Swing pre-open
attempt. Rebuilding the runtime or changing enrollment would invalidate
useful qualification or risk changing the account. Extra capacity cannot
restrict strategy eligibility. Manual tools stay available outside daily
operation. No change to costs, risk, clocks, positions or model limits.

The [daily helper](../scripts/paper-daily.py) requires both symbols,
same-day expiration for every candidate and no Scope, Swing simulation,
carry intent or earnings binding. The enrolled [Swing binder](../app/mixed/swing_binding.py)
requires the complete positive-DTE option batch before releasing any
Swing inputs, including stocks. The [collector](../app/mixed/continuous_feed.py)
also needs an explicit Scope binding. Require the corresponding native
blockers at preparation and launch. Preserve the native reviewed hash
checks. Save the expected session receipt, owner configuration and image
before enrollment using the existing synced daily state writer.
[Python 3.12](https://docs.python.org/3.12/library/os.html#os.replace)
provides atomic successful same-filesystem replacement. On restart require
the exact verified enrollment before indicating readiness or dispatching.
A lost reply can reuse the original review. A foreign enrollment stops.

The [host check](../scripts/paper-reader-review.py) uses a
[detached worktree](https://git-scm.com/docs/git-worktree) to test a staged
revision without moving the installed checkout. Reuse the existing image
check with retained entry evidence. The reporter uses its production
read-only mounts, account verification and resource limits. Compare the
stopped publication to the migrated checkpoint and fill count. Keep
stopped records ineligible as current reports. Only replay the retained
catalog into a separate private proposal. Recheck the saved timeout outside
the parent account lease because the stopped auditor takes that lease itself.
Keep the controller, session, display and release locks throughout.
Stop on drift or after 600 seconds. Preserve all holds and receipts.
No installation, broker call, generation, order or repeat endurance run.

320 distinct local tests passed across eight suites. These include 100
daily, scope and isolation cases, 149 reporting cases, 24 reader handoff
cases and 47 image and launcher cases. An initial stopped fixture changed
the signed database after publication. Accounting rejected it. The corrected
fixture stops before publication and retains the negative tamper case.
Separate isolated mounts with the installed package distinguished a signed
stopped publication from a current one. Docker, UID separation and host timing
remain host checks. The implementing engineer reviewed the diff for crash
recovery, mixed receipts, account exclusion, failure paths and unchanged
execution authority. Follow the [operator procedure](PAPER_NEXT_SESSION.md).

## December 28 • connected inputs and paused installation

The [operator's December 28 result](PAPER_INTRADAY_HOST_20261228.json)
confirms the extra five-file backup and PAPER_RELEASE_GATES_PASSED on
8c2890c with helper 93b315c. All three SPY/QQQ DEGEN samples verified.
The single model metadata request authenticated. There were no model
generations or orders. The operator approved the paused installation.
PAUSED_INSTALL_REQUESTED confirms the request only. Preserve the original
clock rejection and the new pass. Never repeat the consumed attempt.

The [reader inspection](PAPER_INTRADAY_HOST_20261228.json) on d869afe
matched the migrated account and both backups. The original reader was
running with zero restarts and no OOM. Neither replacement name existed.
The diagnostic caught ValueError in CREATE_APP at dashboard_projection.py
line 122 after 6.811 seconds. Exit zero means the probe reported the error.
The exact host arguments reproduced it locally. The [published observer](../app/mixed/dashboard_projection.py)
checks the database path against the destination bound into the signed
projection. Both the [dashboard](../scripts/connected-dashboard-host.py)
and [session report](../scripts/paper-session-report.py) used /data for
a publication bound to /exports/connected-price-options-v1. The offline
checks shared a directory path and the Docker fake returned canned success.

Use the publisher's exact allowlisted directory in both consumers.
[Docker bind mounts](https://docs.docker.com/engine/storage/bind-mounts/)
set the absolute container path through dst and support read-only access.
Keep the same two mounts for the dashboard and the same isolated report
mounts. [The never pull policy](https://docs.docker.com/reference/cli/docker/container/run/#set-the-pull-policy---pull)
fails on a missing local image. Neither additional memory nor a longer
timeout can satisfy the path check. Keep the image, permissions, signature,
256 MiB, half CPU and 25-second inspection budget unchanged.

The installer has already changed the account format. Reuse the existing
reader switch and restoration under the [reader review](../scripts/paper-reader-review.py).
The additional checks bind this one switch to the original INSTALL approval,
the stopped migration checkpoint and the exact predecessor. The historical
provider observation grants no new installation. Preserve the activation
and review holds. A [transient service](https://manpages.ubuntu.com/manpages/noble/man1/systemd-run.1.html)
lets systemd manage the switch outside the SSH shell. The separate claim
prevents a second switch after a lost reply. Original evidence stays intact.

Local validation used the installed package and a signed, halted test
publication in isolated Linux mount namespaces. The old alias returned
UNAVAILABLE. The corrected inspect returned SNAPSHOT_READER_READY with
STOPPED_RECORDS. The ASGI client verified anonymous rejection, authenticated
accounting and both HTML views. The report bootstrap verified a fresh
signed publication at the corrected path with no provider calls. This
required the application files copied by Dockerfile.shadow. The synthetic
publisher and reader shared a UID. Docker, systemd, separate host
identities and resource behavior still require host evidence.

270 distinct local tests passed across six suites. The host, recovery,
session and installer suites passed 193 cases and reporting passed 48.
The first dashboard run failed 16 of 29 when pytest imported the source
tree. The release check rejected IMPORT_OUTSIDE_INSTALLED_PACKAGE.
All 29 passed with the installed package and the checkout removed from
pytest's import priority. The installed application files matched the
8c2890c application tree. The implementing engineer reviewed the diff for
mount scope, release identity, concurrency, failed switching and rollback.
See the [operator procedure](PAPER_NEXT_SESSION.md).

The installed helper 93b315c still pins the prior reporter. Qualify and
bind a corrected helper before relying on daily reports.

The [first follow](PAPER_REPORTING_CUTOFF_HOST_20261218.json) failed at three
fills. With the [390-second correction](PAPER_REPORTING_CUTOFF_20261218.md)
the [second follow](PAPER_DURATION_R2_HOST_20261218.json) passed reporting.
The duration worker stopped after 16,645.769 of 21,480 seconds with HTTP
503 and `STORED_EVIDENCE_UNAVAILABLE`. The [retained read](PAPER_DURATION_R2_READER_HOST_20261218.json)
verifies five prior round trips and a later flat display. CPU and memory
counters describe the container as a whole. No terminal promotion.

Two [controlled comparisons](PAPER_READER_CONTENTION_20261218.md)
reproduced the error locally under shared Python load and preserved
verified responses under separate-process load. The revised activity
fixture separates both authenticated reads and financial reporting from
the owner. The [server comparison](PAPER_READER_CONTENTION_HOST_20261218.json)
met the decision criterion on the original terminal display. Both
continuous shared loads failed the stored read. Both split controls
verified in under 0.8 seconds. The original exception remains unknown.

The [R3 controller](PAPER_READER_FOLLOW_20261218.md) ran after the
[scheduled delay](PAPER_READER_R3_SCHEDULED_HOST_20261218.json).
[December 19 results](PAPER_DURATION_R3_HOST_20261219.json) show verified
reporting and a complete duration workload. The worker recorded all 72
decisions and six flat round trips. The independent verifier failed.
The [stopped diagnosis](PAPER_DURATION_R3_VERIFIER_HOST_20261220.json)
confirms one failed flat-accounting assertion. The terminal digest and
three file hashes matched. Preserve the worker,
verifier, logs and all earlier attempts. The [accounting check](PAPER_STOPPED_ACCOUNTING_HOST_20261220.json)
reproduced the failure. All 12 approval replays finished. SQLite
interrupted a later model-cost lookup. The warm diagnostic showed
zero open positions and 12 fills. It cannot qualify duration.
The [revised stopped verifier](PAPER_COST_AUDIT_20261220.md) has now
[verified R3 duration](PAPER_COST_AUDIT_HOST_20261220.json) on the original
image. All 66 charges matched. The account read took 0.655416 seconds.
Retain this separate proof and the original failed controller.

The [December 21 host result](PAPER_OFFLINE_RELEASE_HOST_20261221.json)
confirms all three [offline release checks](PAPER_OFFLINE_RELEASE_20261220.md).
The stopped duration matched. Production image verification passed.
The migration rehearsal and independent audit passed on a disposable
copy of the original read-only PAPER owner. These results remain evidence
for the original runtime only.

The [local review](PAPER_ACCESS_REVIEW_20261221.md) returned
[matching observations](PAPER_ACCESS_REVIEW_HOST_20261221.json).
The operator reports sole access and probable SSH keys. Historical
password reuse remains unknown. Address any suspected unexpected access
or ongoing reuse before proceeding. The [host receipt](PAPER_PROVIDER_R3_SCHEDULED_HOST_20261221.json)
confirms a single [provider check](PAPER_PROVIDER_R3_20261221.md) scheduled
with ce1a0bc for December 21 at 10:05 a.m. Eastern. The operator requested
[advance backup and installation preparation](PAPER_R3_INSTALL_20261221.md).
The operator confirmed a private five-file backup and verified its
bytes and integrity. The reservation ran. At catalog validation,
the [saved provider result](PAPER_SCHEMA_HOST_20261221.json) shows
`SchemaContractChanged` and zero completed market reads. The installation
window never opened. Keep the backup and the blocked gate intact.
The review hold stays in place, daily PAPER stays paused and LIVE stays off.

The [reader repair](PAPER_SCHEMA_20261221.md) changes application bytes.
The [operator's saved-schema replay](PAPER_SCHEMA_REPLAY_HOST_20261221.json)
passed at 15:11 New York on 8c2890c and image 592e1c417cbb. Keep this image.
The 8 GiB history/recovery forecast was short by 116,879,360 bytes.
Keep that stage blocked until its full forecast passes. The
[short provider diagnostic](PAPER_SCHEMA_PROVIDER_20261221.md) has its own
3 GiB forecast. The [15:56 request](PAPER_SCHEMA_WINDOW_HOST_20261221.json)
missed the cutoff and made no provider call. The deficit for the longer
run grew to 140,095,488 bytes. The [December 22 result](PAPER_MAPPING_HOST_20261222.json)
supersedes the timer instructions. After two usable samples, the third
option read returned `NATIVE_MAPPING_REJECTED` with `ValueError`.
The [replay](PAPER_MAPPING_20261222.md) found a future option timestamp
at both receipt and check. Keep the rejection and the strict receipt
rule. Two of four sample 3 options were ahead by up to 411 ms, without
evidence of a local step during the reads. No application change is
justified. Do not repeat this provider attempt. The longer run then lacked
222,875,648 bytes. One eligible build cache record was estimated at
437,600,000 bytes. The approved single-record request on ff6059f
returned STILL_PRESENT. The deficit rose to 223,248,384 bytes. No
candidate started. Preserve that claim. The [inspection](PAPER_MAPPING_HOST_20261222.json)
on b5c963d found four dependent records. The five together have an
estimated 444,883,310 bytes against a 223,420,416-byte deficit.
The [2ba6ebf launch result](PAPER_MAPPING_HOST_20261222.json) confirms
no matching records remained. The measured 352,628,736-byte increase
covered the actual 223,637,504-byte gap. [Candidate uqox5ypm](PAPER_SCHEMA_PASSED_HOST_20261222.json)
passed all three bounded stages. Preserve the receipts and use the same
image. [The single reporting cleanup](PAPER_SCHEMA_CANDIDATE_20261222.md)
stopped with seven records remaining. Do not retry it. The immediate
measurement was 431,542,272 bytes short of 8 GiB. The [23:38 recheck](PAPER_SCHEMA_PASSED_HOST_20261222.json)
confirmed a 434,159,616-byte deficit on the root filesystem. Stop cache
work and unchanged probes. The operator attached a [separate volume](PAPER_SCHEMA_CANDIDATE_20261222.md).
The [December 24 launch](PAPER_SWITCH_HOST_20261224.json) confirms the switch,
preserved original and offline start. The [terminal follow](PAPER_FOLLOW_HOST_20261224.json)
passed reporting and duration with both independent readers. The offline release
controller checked the production image and copied migration. The old R3 entry point is bound to a different
duration with a separate cost audit. The new entry checks the retained
follow, stage results and both stopped hashes before using the same
reservation, release checks and reconnect logic. Keep the image pinned.
No repeated soak or provider access in this step.
Require reporting, duration, production image, migration and fresh provider
proofs on that same image before any paused installation.

The implementing engineer reviewed proof binding, existing reservation
and lock behavior, failure handling, and the provider boundary. The
367 fixed runtime input files matched 8c2890c. An initial isolated
import test detected an outdated local installation. With a fresh
noneditable install of this source, 156 release, image, migration and
follow tests passed with warnings treated as errors. This includes
eight new admission cases and real isolated imports. Docker and service
operations use test doubles. Ruff reported the same three pre-existing
findings. The [server result](PAPER_OFFLINE_RELEASE_HOST_20261225.json)
now verifies duration, production image and copied migration. Both
duration hashes match the December 24 follow.

### December 28 intraday decision

The server reported `OUTSIDE_RESERVATION_WINDOW` from 68a6758 after
12:53 Eastern. The SSH invocation came after the fixed morning window.
An earlier status reported NOT_SCHEDULED. This failure precedes the
reservation and provider reads. Server capacity and the December 22
option timestamp cannot explain it. The morning trigger stays closed.

Reuse the [existing late-operator timer](PAPER_PROVIDER_R3_20261221.md)
only on this date and only if the same claim is absent. The installed
XNYS calendar returned 14:30–21:00 UTC for December 28, consistent with
[NYSE hours](https://www.nyse.com/trade/hours-calendars). At 12:53:20 ET
in the regression fixture, systemd-analyze resolved the 30-second lead
to 17:53:50 UTC. [Ubuntu systemd-run](https://manpages.ubuntu.com/manpages/noble/man1/systemd-run.1.html)
starts the timer first. Bind the scheduled time to the dispatcher and
check the reservation again against the acknowledgment retained on root.
Allow at most five minutes to dispatch, ending by 15:25. Fail closed on
a missed wake, changed receipt, mount, maintenance or capacity failure.
Keep the real exchange window, strict quote clocks, three original samples
and single model metadata limit. No automatic retry.

The [stopped backup and interactive review](PAPER_R3_INSTALL_20261221.md)
now run in the same terminal under a separate root directory. Finish the
backup first to avoid consuming the five-minute freshness budget on phone
round trips. [SQLite](https://www.sqlite.org/howtocorrupt.html#_backup_or_restore_while_a_transaction_is_active)
permits a file copy while transactions are stopped. Keep the exclusive
lease, refuse journals, compare source identities and verify the copies.
Only a fresh result and explicit terminal approval can dispatch the
existing paused installer. Keep 93b315c, 8c2890c and the original image.
No automatic migration, resume or LIVE change. [Operator procedure](PAPER_NEXT_SESSION.md).

The implementing engineer reviewed the diff for duplicate or uncertain
claims, clock changes, locks, mount loss, identity checks, redaction and
recovery. The original scheduler lacked the intraday follow option. The
first combined fixture set simulated root only at the outer CLI. The
corrected fixture models both CLIs and leaves SQLite ownership checks intact.
On Python 3.12 with warnings as errors, 374 tests and 13 subtests passed
in the ordinary workspace. The remaining activation interlock test rejected
a non-root file and passed in an isolated root user namespace without a
code change. Both disposable migration mount cases passed. A separate
pseudo-terminal check discarded queued input and distinguished decline
from explicit approval. Ruff reported the same 16 pre-existing findings.
The Docker, service and provider interactions were simulated. No server
backup, provider success or installation is established by local tests.

### Original December 28 morning window

The [NYSE calendar](https://www.nyse.com/trade/hours-calendars) lists
Christmas as closed. The installed XNYS calendar returned December 28
as the next session, 14:30 to 21:00 UTC. The [existing scheduler](../scripts/paper-r3-provider.py)
uses a [transient calendar timer](https://manpages.ubuntu.com/manpages/noble/man1/systemd-run.1.html).
Local systemd-analyze calendar resolved Monday 10:05 New York to
15:05 UTC. An acknowledgment establishes scheduling only.

Reuse the [one-attempt protocol](PAPER_PROVIDER_R3_20261221.md) in an
isolated scheduler instance for the verified December 24 follow. The
historical instance remains pinned to its original session. Recheck
the volume, access posture, original release helper and receipts before
handoff. Allow dispatch only from 10:05 until 10:10 New York. A missed
window, missing mount or evidence change stops this attempt. Keep the
strict source clock rule and require three usable DEGEN samples, their
offline replay and at most one model metadata lookup. The reader may
refresh staged OAuth. No order, generation, deployment or resume.
[Operator procedure](PAPER_NEXT_SESSION.md).

The implementing engineer reviewed the date binding, duplicate claims,
mount loss, redaction and release reuse. The first new boundary test
left the fake clock after the deadline. Resetting the fixture to the
reservation opening fixed it without extending the window. On Python
3.12, 285 tests and 13 subtests passed with warnings as errors. Systemd,
Docker and external requests were simulated. Ruff reported the same
three pre-existing findings. No provider or backup result is implied.

### Prior sequence through the failed follow

Acceptance remains a complete session with reconciled trades, adequate operating
margin and demonstrated recovery from expected failures. Feature additions and
strategy tuning remain frozen. The previous `d2bbcb7` duration failure remains
failed; its six recorded round trips did not qualify elapsed duration or stopped
accounting. [Retained result](PAPER_DURATION_FAILURE_HOST_20261215.json).

The [first attempt](PAPER_COMBINED_HOST_20261216.json) on `0126433` completed
the accelerated financial workload, then the parent failed to import
`soak_memory`. The server log confirmed that failure. The
[pinned retry](PAPER_RECOVERY_MEMORY_HOST_20261216.json) with harness `898963b`
reached verified flat accounting and recorded peak memory. The checker then
failed to find `/workload/paper-soak-host.py` before either recovery case.
The independent margin failure was 11.21% headroom against 20% required.
Preserve `trade-bot-candidate-wo6jkjco`, `trade-bot-recovery-check-8jhxpi2p`,
`trade-bot-candidate-fslrvcy6` and `trade-bot-recovery-check-t62go52u`.

The [third host attempt](PAPER_PREPARATION_HOST_20261217.json) used
[harness](PAPER_RECOVERY_MEMORY_20261216.md) `d5c1181` with runtime
`0126433ae39f4e960718caf771af5f3d63afe969` and image
`sha256:ac2738fce3ec56a41743985993341162c3371480d4a59a764fff3f99bca48cec`.
It stopped at the 20% margin check before trading, with 15.68% headroom.
Preserve `trade-bot-candidate-7g8es9kl` and `trade-bot-recovery-check-_6xuy8vn`.
The [matched offline check](PAPER_PREPARATION_20261217.md) supports separating
seeding from stopped migration. It cannot qualify the target.
Keep one cumulative cgroup peak, the 1,200-second aggregate financial budget,
2 CPU/2 GiB and the full workload. No unchanged retry or duration launch.
[Storage preflight](PAPER_STORAGE_20261217.md) checks the remaining bounded
work before each stage. Do not count any cleanup savings. The
[local lifecycle](PAPER_PREPARATION_20261217.md#full-size-offline-follow-up-failed)
missed read and entry margins and preserved an uncertain reservation across
restart. Retain those failures alongside the earlier successful local case.
The [fourth host attempt](PAPER_SPLIT_RECOVERY_HOST_20261217.json) confirms
the same image on harness `65cebcf`. The financial fixture completed six
round trips with verified flat accounting. Peak headroom was 30.91% through
the stop. CALL failed with `UNEXPECTED_LIFECYCLE_PROCESS_EXIT`. Preserve
`trade-bot-candidate-7ujqcjsv` and `trade-bot-recovery-check-evm004a1`.
The [trade child](PAPER_CALL_PUBLICATION_HOST_20261217.json) exited 1 on
the first live report. A [controlled delay](PAPER_CALL_PUBLICATION_20261217.md)
reproduced the prepared display race. Keep the original runtime and image.
The revised diagnostic requires a verified first current report before 30
seconds and rejects any stopped replacement. With harness `4555787`,
[both full local recovery cases](PAPER_CALL_PUBLICATION_20261217.md#full-continuous-recovery)
passed once with verified flat accounting. These isolated runs cannot
qualify the image, host margin or concurrent reporting.

The [fifth host run](PAPER_PUBLICATION_PASSED_HOST_20261217.json)
passed all three bounded stages on the requested image. The earlier
[PUT preparation observation](PAPER_PUBLICATION_RUNNING_HOST_20261217.json)
is superseded by this stopped result. Reader `e702795` rechecked history,
both recoveries, single entry and the three repeat trials. Preserve
`trade-bot-candidate-txlcy3pb`, all linked receipts and earlier failures.
Do not rebuild or replay this candidate.

The first follow attempted two scheduled slots in 335 seconds using
the same runtime and image. Preserve the [narrow cutoff margin](PAPER_ENTRY_MARGINS_20261217.md)
as a diagnostic comparison. Only a verified reporting pass may lead
to duration with the identical reporting harness. The [storage forecast](PAPER_REPORTING_FORECAST_HOST_20261217.json)
fit at the time of the check. Recheck capacity before each handoff.
The [operator observation](PAPER_UPGRADE_WINDOW_HOST_20261217.json) placed
an Ubuntu upgrade inside the intended uninterrupted window. The subsequent
[prelaunch check](PAPER_CONFIGDRIVE_HOST_20261217.json) stopped before
reservation or activation. The [authentication review](PAPER_CONFIGDRIVE_AUTH_HOST_20261218.json)
supports resuming isolated offline qualification. The [December 18 launch](PAPER_OFFLINE_FOLLOW_START_HOST_20261218.json)
confirms STARTED with no delay. That reservation failed in reporting. Keep OS maintenance and the daily
scheduler unchanged. Preserve the bounded run and failed reservation.
The [offline controller](PAPER_OFFLINE_FOLLOW_20261217.md#avoiding-an-upgrade-during-qualification) at `7d618dd`
keeps those two workloads together without scheduling a provider or
starting a release gate. It is fixture verified. After a fresh host
verification of both, reuse the stopped duration for the separate
production-image, copied-account migration and authentic-input gates.

Require all combined operating-margin checks, at least 20% cgroup memory headroom
with no max/OOM events, both CALL/PUT recovery cases, single entry and repeated
entry on that same image. The controller must stop at the first failure. Only then
proceed through reporting, uninterrupted 21,480-second duration, copied-account
migration and authentic-provider gates. Strategy/provider qualification stays
separate from synthetic lifecycle proof. Preserve the original account, enrollment,
$1,000 PAPER bankroll, $1 daily/$5 total AI budgets, timer, review hold and deployment.
Qualification does not authorize deployment, daily PAPER resumption or LIVE.

The agreed execution order within the milestones below remains in force.

1. Close the interruption. The host verified effective configuration and signal
   handling with the disposable probe. The follow controller rechecked all three
   bounded stages. Preserve that evidence under the original runtime and image.
2. Review the complete path for completion/accounting defects: startup, inputs,
   decisions, execution, reporting, recovery and shutdown. Maintain focused
   reproductions for known failures; a broad audit without a concrete finding is
   not a reason to delay a representative run.
3. Exercise the whole session's functional boundaries quickly, including repeated
   trades, retained history, unknown acceptance, cutoff and cold reconciliation.
   Accelerated checks prove logic, not sustained resource or operational behavior.
4. Freeze one image/configuration and complete its declared duration through the
   existing gates. Automatically retain phase/evidence paths and first failure.
   Reuse matching successful evidence; never transfer a pass to changed bytes.
5. Complete authentic-provider release checks, then the separately controlled
   connected PAPER handoff. Record decisions, trades, costs, legitimate HOLDs and
   failures before tuning. Live funding/orders remain a later user decision.

Completion means the declared session finishes without manual repair, all decision
slots are accounted for, trade records reconcile, and no unresolved order is
hidden by shutdown. Controlled lifecycle fixtures require their planned trades;
authentic sessions may legitimately HOLD. If a failure survives its targeted
repair, stop qualification and reassess that design. Rebuilding unchanged code,
extending timeouts without evidence, or counting partial passes as completion is
not progress against this acceptance result. This consolidates the user's current
direction into this work order; it does not create a separate SOP or waive gates.

The older `fd36022` image passed [bounded recovery/entry checks](PAPER_ENTRY_HISTORY_HOST_20261207.json)
and the [reporting check](PAPER_REPORTING_HOST_20261207.json). Its subsequent
[duration failed](PAPER_DURATION_FAILURE_HOST_20261209.json) after 65 minutes:
one completed round trip, then missing scheduled activity. The release controller
stopped at that prerequisite; production-image, migration and authentic-provider
checks did not run. Daily PAPER remains paused.

The [December 9 repair](PAPER_DURATION_REPAIR_20261209.md) records the new reason
for fresh qualification: flat synthetic history removed later setups, and a
whole-session reproduction exposed a stock-source exception at the entry cutoff.
The repaired path preserves native admission and risk rules. It also corrects
CPU-dependent duration labeling and checks the fixture's later scheduled inputs
before a measured run. [Installed validation](PAPER_DURATION_REPAIR_VALIDATION_20261209.json)
distinguishes the accelerated functional session from actual continuous elapsed
workload and host proof.

That December 9 application change required a new immutable image and fresh step 2
host qualification. The subsequent `d2bbcb7` image passed bounded and short
activity checks but [failed duration](PAPER_DURATION_FAILURE_HOST_20261215.json).
The publisher and cold-reader repair on `0126433` now has its own bounded
pass. It still needs reporting and duration before a
[release-gate attempt](PAPER_RELEASE_GATES_20261207.md).
Retain older passes under their original identity; never transfer them to new
application bytes. Do not retry the failed duration or release controller unchanged.
This is a targeted correction within the approved sequence, not a new work order.
No original account, enrollment, model budget, timer or review hold is changed.

The earlier failed [supplied host preflight](PAPER_PREFLIGHT_HOST_20261207.json) is the
`2f4f620` preflight: current window, catalog and input checks passed; full history
committed in 632.79 seconds; CALL then failed with an inner `TimeoutError` after
193.45 trading seconds. This is before the 720-second outer trading deadline.
The supplied traceback identifies `REPORT_SOURCE_COPY_DEADLINE` in the test
observer. The [correction](PAPER_LIVE_REPORTING_20261207.md) uses the production
published view for live reporting and retains a mandatory full audit after
shutdown. Installed regression checks pass. The single loaded local CALL completed
two round trips and 21 live reads, then timed out during the third native acceptance
with 1.06 seconds remaining at spawn. Its full stopped report and cold integrity
check are retained, but neither makes the failed lifecycle pass. Original entry
deadlines remain. Preserve its image and evidence, the original account, timer and
review hold. LIVE remains disabled.

Implementation progress: [runtime packet storage](PAPER_PACKET_HISTORY_20261205.md)
completes the first lossless receipt/payload separation in step 1A. Native readers,
exports and reports support it; every historical byte remains under the full
restore checks. The finite local comparison reduces duplicated scan cost but does
not complete bounded working state or qualify a host trading deadline. Step 1B's
DEGEN read path now has a [bounded native input check](PAPER_INPUT_READINESS_20261206.md)
with retained attempts, original clocks and explicit failure stages. The December 7
operator status reports its first `INPUTS_OBSERVED`; the individual sample reports
have not been supplied, and sustained freshness remains unverified. The ordered
milestones and completion criteria below are unchanged.

The earlier [December 7 preflight](PAPER_PREFLIGHT_20261207.md) provided an operator
handoff: one production image, a current calendar/catalog/input check first, then
the explicit checkpoint profile through both loaded recovery cases. It stops at
the first unavailable prerequisite. Its 245 installed-code checks pass; this is
not connected acceptance. The subsequent host run failed despite matching
application bytes and runtime pins. That failure takes precedence over the local
passes when judging server readiness. The reporting and entry-history repairs now
pass both loaded local cases and all three bounded host stages. Continue with
duration and release mechanisms. The daily controller and older duration harness
now use published live reads with a full audit after shutdown. Their newer
scripts/fixtures require an explicitly bound, validated harness in later host
qualification; the current retained candidate does not exercise these edits.
A dependable loop remains the priority over tuning.

The [row-checkpoint write protocol](PAPER_ROW_CHECKPOINT_20261207.md) now removes
repeated full-journal scans from a continuously verified writer after explicit
stopped migration on copies. Full open/recovery verification and every native
financial row remain. The initial installed 497-check regression and finite
comparison pass; the final reporting revision passes 180 affected installed checks (one privilege-dependent
skip). Loaded local CALL and PUT now each complete three round trips, both forced
crash recoveries, exact final accounting and a full cold restore verification
with 2,500 native inputs per table and 10,000 added flat snapshots. These are
installed-package/two-CPU results on local tmpfs, not Docker/host-disk evidence.
This closes the write-fence implementation portion of 1A, not order-history capacity or host
qualification. Financial reducers still consume retained trade history. No
release gate, deadline or operator boundary changes.

## Outcome

Deliver a small, dependable PAPER release that produces usable trade records for
evaluation and tuning, followed by a closely monitored live research pilot funded
with approximately $200. Broader production follows only after separate operational
and economic acceptance. This plan authorizes engineering work, not live funding,
order execution or activation.

The first PAPER release qualifies one existing strategy and a small declared
universe through the complete execution loop. Select the existing strategy using
authentic input coverage and implementation readiness; record the choice and
configuration before evaluation. Completing every strategy family or polishing
the dashboard is not a prerequisite. Reuse the existing journal and reporting
system, retaining the operator information needed to understand and halt trading.
Do not silently change the original account's enrollment to obtain this scope.

Original fresh provider data, eligible decisions, deterministic admission,
durable simulated execution, independent protection and accurate accounting and
recovery remain mandatory. A legitimate HOLD day is allowed. Connected operation,
trading lifecycle correctness and strategy economics are distinct outcomes.

## Ordered work

| Order | Deliverable | Completion evidence |
| --- | --- | --- |
| 1A — immediate | Bound financial-history work | Explicit active-state/history consumer map, versioned checkpoint/migration design and preserved tamper/rollback/accounting semantics. Keep current integrity checks until replacement equivalence is demonstrated on copies. The telemetry split and read-only screening do not remove these scans. Do not add another cache or increase active deadlines. |
| 1B — alongside 1A | Establish real-data feasibility early | Short, bounded checks of authentic required inputs, original timestamps, identity and read latency for the proposed first strategy/universe. Resolve SDK/protocol or entitlement blockers before expensive qualification. Continue independent offline work while host-only evidence is pending. Fixtures cannot establish connected feasibility; early checks do not replace sustained freshness acceptance. |
| 2 | Qualify the loaded trading lifecycle | Repeated original-deadline entries, protective exits and uncertain-order recovery on one owner at representative retained history, with concurrent publication/reporting. Verify no duplicate submits or financial effects across restarts. Record supported capacity, elapsed time and failures on the exact immutable artifact before another long host run. |
| 3 | Complete release gates and PAPER handoff | Implement the currently refused duration/full-release gates using matching artifact/configuration/workload receipts and terminal verification. Duration tests accumulation and repeated activity. Complete verified backup/migration/install and essential operator-state checks before reviewed PAPER resume. Preserve the original account and unresolved outcomes; do not rebuild between qualification and promotion. |
| 4 | Operate one strategy in connected PAPER | Demonstrate authentic fresh inputs, legitimate decisions, simulated entries/fills/exits, reconciled cash/positions/costs, restart recovery and a complete journal. Meet the connected acceptance conditions below. Running services alone are not completion. |
| 5 | Evaluate and tune reproducibly | Freeze strategy/configuration versions, retain every attempted version and evaluate net outcomes with complete denominators. Make one justified change at a time and evaluate on subsequent untouched data. Use a separate approximately $200 PAPER configuration to test the intended pilot's sizing and costs while preserving the original $1,000 account. |
| 6 — later, explicitly activated | Closely monitored approximately $200 live research pilot | Verify the actual broker execution path, account permissions, order/recovery behavior, explicit per-trade/day/total loss caps, independent alerts and tested halt/reconciliation. Match the reviewed PAPER configuration and record real versus simulated execution. Funding is not a per-trade loss allowance; live activation remains a separate user decision. |
| 7 — separate decision | Broader production | Credible held-out economics after all costs, acceptable drawdown and sustained operational evidence, followed by a reviewed production/scale decision. Neither a PAPER pass nor a small live pilot proves profitability or authorizes automatic scaling. |

Steps 1A and 1B proceed alongside each other; later dependent steps do not skip
their prerequisites. R3 duration, image and copied migration passed on the host.
The December 28 provider gate passed. The repaired reader and the new
paused controller installation are verified. The schedule resumed. Review the first connected session. Full acceptance still requires the conditions below.
Each additional strategy requires its own input, lifecycle and economic evidence.

## Required trade and decision record

Use the existing journal/reporting path to preserve original inputs and timestamps,
source identity, strategy/configuration version, decision rationale and risk checks;
intended orders versus simulated fills, execution assumptions, position changes,
exit reasons and reconciled cash; and net P&L, drawdown, transaction and model costs.
Report data/host costs separately where allocated. Retain HOLDs, rejections, missing
inputs, missed slots, failures and unresolved outcomes so apparent performance
cannot hide gaps. Live evaluation must additionally retain actual broker receipts
and execution differences. Do not replace missing evidence with invented fills.

Keep lifecycle proof and economic evaluation separate. Freeze development,
validation and untouched evaluation periods/configurations before comparison.
Do not tune against the same evaluation period repeatedly or require trades when
the strategy correctly stays in cash. An unaffordable contract remains ineligible;
the $200 cohort must not be topped up silently to manufacture an eligible trade.

The [December 20 research suggestions](https://x.com/rvaniaaaa/status/2134757615788052847)
include [PyBroker walk-forward analysis](https://www.pybroker.com/en/latest/notebooks/6.%20Training%20a%20Model.html).
For the later economic review, consider its chronological train/test
windows with a gap covering the prediction horizon. Keep the final
sessions untouched. Replay original SPY and QQQ option quotes and costs
using our own execution assumptions. Count skipped trades and HOLDs.
This is a research reference only. No dependency or trading change.

### December 21 research references for later evaluation

The strategy freeze stays in place. Keep the original strategy as the
baseline and use the existing decision records for later comparisons.

- [Roan's post](https://x.com/RohOnChain/status/2134718401088295204)
  links to a [research workflow](https://www.teapawt.org/RohOnChain/article/2131731044215013816).
  Keep a trial log with the predeclared rule, dataset and time split,
  available inputs at decision time, code and configuration identity,
  costs, outcomes and every failed or discarded variation. Include the
  number tried when evaluating the winner. [Harvey, Liu and Zhu](https://www.nber.org/papers/w20592)
  explain why repeated selection changes the evidence required. No universal
  cutoff is assumed for intraday options.
- [Davidd Tech's indicator post](https://x.com/DaviddDotTech/status/2134585851741151353)
  raises a testable question. Does adding a single feature improve net
  results under the same SPY/QQQ quotes, eligible contracts, sizing and
  fill assumptions? Compare each proposed change with the frozen baseline.
  Count lost coverage and drawdown as well as returns. The operator has
  now supplied all eight pages, summarized below. [Novy-Marx](https://www.nber.org/papers/w21329) examines
  the selection bias in combining many candidate signals.
- The [xv0idde link](https://x.com/xv0idde/status/2134699960352305324)
  could not be matched conclusively to the [public author feed](https://www.sotwe.com/xv0idde).
  The related trading-desk example suggests a useful reporting check.
  Group blocked proposals by the actual deterministic veto reason,
  separate them from strategy HOLDs and missing observations, and show
  each count against all decision slots. A veto has no realized P&L.
  Do not credit hypothetical avoided losses or infer execution quality
  from claimed wallet returns.

#### Operator-supplied slides • December 21

The 18 uploads contain 17 distinct pages. The trading-desk set repeats
page 7 and omits page 8. Treat the illustrated rules as hypotheses.
None of the quoted performance figures establishes an edge for DEGEN.

**Use now.** Separate research from deterministic risk and execution.
Retain rejected, missed and failed attempts with the same attention as
successes. The [R3 handoff](PAPER_PROVIDER_R3_20261221.md) consumes a
reservation before calling the release helper and preserves uncertain
outcomes without blind retries. A scheduled check, a usable quote, a
valid decision, a veto and a simulated fill each require distinct evidence.

**Test later.** The [existing strategy](../app/options/degen.py) already
uses the opening range, VWAP, volume and completed five- and fifteen-minute
structure. Start with separate ADX and band-width labels on saved
underlying bars. Compare trend continuation, pullback and failed-break
reversal separately. Measure missing labels and the performance of the
unchanged strategy on both sides of each proposed filter before testing
a veto. Preserve the baseline, stop rules and original slot denominator.

| Idea from the slides | Possible offline comparison |
| --- | --- |
| ADX from DMI(14,14) | Label trend strength above 25. Record the smoothing seed and unavailable warmup bars. A directionless strength measure may affect reversal and continuation differently. |
| Bollinger width (20,2) | Compare normalized width with its own 20-bar mean. Above average and increasing are distinct conditions. With complete windows and a session reset, the first comparison requires 39 five-minute bars, at 12:45 p.m. ET after a 9:30 open. Preserve the missing morning observations. |
| McGinley Dynamic (14) | Compare price side plus slope alignment with an EMA control on the same data. Retain mixed cases. |
| Supertrend (10,3) | Test whether direction agreement adds information beyond the current gates. Shared price inputs can duplicate existing confirmation. |
| RSI (14) | Compare momentum above and below 50 as labels only. No universal reversal or exit at 70 or 30. |
| ATR (14) | Record underlying volatility. Reject direct use of a 1.5 ATR stock-price distance or a crypto sizing formula as option loss limits. Preserve contract affordability, premium, multiplier, spread and expiry constraints. |
| Donchian exit (20) | Exclude the signal bar from the prior 20 extremes. A 100-minute lookback could be slow for same-day options. Existing protection and forced exits remain authoritative. |

For each trial, record the hypothesis, rules, version, all failed variants
and original quotes and timestamps. Compare net results, trade count,
HOLDs, vetoes, missing slots, drawdown and spread or slippage sensitivity
on later untouched dates. Use realistic option bid and ask prices, fees
and model costs. If tested, use two consecutive regime labels only for
research. Never delay protection. Check stress coverage for price gaps,
stale feeds, duplicate requests, missed exits, API timeouts, time-zone
mistakes and partial fills. Whole-fill simulations cannot prove recovery
of a real partial fill.

**Discard as defaults.** No autonomous strategy promotion, round-the-clock
execution, nightly self-editing, universal statistical cutoff, automatic
four-week graduation or fixed live allocation. No dependency, strategy,
limit or trading authority changes.

#### Research tools and prior-session context

The [20-repository list](https://x.com/ludoonchart/status/2134800401102966952)
covers validation, storage, analytics, dashboards and agents. Keep the
existing Pydantic checks and explicit rejection reasons. Consider DataFusion
only if a measured offline historical scan warrants a comparison. No new
server dependencies or changes to the release.

The [strategy collection](https://github.com/ThewindMom/151-trading-strategies/tree/cf296c8e5fdefa7e4557781eba931258c02cbc61)
advertises 68 non-options strategies. Two descriptive features could be
tested separately on the underlying after the freeze. Use the previous
completed regular session known at each decision time.

- [Internal bar strength](https://github.com/ThewindMom/151-trading-strategies/blob/cf296c8e5fdefa7e4557781eba931258c02cbc61/src/strategies/etfs/mean_reversion.py)
  locates the prior close within that session's range using
  `(close - low) / (high - low)`. Mark a missing or zero range unavailable.
  Never use the current day's eventual extremes or close.
- [Pivot](https://github.com/ThewindMom/151-trading-strategies/blob/cf296c8e5fdefa7e4557781eba931258c02cbc61/src/strategies/stocks/support_resistance.py)
  uses `(high + low + close) / 3`. Record the underlying's signed distance
  from that pivot. Keep missing inputs unavailable.

Compare continuation and failed-break reversal outcomes separately on
untouched dates with the same option quotes and costs. The collection's
[channel](https://github.com/ThewindMom/151-trading-strategies/blob/cf296c8e5fdefa7e4557781eba931258c02cbc61/src/strategies/stocks/channel.py)
includes the latest price and fades the boundary. The proposed Donchian
exit above uses only previous bars for its boundary. Keep the trials separate.

For an offline affordability check, preserve the original contract selection
and count otherwise eligible proposals that could fund one contract after
adverse tick rounding, both fee reserves and all existing risk limits.
Report that count over all otherwise eligible proposals. Also report all
slots, HOLDs and stale or missing quotes separately. A synthetic threshold
alone cannot establish how frequently a contract would fit.

## Current evidence and boundaries

The [hardening review](ENGINEERING_HARDENING_20261205.md) records the current code
fixes and [validation](ENGINEERING_HARDENING_VALIDATION_20261205.json). These are
local engineering results, not deployment approval or connected acceptance.

Earlier host results remain evidence under their exact artifacts:
[short entry/repeat](PAPER_ENTRY_SERIES_HOST_20261203.json),
[continuous recovery without the later retained-history workload](PAPER_RECOVERY_HOST_20261203.json),
[copy-only migration rehearsal](PAPER_MIGRATION_HOST_20261203.json), and
[catalog/schema captures that were not trading-ready](PAPER_PROVIDER_HOST_20261203.json).
The [retained-history entry failure](PAPER_HISTORY_ENTRY_FAILURE_20261204.json)
and [later preparation timeout](PAPER_SETUP_TIMEOUT_HOST_20261204.json) remain
failed. None qualifies the December 5 changed runtime.

Host resize and saved SHADOW health observations are complete; do not request the
same inventory again or clear either retained halt. The current selected worker
profile remains 2 CPU/2 GiB, with the original capital/model/risk settings. Capacity
changes must be supported by workload evidence. Source work, dependency research
and reversible offline tests remain authorized without repeated operator questions.

## Evidence and stop conditions

Every substantial work item has a short decision record: failed observable,
artifact/config, official versioned reference, alternatives, hypothesis and
falsifier, representative check and measured result. Review the completed diff
for correctness and complexity before publishing it. Test relevant invariants and
failure recovery; a large passing test count cannot close an untested workload.
Start with the smallest representative reproducing check, then the required
broader gates. Reuse immutable artifacts and valid completed evidence when its
inputs remain unchanged; invalidate evidence explicitly when the change affects
its guarantee. Every experiment must state the decision it can change, bounded
cost/duration, success and stop conditions, and retained result. Do not rerun the
full suite for documentation-only changes or begin another open-ended audit.

The existing targets include original strict quote/plan deadlines, no ambiguous
resubmission or duplicate accounting, protection independent of entry/model work,
p95 source-quote age at admission at most five seconds with an adequate declared
sample plan, and accounting for every scheduled decision slot. Measure acceptance
age separately. Full-session operation must include actual evaluation, not only a
running container or an active timer. The previous proposed connected scan target
is 99% after warmup; retain all outages in the report denominator. Two consecutive
scheduled sessions without manual repair are the existing operational acceptance
target, not a profitability claim; a connected entry/exit remains a separate gate.

A single or three short passes do not establish a latency percentile. The existing
2x spawn-budget heuristic and zero-memory-max-event rule are diagnostic constraints
under review; they are not calibrated release SLOs. Do not relabel failed historic
runs after changing a test criterion.

Stop a qualification run on its declared failure and retain the result. Repeat
unchanged code only for a predeclared variability/causality experiment. New resource
settings are a separate measured candidate. Authentication/host limitations are
reported explicitly; never fabricate connected evidence or claim remote execution.

## January 1 — stopped report capacity repair

The December 31 worker exited zero, but on January 1 its daily close still
returned STOPPED_REPORT_REQUIRED (day_done=false, attention_set=false,
CURRENT_SESSION_REPORT). The active timer repeatedly reported FAILED with
CalledProcessError. The exact installed reporter returned
REPORT_SOURCE_COPY_CAPACITY. The collector was 594,173,952 bytes, over the
536,870,912-byte limit. Root and /tmp had 5.9 GiB remaining (93% used),
the soak mount had 39 GiB remaining and 2.9 GiB RAM was available. These
are observations, not a hardware sizing conclusion. No evidence was deleted.

The original reporter copies both growing sources before projecting bounded
rows. Moving scratch or increasing the cap would only postpone the same
failure and retain substantial I/O. Instead, reuse the existing exclusive
stopped-owner lease and its native read path, already used for diagnostic
telemetry. SQLite [read transactions](https://sqlite.org/lang_transaction.html)
hold a consistent historical snapshot; [URI mode=ro](https://sqlite.org/uri.html)
prevents writes to the source database, with query_only as an additional
guard. Python's [SQLite progress handler](https://docs.python.org/3.12/library/sqlite3.html#sqlite3.Connection.set_progress_handler)
interrupts SQL work beyond the per-source 15-second progress deadline.
The non-stopped private copy and live observation paths retain their former
limits, and detached timing verification retains its existing five-second
budget. No change to trade, data-read or strategy deadlines.

A narrowly bound fetched recovery script checks the installed helper and
runtime, the sole incomplete December 31 day, exact exited container and
normal duration, obtains a fresh report, and independently checks the signed
stopped account via the existing read-only, network-disabled verifier.
Under the scheduler lock it invokes only the installed stopped reconciliation
branch, with no launch/stop/prepare/resume capability. Report is saved first,
then day state atomically. On failure before reconciliation, no report or
day is written. A failure after report save leaves the genuine receipt for
the existing incomplete-day logic. The existing timer and approval remain
unchanged. This special recovery is bounded to before January 4 preparation;
the reusable reporter still needs the next qualified helper installation.

Local regression (Python 3.12, actual SQLite, six tests in 2.019 seconds):
the copy path failed at the unchanged 512 MiB limit on a synthetic collector
with 550 MiB of ballast; the stopped path returned the same scoped report
as the small fixture, rejected a write and a competing owner, and both DB
SHA-256 digests were unchanged. The real installed tick transition was
exercised with mocked host/account boundaries; active worker, changed
identity and nonflat account refused all saves. A running worker refused
the stopped-only reporter. The pinned installed daily controller and all
three reporter import dependencies were verified byte-identical to the
local baseline. The implementing agent reviewed the diff; these are not
independent or real-provider qualifications. Full repository/host tests were
not run here. Host success requires the genuine stopped report, flat account,
and completed day. A blocked result must identify the new failure, not be
repeated unchanged.

## January 1 — permanent reporter maintenance

The operator actually ran the 3e99228 close reconciler, which reported
RECONCILED, day_done=true, controller STOPPED, 72 decisions, six opening
SKIPPED, zero fills and no run issues. The signed account confirmed
STOPPED_VIEW_FLAT with $1,000 cash and settled, zero reserve, positions,
occupied plays, unknown costs and unresolved quantities. Provider calls
were zero. This host result verifies the narrow stopped repair on the real
database and completed day, not two consecutive uninterrupted sessions.

The operator explicitly requested the permanent fix. Do not reinstall or
requalify the whole staged runtime simply for this reporter defect. The
separately pinned maintenance tree 6d5cca1 has parent 247bdcf and differs
only in scripts/paper-session-report.py, blob 429c9e2, identical to the
successful 3e99228 host remediation. The current branch has other runtime
and helper changes, so switching directly to it would invalidate the
existing approval. Instead use this single-file maintenance tree, made
reachable through a second parent of the development commit, without
changing the approved runtime, image, provider authorization, catalog,
risk, models, dashboard, systemd units or timer.

The existing normal release gates remain mandatory for any subsequent
runtime or broader helper release; the narrow post-approval maintenance
receipt explicitly retains the original evidence as historical and does
not represent fresh provider authorization. The installed controller
already verifies the current helper inventory and exact image every tick.
The authorized installer verifies the original binding and historical
release bundle and image evidence fingerprints, then reuses that checker
for the exact file-only delta. It requires the original reconciled stopped
worker, no other connected worker, no holds, flat signed account and a
safe window before January 4 preparation. It takes the existing release,
dashboard, daily and connected locks; the [flock semantics](https://man7.org/linux/man-pages/man2/flock.2.html)
keep competing guarded operations excluded. Detached
[git switch](https://git-scm.com/docs/git-switch) is allowed only on the
clean expected checkout and never forced. Re-run the exact installed
reporter CLI under the controller's existing 40-second timeout and
compare every output field except potentially deadline-dependent diagnostic
telemetry. Do not overwrite saved history. Hold the owner lease through
the atomic config commit. Persist the previous config, exact qualified
reporter and new binding before committing; postcheck the real Backend
verifier. Retain historical gate evidence unchanged, and add a separate
reporter_maintenance receipt reference. Ordinary failures restore only the
previous checkout/config under the locks; an interrupted switch before
config commit leaves the original verifier fail closed. No pause/resume,
worker start, credential reads, database migration or provider requests.

Local check: five maintenance cases passed (verified transition,
rollback on changed report, unrelated binding change, attention and
diagnostic-only comparison); all six existing reporter/reconcile cases
also passed, including the actual oversized SQLite regression. Actual
host operation is now observed in the [operator receipt](PAPER_REPORT_REPAIR_HOST_20270101.json):
REPORTER_INSTALLED, COMPLETE, verified stopped report, flat account,
72 decisions, zero provider calls, original gate and active timer
unchanged, helper 6d5cca1 and runtime 8c2890c. Next preparation is Jan 4
14:00 UTC (09:00 ET). The redundant prior recovery refused with
EXACT_UNFINISHED_SESSION_REQUIRED without saving anything. This is a
successful exact reporter installation, not a new provider qualification
or uninterrupted trading acceptance. Retain the prior clock build, but do not run
its old preflight until its ancestry binding is updated for this
maintenance-only reporter lineage. Do not relax its runtime qualification,
capacity or provider gates.

## Rule for changing this plan

Follow this sequence unless new evidence establishes a more efficient, logical
path to the same outcome. Before changing direction, record in this plan or a
linked decision record: the new evidence; current versus proposed path; expected
time/resource benefit and switching cost; accounting/recovery/risk implications;
and the smallest check that can distinguish the alternatives. Preserve acceptance
requirements and invariants, then update this authoritative plan and explain the
change to the user. An unchanged failure, a new feature idea or a preference for
another rewrite is not by itself evidence of a better path.

Routine implementation choices within the plan remain authorized and do not need
another permission request. Material scope, spending, risk or live-activation
decisions remain the user's. A failed prerequisite changes the specific hypothesis
or repair; it does not justify bypassing the prerequisite or restarting the project.

## Decisions belonging to the user

Ask for spending/hosting tradeoffs once actual capacity and prices are known,
material strategy/product choices, or original source documents that cannot be
retrieved. Normal coding, official-source research and reversible offline checks
remain authorized. Resolve the one-position product text versus enrolled two-play
cap before changing a future enrollment; preserve existing limits meanwhile.
The user has stated approximately $200 as the intended live pilot funding. Exact
per-trade/day/total loss caps and broker permissions remain to be established before
live activation. Preserve the original $1,000 PAPER bankroll, $1 daily/$5 total AI
budgets and risk settings; the separate pilot-sized PAPER configuration must be
identified explicitly in its evidence and journal.

The server remains operator-managed. `main`, `feat/event-awareness-baseline`,
newer work and draft PR #1 metadata are preserved. Current host instructions live
only in [PAPER_NEXT_SESSION.md](PAPER_NEXT_SESSION.md).
