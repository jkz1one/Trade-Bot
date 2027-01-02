# Autonomous Compounding Trader: source of truth

Version 1.376. January 1, 2027, New York. Acceptance still requires a
complete session with reconciled trades, adequate operating margin and
demonstrated recovery from expected failures.

[Verified host result at 22:30 New York](PAPER_PUBLICATION_PASSED_HOST_20261217.json)
confirms **BOUNDED_CHECKS_PASSED** for `trade-bot-candidate-txlcy3pb`.
The [launch](PAPER_PUBLICATION_LAUNCH_HOST_20261217.json), [intermediate read](PAPER_PUBLICATION_RUNNING_HOST_20261217.json)
and terminal observation agree on runtime `0126433`, harness `4555787`
and `row-checkpoint-v1`. Verifier `e702795` rechecked the three linked
receipts on the requested image. Completion took 5,023.92 seconds.
The financial fixture finished 72 slots and six round trips flat. First
verified CALL and PUT reports took 5.795 and 5.878 seconds respectively.
Both fault cases passed. The lowest measured memory headroom was 31.18%.
The minimum observed history entry budget was 3.81 times transport time.
The single entry and three additional trials each reported 11 read pairs.
This is synthetic bounded qualification only.

[Stopped host evidence](PAPER_REPORTING_CUTOFF_HOST_20261218.json) supersedes
the [launch receipt](PAPER_OFFLINE_FOLLOW_START_HOST_20261218.json).
Follow `txlcy3pb` with helper `7d618dd` **failed reporting**. Both decisions
completed. Only three fills were recorded. The last delivered packet was 34
and the runtime stopped at 33. There was no duration run.

[Reporting revision](PAPER_REPORTING_CUTOFF_20261218.md) `91a6e57` uses
the same image and candidate. The 390-second workload requires the second
exit in a current publication, a ten-second fill margin and independently
verified flat accounting. The [server receipt](PAPER_REPORTING_R2_START_HOST_20261218.json)
confirms the corrected offline controller started at 09:31 Eastern with
no maintenance delay. The [terminal R2 status](PAPER_DURATION_R2_HOST_20261218.json)
confirms **reporting passed** with two entries, two exits and two completed
round trips. **Duration failed** after 16,645.769 of 21,480 seconds. The
dashboard returned HTTP 503 with `STORED_EVIDENCE_UNAVAILABLE`. No final
duration accounting is available.

The [retained diagnostic](PAPER_DURATION_R2_READER_HOST_20261218.json)
shows five completed round trips across 56 decisions on the last running
report. Three reads of the later stopped display verified ten fills and zero
positions. The container recorded no OOM, restart, memory max or publisher
failure. The original failed observation did not retain its inner exception.

The [local comparison](PAPER_READER_CONTENTION_20261218.md) reproduced
the stored HTTP 503 in both sustained shared-load samples on each of two
signed displays. Both sets of split controls passed. The activity fixture
now runs the authenticated dashboard and published report in one separate
process. One [local reporting check](PAPER_READER_CONTENTION_LOCAL_20261218.json)
passed 13 read pairs, both round trips and stopped reconciliation.

On the same R2 terminal publication, the [host comparison](PAPER_READER_CONTENTION_HOST_20261218.json)
reproduced both full-duty shared timeouts at the signed display digest.
The two full-duty split controls verified in 0.784 and 0.685 seconds.
This supports reader isolation. The original exception remains unknown.

The [December 19 R3 result](PAPER_DURATION_R3_HOST_20261219.json)
supersedes the [timer receipt](PAPER_READER_R3_SCHEDULED_HOST_20261218.json).
Reporting passed with two round trips and 13 separate reader pairs.
The duration worker completed 21,483.571 seconds, all 72 decisions
and six round trips. It finished flat and recorded zero failures in
11,600 native snapshot calls. The controller **failed** with
`TERMINAL_VERIFIER_FAILED`. Its first verifier issued no
qualification. [Retained verifier evidence](PAPER_DURATION_R3_VERIFIER_HOST_20261220.json)
confirms `ACTIVITY_FLAT_ACCOUNTING_REQUIRED`, one stopped verifier exit
and no receipt. The terminal digest and three file hashes matched.
Duration recorded 703 reader pairs and met the worker memory target.
The [first cold accounting diagnostic](PAPER_STOPPED_ACCOUNTING_HOST_20261220.json)
took 3.541 seconds and hit `SQLITE_INTERRUPT` during model-cost
reconstruction after the 12 approval replays finished. The diagnostic
control took 0.604 seconds and verified 12 fills and zero positions.
This reproduces the failed assertion but cannot recover the old
verifier's inner exception. The warm control does not qualify duration.
The [separate cost audit](PAPER_COST_AUDIT_20261220.md) completed on
the retained R3 evidence. The [December 20 receipt](PAPER_COST_AUDIT_HOST_20261220.json)
confirms **DURATION_VERIFIED**. All 66 model charges matched in 3.387182
seconds. The account read took 0.655416 seconds under the original
two-second limit. The standard verifier passed. Preserve the failed
follow and earlier attempts. This qualifies one synthetic duration on
the pinned runtime. The [December 21 server receipt](PAPER_OFFLINE_RELEASE_HOST_20261221.json)
confirms **OFFLINE_RELEASE_CHECKS_PASSED** with independent revalidation.
The [production image and copy rehearsal](PAPER_OFFLINE_RELEASE_20261220.md)
passed on the same runtime. Preserve the original read-only account.
Those offline results apply only to the original image.
Daily PAPER stays paused. LIVE remains disabled.

The [local access result](PAPER_ACCESS_REVIEW_HOST_20261221.json) at
01:31 New York matches all six checks. No provider call or staged
credential read occurred. The operator reports sole access and recalls
probable SSH key setup. Historical reuse and actual login method remain
unconfirmed. The [host receipt](PAPER_PROVIDER_R3_SCHEDULED_HOST_20261221.json)
confirms the operator reserved one [R3 provider diagnostic](PAPER_PROVIDER_R3_20261221.md)
for December 21 at 10:05 a.m. New York time. The operator's
[host evidence](PAPER_SCHEMA_HOST_20261221.json) confirms a verified
five-file preparation backup and a blocked catalog before the first market
read. No installation window opened. Migration was pending at that point.
The [schema repair](PAPER_SCHEMA_20261221.md) covers the newly declared
equity quote missing-symbol list. The [operator replay](PAPER_SCHEMA_REPLAY_HOST_20261221.json)
verified the saved plan on 8c2890c with zero provider calls. The host had
8,473,055,232 bytes free and needed 8,589,934,592 for history/recovery.
Keep its 2 GiB reserve. The [bounded input check](PAPER_SCHEMA_PROVIDER_20261221.md)
has a separate forecast. At approximately 15:56 Eastern the
[operator request](PAPER_SCHEMA_WINDOW_HOST_20261221.json) stopped before
authorization. The short check had room. History/recovery was then short by
140,095,488 bytes. The [December 22 check](PAPER_MAPPING_HOST_20261222.json)
ran. Catalog passed. The third option read failed with `ValueError` after
two usable samples. The [offline investigation](PAPER_MAPPING_20261222.md)
reproduced the rejection at the saved clocks. An option source timestamp
was over 100 ms and at most one second ahead of its receipt, still ahead
at check time. The [host comparison](PAPER_MAPPING_HOST_20261222.json)
found two of four option rows ahead in sample 3, up to 411 ms.
No step was evident within a read. Current sync cannot prove the historical
offset. Keep the rejection, the sealed attempt, the reviewed image and
the 8 GiB threshold. The [storage stop](PAPER_MAPPING_HOST_20261222.json)
shows the selected cache record remained after the approved request.
No worker started. Preserve the claim and both receipts.
The [dependency inspection](PAPER_MAPPING_HOST_20261222.json) on b5c963d
confirmed one direct dependent and four in total on BuildKit 0.33.1.
All five records met the age and isolation checks. The
[group request and launch](PAPER_MAPPING_HOST_20261222.json) on 2ba6ebf
left zero matching records. Available space increased by 352,628,736
bytes to 8,718,925,824. Both deficits cleared at handoff. The pinned
candidate uqox5ypm started at 14:09:45 New York on 8c2890c.
[The 15:45 check](PAPER_SCHEMA_PASSED_HOST_20261222.json) supersedes the
running observation. History and both recoveries passed with 72 decision
slots and six round trips ending flat. Entry and all three repeats passed.
The [5e86470 storage result](PAPER_SCHEMA_PASSED_HOST_20261222.json)
shows 2,517,274,624 bytes of net recovery and seven records remaining.
The sample was still 431,542,272 bytes short. The [23:38 recheck](PAPER_SCHEMA_PASSED_HOST_20261222.json)
confirmed a 434,159,616-byte deficit on the root filesystem. No follow
started. Preserve the claim. The December 24 switch below supersedes that stop. Keep the 8 GiB threshold. Require the
[independent reader](PAPER_SCHEMA_CANDIDATE_20261222.md) at both stages.
Model authentication and new qualification remain unverified.

The [December 24 receipt](PAPER_SWITCH_HOST_20261224.json) confirms the
60 GiB volume switch and retention of the original on root. Helper 97848d2
started the offline follow for uqox5ypm at 01:51 New York without delay.
Available space was 42,433,564,672 bytes with 35,991,113,728 projected
after planned growth. The change compares two different filesystems.
The [terminal result](PAPER_FOLLOW_HOST_20261224.json) confirms
OFFLINE_CHECKS_PASSED at 07:58:58 New York on December 24. Reporting and
duration finished flat with two and six simulated round trips respectively.
Duration covered 21,482.26 seconds with 703 paired reads, 0 failures in
11,619 native snapshot calls and 27.33% worker memory headroom. This
does not verify connected data, model access, profitability, boot
persistence or separate volume backups.

[The December 25 operator result](PAPER_OFFLINE_RELEASE_HOST_20261225.json)
confirms OFFLINE_RELEASE_CHECKS_PASSED with offline_verified true on
helper 93b315c and runtime 8c2890c. The image passed. Migration passed
on a copy with the two duration hashes unchanged. The following provider
observation supersedes the earlier authentication status.

The operator's December 28 invocation of 68a6758 after 12:53 New York
returned `FAILED / ValueError / OUTSIDE_RESERVATION_WINDOW`. The morning
scheduler closed at 10:04. This invocation stopped before reserving or
contacting a provider. The supplied shell stopped on failure before the
timer listing.

[December 28 host evidence](PAPER_INTRADAY_HOST_20261228.json) shows
3ae69e1 verified five backup files and reserved 13:23 New York. At the
last sample, 13:25:04, the provider check had observed all three original
DEGEN samples for SPY and QQQ across nine requested tool calls. The
release gates passed on 8c2890c with helper 93b315c. One metadata request
authenticated the model. There were zero model generations and orders.
The December 22 future-clock rejection stands. Sustained freshness,
structured generation and connected acceptance remain unverified.

The operator entered INSTALL and received PAUSED_INSTALL_REQUESTED.
The [terminal result and reader inspection](PAPER_INTRADAY_HOST_20261228.json)
show MIGRATION_REVIEW_REQUIRED at reader. The migrated account and both
backups matched. The old dashboard remained running at inspection. The new image rejected
the dashboard's /data alias at dashboard_projection.py line 122.

[The December 28 repair](PAPER_INTRADAY_HOST_20261228.json) then succeeded
on 9943b83. The replacement authenticated and read STOPPED_RECORDS. Its
predecessor was retained. The enrolled families remain DEGEN, SWING and
SCOPE. The prior helper 93b315c used the earlier reporting path
and broad daily preparation. The [staged check](PAPER_INTRADAY_HOST_20261228.json)
passed on 247bdcf. Four retained DEGEN contracts, the stopped reporter,
November timeout, account, backups, reader and production image matched.
It made zero provider calls and left the installed helper unchanged.

[The subsequent host receipt](PAPER_INTRADAY_HOST_20261228.json) confirms
DAILY_HELPER_INSTALLED_PAUSED. Administrative helper ab744bd bound daily
helper 247bdcf to runtime 8c2890c after the fresh gate mkqeu4ql. The
account and backups matched. The timer remained stopped and activation
held. The operator then authorized recurring DEGEN PAPER on SPY and QQQ
with 47e15b5. The timer was active and unpaused. At 16:20:03 ET the
dashboard showed WAITING_NEXT_SESSION for December 29. On December 29 the worker reported fresh feed and heartbeat at 10:57 ET.
Through 11:00:12 ET all twelve decisions reported NO_ADMITTED_CONTRACT.
No model calls or fills occurred. [The retained SPY put](PAPER_CONTRACT_HOST_20261229.json)
failed only the absolute delta band at 10:55 ET. The six skipped slots
were the opening warm-up. [December 29 closed](PAPER_CLOSE_HOST_20261229.json)
with 72 completed decisions, no calls or fills and recorded collector
failures. Eighteen of 24 confirmed symbol scans were blocked solely by
delta. [The follow-up](PAPER_COVERAGE_HOST_20261230.json)
identifies 18 high deltas, six unavailable deltas and one failed market
read out of 2,143 attempts. The second worker was active at 11:11 ET
December 30 with fresh feed and heartbeat. [December 30 closed](PAPER_CLOSE_HOST_20261230.json)
flat with 55 of 72 decisions, eight skipped and nine absent. All 73
clock failures cleared in the ordered replay on frozen inputs. The
[6af426b image](PAPER_CLOCK_BUILD_HOST_20261231.json) is staged only.
The [December 31 review](PAPER_REVIEW_HOST_20261231.json) places the
offline stop 23 seconds before the upgrade finished. No claim or pause
occurred. The separate SPY probe stopped on an empty first page with
no continuation. Its cause remains open. At 11:07 ET the original
worker had 14 completed cycles, six skips and no fills. The retained
reader, [maintenance checks and explicit call and put queries](DELIVERY_PLAN.md#december-31--maintenance-timing-and-empty-spy-page)
passed local tests only. Keep the installed runtime and fixed catalog.
The first December 31 close read returned STOPPED_REPORT_REQUIRED.
The January 1 host output establishes normal Docker exit code zero, an
unfinished day, the retained current report, minute-by-minute controller
failure and REPORT_SOURCE_COPY_CAPACITY. The collector was 594,173,952 bytes
with a 512 MiB cap. Root had 5.9 GiB available; the soak volume had 39 GiB.
[Stopped close recovery](DELIVERY_PLAN.md#january-1--stopped-report-capacity-repair)
reuses the stopped owner lease, native SQLite read transactions and the
installed close transition. Six local regression cases passed, including a
collector over 512 MiB with unchanged database hashes. The January 1 operator's PAPER_RECOVERY result confirms RECONCILED,
72 COMPLETE and six warm-up SKIPPED, zero fills, no run issues, no
unresolved or occupied positions, $1,000 cash and settled cash, zero
reserved cash and STOPPED_VIEW_FLAT. The day is done. Provider calls zero.
This is a verified close after manual reporting repair, not an
uninterrupted operational acceptance session. The operator authorized
permanent [reporter-only maintenance](DELIVERY_PLAN.md#january-1--permanent-reporter-maintenance).
[The host receipt](PAPER_REPORT_REPAIR_HOST_20270101.json)
confirms REPORTER_INSTALLED, phase COMPLETE, verified stopped report, helper
6d5cca1, unchanged runtime 8c2890c and original gate, flat account, zero
provider calls, unchanged active timer. January 4 preparation is 09:00 ET.
The original repeated recovery correctly refused an already completed day.
No further recovery or reinstall. Offline clock qualification and connected
acceptance remain open. LIVE remains disabled.

The [reporting storage preview](PAPER_REPORTING_FORECAST_HOST_20261217.json)
showed 10.94 GiB available and projected 4.94 GiB after planned growth,
above the 2 GiB reserve. The [maintenance observation](PAPER_UPGRADE_WINDOW_HOST_20261217.json)
shows the fixed Ubuntu package, ConfigDrive, a pending restart, no
shutdown listed by logind and an upgrade timer due in about 2h23 at
observation. The automatic reboot setting was not printed. The [security
decision](PAPER_OFFLINE_FOLLOW_20261217.md#offline-handoff-after-authentication-review)
permits the isolated offline run. Historical exposure and credential reuse
remain open. Recheck maintenance and capacity at handoff.
Preserve the earlier [local timing warning](PAPER_ENTRY_MARGINS_20261217.md).
The connected session, provider readings and model authentication on this
image remain unverified. Keep the review hold and financial settings unchanged.

[Prior operator status](PAPER_SPLIT_RECOVERY_HOST_20261217.json) for
`trade-bot-candidate-7ujqcjsv` confirms **FAILED** in CALL with
`UNEXPECTED_LIFECYCLE_PROCESS_EXIT`. The [launch](PAPER_SPLIT_LAUNCH_HOST_20261217.json)
and status agree on runtime `0126433`, harness `65cebcf` and `row-checkpoint-v1`.
Status confirms the same pinned image. The financial fixture reconciled six
round trips flat. Peak memory left 30.91% headroom through failure. Neither
recovery case completed. Entry and entry-repeat were never reached.
[Child evidence](PAPER_CALL_PUBLICATION_HOST_20261217.json) confirms preparation
passed in 692.52 seconds. Trading exited 1 after 18.60 seconds when the first
live read saw a stopped publication. The [controlled reproduction](PAPER_CALL_PUBLICATION_20261217.md)
matched the counters and traceback. New diagnostics wait only for replacement
of the prepared display and require a verified current read before 30 seconds
on the original trade clock. Both delayed-publisher reads then verified locally.
[Full local recovery](PAPER_CALL_PUBLICATION_20261217.md#full-continuous-recovery)
with harness `4555787` passed once on each side. CALL and PUT verified at
5.263 and 5.119 seconds respectively. Each recovered an uncertain order
without a duplicate submission, reopened a held position and ended flat
after three synthetic round trips. Ten stopped databases passed integrity
checks with unchanged hashes. These local runs used sampled process memory.
The ten ordinary acknowledgment timestamps still equal their attempt times.

The [two offline startup samples](PAPER_SPLIT_RECOVERY_20261217.md#offline-call-startup-and-held-exit)
reached two dashboard reads each. At their deliberate stops both held one
position with a sell working. One full-size copy reopened, excluded a second
writer and reconciled with two submissions and entry still halted. The exit
remained open. Neither probe establishes the server cause or crash recovery.
The retained checker has a [status race](PAPER_CANDIDATE_STATUS_20261217.md)
when a controller exits during a read. The current branch rechecks the
receipt after the service query. No such race has been observed on this host.

[Prior operator evidence](PAPER_PREPARATION_HOST_20261217.json) confirms
`trade-bot-candidate-7g8es9kl` **failed** at `PREPARATION_MEMORY_MARGIN_REQUIRED`.
Setup committed 2,500 input pairs and 10,000 snapshots. The lifetime peak was
1,810,714,624 bytes, 15.68% headroom with zero limit/OOM events. The parent
exited 1 before trading or recovery. The inner PREPARED marker is stale.
Keep this run and all earlier failures.
[Local measurements and harness repair](PAPER_PREPARATION_20261217.md)
separate market fixture creation from the three stopped migrations.
The partial run established setup improvement. The later `txlcy3pb`
observation covers the full bounded workload.
[Storage monitoring](PAPER_STORAGE_20261217.md) now checks bytes and inodes
before pinned diagnostics and each stage. Inventory is dry-run only.
The [full local workload](PAPER_PREPARATION_20261217.md#full-size-offline-follow-up-failed)
missed read and entry margins and stopped after five round trips. Entry six
remained UNKNOWN. A copied restart preserved the halt and $105.30 reservation.
Preserve the pinned application and limits. No automatic retry.

[Evidence checks](PAPER_RECEIPT_VALIDATION_20261217.md) at `d8cd701` require
the full workload, consistent stage identities, raw execution and reader times,
matching memory samples and stopped financial, publication and checkpoint results.
Recheck any apparent success with the current branch verifier before progression.
It now [reports the measurements](PAPER_RECEIPT_VALIDATION_20261217.md#operator-measurements)
from the same three verified receipts without changing their identity.
The [reduced local fixture](PAPER_RECEIPT_VALIDATION_20261217.json) verified
90 timing pairs and reopened flat. It used 250 input pairs and lacks target
memory measurements. The full financial gate correctly stayed closed.

The [readiness review](TRADING_SYSTEM_REVIEW_20261217.md)
records the remaining evidence by delivery step. A separate [offline probe](PAPER_FILL_TIMING_20261217.md)
shows that the current attempt-time rule can use a quote originating before
native handoff. Distinguish simulated fill economics from reconciliation.
The pinned build, enrolled rules and acceptance gates are unchanged.

The [initial target run](PAPER_COMBINED_HOST_20261216.json) confirmed six
round trips and verified flat accounting, then failed to import `soak_memory`.
The operator confirmed that traceback. The [pinned retry](PAPER_RECOVERY_MEMORY_HOST_20261216.json)
on runtime `0126433` with harness `898963b` again finished the inner financial
check flat. Its parent failed to load `/workload/paper-soak-host.py` before
CALL or PUT. It recorded only 11.21% memory headroom against the 20% minimum.
Both host runs remain failed.

[Harness repair](PAPER_RECOVERY_MEMORY_20261216.md) `d5c1181d883c587dc31bce1f5a5d2da8241282a8`
binds the evaluator and its dependencies, separates stopped setup from the
trading owner and preserves the shared time and memory limits. The expanded
local selection passed 443 checks. The [full-size local diagnostic](PAPER_RECOVERY_MEMORY_LOCAL_20261216.json)
passed all six round trips, 12 fills, 72 decision slots, 90 observation pairs,
cold accounting and stopped-file verification. It used accelerated interslot
jumps and lacks target cgroup measurements. The later `txlcy3pb` result
verified both recovery cases and bounded target margin on image
`sha256:ac2738fce3ec56a41743985993341162c3371480d4a59a764fff3f99bca48cec`.

The [combined reliability investigation](PAPER_INTEGRATED_RELIABILITY_20261215.md)
and [earlier validation](PAPER_INTEGRATED_RELIABILITY_VALIDATION_20261216.json)
retain the prior entry and publication work.

The [delivery plan](DELIVERY_PLAN.md) and [sole operator page](PAPER_NEXT_SESSION.md)
govern the next host action. No complete session, deployment or LIVE
readiness is claimed. Earlier launch commands are withdrawn.

The [entry-history validation](PAPER_ENTRY_HISTORY_VALIDATION_20261207.json) remains
668 installed checks, 58 helper checks and two passing loaded local recovery cases.
CALL and PUT each complete three round trips, six fills, both forced recoveries,
a full stopped audit and unchanged-file cold integrity verification. Both cases
pass locally; the host controller now also reports the aggregate recovery gate
passed. Neither is connected trading or full-release acceptance.

The active work order is [DELIVERY_PLAN.md](DELIVERY_PLAN.md); the only current
operator procedure is [PAPER_NEXT_SESSION.md](PAPER_NEXT_SESSION.md).
[Engineering findings, official references and open decisions](ENGINEERING_REVIEW_20261129.md)
supersede the prior recommendation to run `fc6d41d` entry-repeat and then endurance.
The older candidate and its proof remain available. The new bounded host entry
qualification below does not establish the remaining promotion requirements.

## Current observed status

| Boundary | Evidence and limit |
| --- | --- |
| Current operator handoff | [Operator page](PAPER_NEXT_SESSION.md). Keep the verified extra backup. The [December 21 reservation](PAPER_SCHEMA_HOST_20261221.json) ended at catalog validation. Keep image 592e1c417cbb. The December 22 attempt is consumed. Keep the [option rejection](PAPER_MAPPING_20261222.md). The [December 28 provider check, reader repair and paused installation](PAPER_INTRADAY_HOST_20261228.json) passed. Preserve the original reader failure and all claims. History/recovery and all four entry trials passed. Preserve earlier failed and passed evidence, including `7ujqcjsv` and `txlcy3pb`. Daily PAPER launched December 29. All 72 scheduled decisions were HOLD on December 29. LIVE stays off. |
| Live reporting consumers | [Daily and soak consumers](PAPER_LIVE_CONSUMERS_20261207.md) read from publication during activity and audit under the owner lease when stopped. The [earlier one-trip proof](PAPER_HARNESS_REUSE_20261207.md) is historical. The [390-second check](PAPER_DURATION_R2_HOST_20261218.json) passed on the host. R2 duration failed a dashboard read. [R3](PAPER_DURATION_R3_HOST_20261219.json) completed reporting and duration activity with no recorded dashboard failure. |
| Current write-verification implementation | [Row-checkpoint design](PAPER_ROW_CHECKPOINT_20261207.md) and [validation](PAPER_ROW_CHECKPOINT_VALIDATION_20261207.json). Explicit v4 authority migration on copies, retained native rows, full verification on open/recovery, changed-row writes during a guarded connection. The initial 497 installed checks and final 180 affected checks pass (one privilege-dependent skip in the latter). Current CALL/PUT each pass three round trips, two forced recoveries and full cold verification locally. An earlier image recorded BOUNDED_CHECKS_PASSED for both recovery cases, entry and repeated entry. R3 duration is verified on `0126433`. Broader qualification remains pending. |
| Early input diagnostic | [Bounded DEGEN check](PAPER_INPUT_READINESS_20261206.md) and [local validation](PAPER_INPUT_READINESS_VALIDATION_20261206.json). Three original-plan samples at most; retains missing/stale inputs and transport failures, with no account/model access. The December 7 operator status reports `INPUTS_OBSERVED`; individual sample detail has not been supplied. This does not establish sustained freshness or connected trading acceptance. |
| First implementation slice under the approved plan | [Packet storage boundary](PAPER_PACKET_HISTORY_20261205.md) and [validation](PAPER_PACKET_HISTORY_VALIDATION_20261205.json). Exact payload/metadata preservation, native lifecycle/reader checks and finite generated-volume scan comparison. The later row-checkpoint protocol supersedes its repeated write scans only after explicit migration; no existing account is migrated automatically and no host deadline qualification is claimed. |
| Current engineering review | [December 17 review](TRADING_SYSTEM_REVIEW_20261217.md) and [combined reliability decision](PAPER_INTEGRATED_RELIABILITY_20261215.md) track remaining evidence. Review by the implementing agent. Independent validation remains open. |
| Connected deployment | The December 28 handoff installed 247bdcf on the migrated account with runtime 8c2890c. The repaired dashboard serves authenticated stopped records. Activation remains blocked. Preserve account, enrollment, limits, timer and review hold. |
| Retained-account migration | Repaired helper `445307a` produced `MIGRATION_REHEARSAL_PASSED` on the host: original source read-only/unchanged, copied financial history and configuration unchanged, migrated-copy dashboard published. [Observed evidence](PAPER_MIGRATION_HOST_20261203.json) includes 9,412 events, 7,577 snapshots and 2,520 archived timing rows. At that rehearsal the original account remained v1. The prior startup failure remains historical evidence. The [R3 rehearsal and audit](PAPER_OFFLINE_RELEASE_HOST_20261221.json) passed on a disposable copy. On December 28 the owner migration completed and both backups matched. Reader recovery passed. Gate mkqeu4ql and the paused installation passed on 247bdcf. Use the retained account and original evidence. |
| Short offline lifecycle | [Current host entry proofs](PAPER_PUBLICATION_PASSED_HOST_20261217.json) cover a single entry and three repeat trials with 11 read pairs each. The [older series](PAPER_ENTRY_SERIES_HOST_20261203.json) and [contention repair](PAPER_REPORT_CONTENTION_20261203.md) remain under their original images. |
| Same-owner recovery | [December 3 recovery design](PAPER_CONTINUOUS_RECOVERY_20261203.md) and [original host record](PAPER_RECOVERY_HOST_20261203.json) remain available. The [December 17 recheck](PAPER_PUBLICATION_PASSED_HOST_20261217.json) includes the integrated history workload and passed CALL and PUT cases on the December 17 image. R3 verified a continuous synthetic session. Connected acceptance remains open. |
| Declared history workload | [Latest host result](PAPER_PUBLICATION_PASSED_HOST_20261217.json) verifies flat accounting and both recoveries with 31.18% headroom through PUT. The [15.68% setup failure](PAPER_PREPARATION_HOST_20261217.json) and [11.21% through trading](PAPER_RECOVERY_MEMORY_HOST_20261216.json) covered different workloads. |
| Duration qualification | [Six hourly lifecycles](PAPER_DURATION_GATE_20261207.md) on one continuous owner. The [d2bbcb7 attempt](PAPER_DURATION_FAILURE_HOST_20261215.json) failed after 5h 1m 36s. Its last live report recorded six round trips and twelve fills. Stopped accounting and duration remain unverified. On `0126433`, [R2](PAPER_DURATION_R2_20261218.md) failed at about 4h 37m 26s. The final running report showed five round trips. The [host comparison](PAPER_READER_CONTENTION_HOST_20261218.json) reproduced the deadline failure only under shared load. [R3](PAPER_DURATION_R3_20261220.md) completed both workloads. A [cold account read](PAPER_STOPPED_ACCOUNTING_HOST_20261220.json) reproduced the flat-accounting failure during model-cost validation. The [separate verifier](PAPER_COST_AUDIT_HOST_20261220.json) reconciled all 66 charges and verified R3 duration without rerunning the workload. |
| Memory | On `txlcy3pb`, the peak through history and both recoveries was 1,477,935,104 bytes. Single entry peaked at 851,353,600 bytes. The three repeat trials shared a container, ending at a cumulative peak of 1,389,539,328 bytes. All limits were 2 GiB. R2 stopped at 1,241,419,776 bytes lifetime peak with no recorded memory limit event. [R3](PAPER_DURATION_R3_VERIFIER_HOST_20261220.json) peaked at 1,547,636,736 bytes with 599,846,912 bytes of headroom and no recorded limit event. |
| Host capacity | [Resize observation](PAPER_HOST_RESIZE_20261130.json) and [older SHADOW health](PAPER_SHADOW_HEALTH_20261130.json) remain historical. The [December 17 forecast](PAPER_REPORTING_FORECAST_HOST_20261217.json) projected 4.94 GiB free after planned growth. [December 22 observations](PAPER_MAPPING_HOST_20261222.json) show history/recovery fit after scoped cleanup. The [reporting shortfall](PAPER_SCHEMA_PASSED_HOST_20261222.json) rose from 431,542,272 to 434,159,616 bytes. [Separate volume](PAPER_SCHEMA_CANDIDATE_20261222.md) active. Original retained. Keep all handoff checks. The qualification worker contract remains two CPUs and 2 GiB. |
| Pre-storage runtime comparison | `fc6d41d` improved local transaction medians 14–17%, but still scanned history on each fenced write. Its three local short passes were not host qualification; the subsequent storage implementation and current checks are recorded below. |
| Provider and strategies | [Operator output](PAPER_PROVIDER_HOST_20261203.json) now verifies `CATALOG_CAPTURED` for December 4 and December 11 using the same repaired `b6c3b15` image, eight provider tool calls each. The [schema repair](PAPER_SCHEMA_IDENTITY_20261203.md) requires outer/nested equity identity agreement. Both captures explicitly report `all_fresh_at_capture=false`, `trading_ready=false`; sustained fresh feed, strategy inputs and connected lifecycle remain unverified. The original owner still reports FAILED/review required at revision 9,412. |
| Current change | [December 21 provider compatibility](PAPER_SCHEMA_20261221.md). The revised reader accepts only the reviewed optional nullable string list at equity quote `data.not_found`. Strict coverage rejects a missing subject. Partial batches retain healthy peers. No change to financial controls, trading deadlines or enrollment. The server verified the saved schema and plan. On December 22 the catalog passed and sample 3 was rejected. On December 28 all three samples passed the same clock checks. |

One CPU/1 GiB is the historical comparison baseline, not a fixed product
requirement. Capacity may change when measured demand and host headroom justify
it. Capital, loss, position, quote-age and AI-spending rules are separate controls.
Keep enrolled values intact until an explicitly reviewed configuration change.

The product contract below includes older population descriptions and proposals.
They are retained requirements/history, not evidence of present deployment. One
product rule says one position while the connected enrollment/work order records
two plays; resolve that for a future population explicitly, without changing the
existing account during performance work.

Prior chronological implementation and deployment notes are preserved in
[the previous source-of-truth revision](https://github.com/jkz1one/Trade-Bot/blob/91003a833d24d4bc6e3acc2f4d6e66a03623d3e1/docs/SOURCE_OF_TRUTH.md). They are not current launch
instructions. Do not append another copy of the current work order here.

## Goal and definition of completion

Build one autonomous reasoning trader that can select **US stocks/ETFs or purchased
options**, manage one position and remain in cash when evidence is weak. Adapt
SignalFlow's Degen/0DTE, Swing and Scope Wizard strategies and interface into this
smaller auditable engine. Deliver PAPER validation, then a concrete governed path
to limited LIVE operation. Trading capability and profitability are separate:
completion means verified bounded operation, not guaranteed gains or a promised
daily income. SPY remains the economic benchmark.

The user approved the expanded stocks/options and eventual LIVE goal. The initial
single-leg options scope, milestone contracts and UI layout below are working
engineering decisions for delivering it. Actual LIVE capital/loss limits, account
capability and activation remain unresolved. This document does not authorize real
broker writes or silently replace the deployed experiment's configuration.

The [reasoning-trader research and completion plan](AI_TRADER_RESEARCH_PLAN.md)
defines the requested stronger AI role, source comparisons, decision contract and
P0–P8 delivery packages within these milestones. This is the working design for
new cohorts; the delivered SELECT/HOLD model remains unchanged. The
[full entry-plan path](OPTIONS_ENTRY_REASONING.md) now has local fixture proof
through durable PAPER execution and independent protection, alongside that arm.

This document owns current scope and implementation order. Latest explicit user
instructions take precedence. The October 18 direction is to finish remaining
strategy/engine implementation efficiently, then perform UI and authentic data/model
integration as the final validation pass. Only concrete blocking dependencies
should interrupt implementation; this does not waive any acceptance gate. README is
the entry point, research explains the decisions, and status/evidence documents
record observations. Older stock-only
continuations remain historical. Code describes delivered behavior; a future goal
in this file must never be reported as implemented code. Record any discrepancy as
a blocker instead of quietly changing the plan or relabeling results.

## Rules that stay settled

1. HOLD is an ordinary, auditable decision. No minimum trade count, forced entry or
   threshold relaxation to make the bot look active.
2. The model proposes from supplied evidence. Deterministic software owns approval,
   rejection, quantity, exposure and exits. The Trader Agent has no broker tools,
   credentials, recovery authority or permission to alter risk settings.
3. One trader, one bankroll, one brokerage and one position across all setup families
   and instrument types. Several contracts of one approved option identity can be
   one position; different strikes, expiries or stock/options holdings cannot become
   hidden extra positions. Unresolved orders retain reservations and block new entry.
4. Initial options support is fully paid **long calls or long puts**, with sells
   limited to closing owned contracts. Bearish underlying direction is not short
   stock or permission to sell an opening option. No naked selling, multi-leg spreads,
   borrowing, averaging down, futures, crypto, OTC or penny stocks. Purchased options
   still have embedded exposure and can lose their entire premium.
5. Default PAPER; existing LIVE remains disabled. Real-account SHADOW retains its
   governed equity-review-only boundary. Options previews need their own validated
   schemas, account capability and deterministic admission. No generic tool allowlist
   expansion or automatic promotion to real orders.
6. Original invalidation cannot widen. Model HOLD, timeout, service restart or a
   rebound cannot erase an exit requirement. Supervision, halt controls and alerts
   operate independently of model judgment. Unknown fills/costs never become zero
   or assumed success; ambiguous attempts never automatically replay.
7. Freeze population identity, prompt/model, setup, selection, money/risk policy,
   execution assumptions and measurement versions. Changes create reviewed new
   populations or explicitly versioned future cohorts. Do not optimize from one day.

## Earlier delivered populations — historical, not current deployment

| Population/surface | Actual state | What it cannot establish |
| --- | --- | --- |
| Deployed `virtual-v1` | Frozen $10 synthetic stock experiment on release `de5dd1c7bd3a2d3b85a2d6bb7f624e0d3a3f9245`; operator provides regular-session decisions, usage and simulated fills | Real broker fills, options behavior, useful signal, newer engine acceptance or profitability |
| Isolated execution engine | Durable fake-venue orders/model attempts, reconciliation, budgets, supervision, reviewed control/recovery, alerts, checkpoints and archive contracts implemented and tested locally | Actual target-host installation, authenticated full-universe/model evidence, independent archive retention or host-loss acceptance |
| Options foundation | M1 admission and M2 durable local fixture lifecycle with whole fills, reconciliation, independent exits and explicit settlement implemented and fixture verified | Authenticated options integration, mixed runtime PAPER readiness, provider/host acceptance or live safety |
| SignalFlow reuse | 60 pinned reference files audited; reusable strategy/UI concepts; draft management fixes distinguished from main | A ready live adapter, healthy deployed options feed or a replicated profitable strategy |

The legacy $10 population remains untouched. New options PAPER execution uses a
separate named identity and databases, with explicit virtual capital and limits.
Research comparisons may use separate simulated ledgers; they never grant several
owners access to a funded brokerage account. Do not reset, retune, pull or rebuild
the deployed SHADOW checkout. Its helper selects images by HEAD.

Operator target-host evidence now establishes the separate installed validation
release's 1,815-test pass and all eight disposable credential-namespace probe cases.
This closes those specific host compatibility/probe gates. It does not establish
the fixed production service topology, actual application boot/lifecycle,
independent alerts/archive or host-loss acceptance. No options trader was started;
M5 remains incomplete. See [the exact evidence record](SLICE2_STATUS.md) and
[read evidence procedure](OPTIONS_READ_CAPTURE.md). Authenticated six-tool schema
discovery is now operator observed and its supplied schema digest locally verified.
Zero market reads were completed; actual samples, normalization and latency remain open.

The [second operator report](SHADOW2_EVIDENCE.md) shows cumulative net equity
$9.95992452597485, net return -0.4007547402515%, SPY -0.453936060819% and net excess
+0.0531813205675 percentage points. It contains one new XLE round trip with
$0.0004482945831 price profit, while cumulative model costs increase $0.0139332.
Latest state is flat. This is another operational sample, not a reason to promote
or modify the frozen experiment.

## Instrument, evidence and risk contracts

Keep existing equity types compatible. Introduce explicit option identity containing
broker-independent contract ID, underlying, call/put, strike, expiry, multiplier,
deliverable, exercise style, settlement type/time and last trading instant. Provider
and broker identifiers map to that identity; a ticker or OCC string alone cannot
override conflicting metadata. Initially reject unsupported adjusted deliverables.

Quotes bind that exact contract and source feed, bid/ask/size, source and receipt
times, entitlement, coverage and delay status. Store underlying evidence separately.
Reject stale, future, crossed, missing or unsynchronized inputs using frozen limits.
Observed and estimated IV/Greeks remain labeled. No timestamp invented from the
current clock, indicative quote presented as executable truth, or current chain
substituted into historical evidence.

Money uses Decimal and option quantities are whole contracts. Software selects the
largest integer quantity that fits **all** frozen quantity, entry debit, available
settled funds, full-premium loss and account exposure caps, including conservative
fees/slippage. A planned stop-loss estimate is a separate diagnostic, never a
guaranteed worst-case loss. Quantity zero means HOLD/rejection; never round up to
afford one contract. Do not copy the legacy MICRO tier's 8% modeled risk and 50%
drawdown shutdown into LIVE options as presumed approved limits.

Underlying bullish/call and bearish/put geometry differ. Freeze original underlying
invalidation separately from premium catastrophe/time rules. One contract cannot
partially scale out. Stops and MFE defense may tighten under deterministic rules;
neither a target touch nor an estimated Greek creates a fill. PAPER buys at eligible
ask plus configured adverse slippage, sells at eligible bid minus slippage and
accounts for observable size. Missing bids retain unpriced exposure and alert/halt
state. Protective handling must follow the reviewed venue policy, not fabricate
a close or wait for the model to become available.

Expiry requires actual exchange calendars and broker cutoffs, including half days
and AM/PM settlement. Separate expiration, cash settlement, broker liquidation and
exercise-created holdings from ordinary fills. A put cannot silently become short
stock; a call cannot create an unaffordable stock holding. Any unexpected exposure
halts admission and needs authoritative reconciliation. No real exercise/cancel/
placement action is added under this documentation task.

## Strategy and model contract

Degen, Swing and Scope feed one candidate selection boundary. They do not control
bankrolls, quantity or independent execution workers. First adapt a small liquid
SPY/QQQ Degen set: opening-range continuation, VWAP/trend pullback and explicitly
confirmed failed-break reversal. Use completed 5-minute/15-minute structure for
initial signal evidence; faster position supervision is a separate safety cadence.
Freeze both cadences in the new cohort. Do not change the old 15-minute scheduler.

The October 12 clarification reinforces one shared engine and AI selection boundary
for Degen and Swing. The new opt-in shared PAPER slice now implements that boundary
with one ledger/order reservation/model budget, preserving separate research accounts.
Family-specific evidence and holding rules remain explicit. Scope now has separately
enrolled native PAPER execution/loss integration for responsive/balanced one-to-three-
contract plans. Its research watches remain order-free unless enrolled under the
native contract. Convexity and missing-T3 four-contract plans remain blocked. Mixed
stock/options ownership now has a separately enrolled [native fixture owner](MIXED_NATIVE_OWNER.md);
paid mixed contracts, continuous runtime and independent mixed
replay/export now have separate complete native fixture enrollment. New
[deterministic Scope/Degen/Swing arbitration](OPTIONS_SCOPE_ARBITRATION.md) now selects
from bound native candidates in one owner,
with immutable alternatives/selection, fresh dispatch gates and full-cost portable
accounting. Shared Scope entry AI now binds full paid decisions, fresh owned
approval and trade-level cost attribution. Shared Scope position reasoning now
binds original native terms and current Scope context. Common Scope observations
and independent native watch replay are fixture implemented. Independent single-session
A/B/C/D trading replay/export and continuous watch/runtime inputs now have fixture
proof. Combined Scope/Swing carry now has explicit native entry/management/runtime
and stored export contracts. Session-close Scope series now preserve independent
accounts, frozen scripts, closing evidence and full costs. Combined carry replay/export now has a separate frozen series contract;
mixed model/runtime/replay now has complete separate enrollment and native fixture
integration. Existing cohorts stay frozen.

Swing retains completed higher-timeframe bars, exact contract locking, next actual
exchange session, catalyst/earnings clearance, chase and invalidation geometry.
Scope retains the approved V2 SPX/SPXW identity: exact 0DTE, SPX setup authority,
SPY/QQQ confirmation and its documented continuation/reversal modules. Missing SPXW
capability or data blocks Scope; no disguised SPY or 1DTE fallback. Source score,
time, debit and loss settings are research baselines, not automatically suitable
live bankroll limits.

Initial option order intents are single-leg DAY limits with valid contract tick
increments and a fixed approved price/quantity ceiling. A timeout cannot trigger
automatic market conversion, cancellation/replacement or a second submission.
Any later repricing workflow needs separate deterministic authority and evidence.

Store setup observations, eligibility, input availability and exact blockers.
The current legacy collector deliberately omits relative volume; the new cohort
needs real point-in-time volume evidence if an ORB rule requires it. Optional flow/
dealer features remain optional until coverage and incremental value are measured.
Do not import the entire SignalFlow OPRA/Redis service graph to add a few features.

The delivered deterministic selector and bounded SELECT/HOLD model become comparison
arms A/B. The entry reasoning implementation adds evidence-linked thesis, contract
choice and geometry within frozen family limits (arm C). P3 now has [MAINTAIN/EXIT_ALL/TIGHTEN proposals and a bounded model worker](OPTIONS_POSITION_REASONING.md)
for the exact held position, connected to durable costs and atomic stop/full-exit
application in a separate opt-in cohort. Arm D replay/export and stored
proposal/approval/fill attribution now extend the fixture comparison. This is a
larger strategic role while deterministic software retains sizing, admission,
execution and mandatory exit authority. Full contracts, source rationale, event
bounds and acceptance are in [the research plan](AI_TRADER_RESEARCH_PLAN.md).

The AI receives verified bounded evidence and no tools. It cannot invent contracts,
change strategies/risk policy, widen original/effective invalidation, postpone an
exit, add to a position or renew a deadline. Mandatory protection wins races with
model advice. Unknown usage still halts new risk. Compare equivalent capital, data,
timing, governor and fill assumptions, retaining all costs and incomplete outcomes.
No model name or subjective confidence is adopted as proven alpha or probability.
New roles, prompts and management create separate frozen populations. The old
experiment and existing SELECT/HOLD cohorts remain unchanged.

## Milestones, dependencies and acceptance

M1 is fixture verified; [its implementation contract](OPTIONS_ADMISSION.md) records
the offline API and limits. [M2 local lifecycle core](OPTIONS_EXECUTION.md) is fixture
verified, with conservative regular-hours calendar and explicit receipt boundaries.
The [first M3 Degen execution path](DEGEN_PAPER.md) has local fixture proof.
The [headless options schema/sample acquisition](OPTIONS_READ_CAPTURE.md) is fixture verified.
The [optional candidate model selector](OPTIONS_MODEL_SELECTION.md) also has fixture/native
proof. The [first M4 stored options observer](OPTIONS_OBSERVER.md) has fixture/native
proof; browser visual acceptance and matched cost/benchmark/cohort evaluation remain open.
**The settled P7 strategy/engine plumbing is connected with native fixture proof.
P1 actual bounded market samples and exact normalized collection remain required
for the final integration validation pass; P2 full-plan entry has local durable
integration proof. P3 has a supplied-evidence
accounting evaluator, sealed shared tape, native first-session journal export and
scripted A/B/C replay scheduling with multi-session state/export and explicit
settlement. Position reasoning now has opt-in durable attempts/costs and atomic
once-per-revision action consumption with independent protective-exit precedence.
Arm D replay/export and stored attribution are implemented for independent accounts.
The eligible long-underlying baseline is implemented as a separate offline account.
Optional whole-session primary-arm diagnostics are implemented. Remaining P3 gates
include justified inferential coverage and frozen prospective evaluation evidence;
P4 now has a continuous local normalized-fixture runner with independent protection,
recorded slots/runtime state and stored observer integration. A separately keyed
local operator recovery inbox now preserves exact review revisions, receipt replay
and unknown-cost/order/runtime gates. Runtime starts now retain bounded installed
application identity, with a stored-only observer projection. P1 actual provider
capture and P4 authenticated/host/visual runtime acceptance are still open.** Schema discovery has passed its narrow
gate. Actual read/model usage,
latency, P3 comparative evaluation and P4 runtime acceptance remain open. Each milestone
ends with reviewed code, meaningful tests, status proof, commit and branch push.
Milestones are acceptance contracts, not fixed session or calendar promises.

| ID | Deliverable | Required proof before marking delivered |
| --- | --- | --- |
| M0 | Source audit and authoritative scope | Pinned SignalFlow sources, primary broker/data/strategy research, evidence limits and this document. The October 10 requested AI-role research/design pass P0 is recorded separately and complete as a plan, not a runtime gate. |
| M1 | Broker-neutral option identity and deterministic admission | Positive call/put approval plus rejection of identity/expiry mismatch, bad timestamps/quotes, unsupported deliverables, fractional/unaffordable quantity, wrong-side closes, duplicate position and exceeded full-premium/account caps. Equities regressions pass. No broker writes. |
| M2 | Option PAPER lifecycle in the durable engine | Cash/contract conservation, whole partial fills, unknown acknowledgments, no replay, restart/reconciliation, original-stop and model-independent exits, single-contract allocation, half-day/expiry/settlement and unexpected underlying exposure. No assumed flat state from missing history. |
| M3 | Degen candidates, reasoning proposals and real option-read boundary | Versioned setup/contract selection, bounded evidence-linked entry/management proposals with independent deterministic authority, and HOLD reasons; candidate-first bounded collection and held-contract supervision. Fixture proof first, then authenticated exact-universe/source/latency/entitlement evidence. Optional governed preview is separate from writes. |
| M4 | Integrated observer and experiment evaluation | Read-only stored opportunities/position/health/history, truthful stale/unknown/error states, visible mode/cohort/costs, desktop/mobile checks. Browser reads cause zero model/provider/order work. Model-off/on and SPY/cash/eligible-underlying comparisons preserve point-in-time inputs and all costs. |
| M5 | Actual isolated-host PAPER acceptance | Installed verified package on a separate namespace/population, boot/lifetime ownership/shutdown/orphan tests, independently delivered alerts, actual off-host archive retrieval and source-host-loss evidence. Matching metadata or local TLS/process fixtures cannot close it. |
| M6 | Concrete single-broker LIVE release review and bounded canary | Account identity/product/settled funds/fee/cutoff/approval settings; reviewed order identity and authoritative partial/terminal/unknown evidence; explicit capital/per-trade/full-premium/daily/drawdown limits; independent supervision and halt/alerts; approved release and explicit real-write authorization. LIVE stays disabled until these are satisfied. |
| M7 | Swing and Scope completion on the shared foundation | Each family's frozen setup/contract/management and UI behavior, authentic required data, calendar/overnight or SPXW cutoff/exposure proof, separately measured cohort and explicit mode eligibility. Family-specific failure never redirects into a different strategy. |
| M8 | Visually polished trading dashboard | Cohesive visual system; clear equity/benchmark, opportunities, AI thesis, exact position/protection and decision/fill timeline; truthful stale/unknown states; desktop/mobile visual, keyboard and contrast acceptance. Functional UI arrives in M4; this dedicated finish is required for product completion, not a new live-authority surface. |

Dependencies: M1 before M2; M1/M2 support M3; M4 consumes their stored evidence.
Prepare the existing M5 host acceptance procedure while offline implementation
continues, rather than making more host abstractions. M6 requires the selected
family's M1–M5 operational gates. M7 can develop after M2 in parallel with later
acceptance work; completing every strategy family does not gate a first reviewed
Degen canary. The complete requested product includes all three families and the UI,
with each live-enabled family separately accepted. M8 completes the requested
visual product quality after functional M4 integration; it can proceed alongside
strategy acceptance and never changes trading authority. This turn does not enable them.

Robinhood remains the first capability investigation because it is the existing
brokerage. Current documentation is recorded in the [research](OPTIONS_LIVE_PIVOT_RESEARCH.md).
If it cannot provide the needed account/product/data/order semantics, record the
specific failed requirement and select one alternative before funded integration.
Do not build several live adapters or switch brokers on outdated public assumptions.

## UI acceptance contract

Reuse SignalFlow's information hierarchy, not its whole frontend/runtime:

- Overview: mode, actual release/population, bankroll/net equity, one owned position,
  pending/unknown orders, session, worker/supervisor heartbeat and alert health.
- Opportunities: Degen/Swing/Scope families, exact candidate contract and setup,
  eligibility, evidence time and reason for HOLD. No fake default opportunities.
- Position: strike/call/put/expiry/multiplier/settlement, underlying invalidation,
  premium bid/ask/size/age, whole quantity, debit, full-premium exposure and stop estimate.
- Management: distinct thesis, contract and execution/data health, original/tightened
  stop, time/expiry requirements and deterministic action reason. Main SignalFlow's
  midpoint/last fallback must not be copied as executable sale truth; draft #102's
  principles require deliberate adaptation and testing.
- History/evidence: proposals versus approvals versus fills, scheduler coverage,
  HOLD/reject/error counts, all model/venue/data/host expenses, net results versus
  SPY and immutable versions. Stale last-known values keep a visible timestamp.

Viewing the observer reads bounded persisted records only. Research runs and signed
operator actions are separate explicit controls with receipts. A dashboard demo,
saved automation setting or healthy web process does not certify trader health.

### Dedicated dashboard finish (M8 / user step 8)

Build a distinctive, cohesive dark dashboard with restrained accents, readable
charts, deliberate spacing/typography and clear desktop/mobile hierarchy. Lead
with mode, bankroll/net equity versus SPY and health; follow with opportunities,
the AI thesis and its uncertainty, exact held position/protection, and a decision
timeline distinguishing proposal, approval, order and fill. Explain HOLD visibly.
Costs and data age must stay legible rather than hidden behind decoration.

Before visual acceptance, verify realistic populated, empty, stale, halted, unknown
cost/order and long-text states at desktop and mobile widths, keyboard operation,
contrast, chart labels and no clipping. Retain screenshots and review actual
rendering. Design polish cannot imply live data or profitable results; dashboard
reads stay side-effect free. Existing server-rendered fixture tests alone do not
close this milestone.

## Economic evaluation and live progression

Keep an experiment ledger of every planned/completed/missed slot and candidate,
including HOLD, missing data, rejected entries and unknown receipts. Cost estimates
and invoices are different evidence. Exclude incomplete option paths from measured
returns without hiding the excluded denominator. Store every attempted research
configuration and use chronological development/validation/untouched evaluation,
avoiding leakage across overlapping holding periods.

Report net cash-conserving returns versus matching SPY and cash, model-off results
and eligible underlying-only signals; include spread, slippage, venue fees, all model
calls and allocated data/host costs. Separate setup selection, option selection and
management contributions. Report session drawdown/tail losses, regime/time
concentration, uncertainty and coverage. Never infer option alpha from stock OHLC,
score saturation or a profitable-looking mark.

Funding and withdrawals are external capital flows, never strategy profit or a
reason to erase losses. Freeze the cohort's funding policy; if flows are allowed,
use a contribution-adjusted benchmark or suppress the raw return comparison until
it is valid. Do not quietly increase funding to make a one-contract trade eligible.

Operational acceptance can support review of a small supervised live **research
canary**, with explicit loss limits and acknowledgement that profitability is
unproven. It does not justify autonomous scaling or a claim of demonstrated alpha.
Broader production/scale needs credible held-out net economic evidence and a
separate reviewed decision. No automatic transition, magic trade-count threshold
or model-led capital increase. Concrete broker actions, real-write code and release
activation require explicit instructions beyond this plan-only turn.

## Open inputs and stop conditions

The user has stated approximately $200 as the intended funding for a closely
monitored live research pilot. This is neither authorization to fund/activate live
trading nor a per-trade loss allowance. First evaluate a separately identified
PAPER configuration at that size; preserve the original $1,000 PAPER account,
enrollment, $1 daily/$5 total AI budgets and risk limits.

Missing inputs for later LIVE review: acceptable full-premium/per-trade/session/
total drawdown losses; actual account options permissions
and account restrictions; required real-time data entitlement; secure target-host
and independent archive/alert access. The remembered personal trading balance and
the frozen $10 simulator are not approved new funding amounts. Credentials never
belong in chat or Git. Offline M1/M2 work can proceed without these inputs.

Stop new entries on incompatible identity, stale/incomplete data, exhausted or
unknown budgets, unresolved orders, mismatched account truth, failed supervision,
alert backlog, ownership/recovery fence or unsupported exposure. Retain the reason
and unresolved evidence, alert independently, and apply only already approved
protective handling. Reopening a page or restarting a process cannot resume trading.

## Continuation discipline and completion reporting

Before editing, recover fresh GitHub branch/main/PR references and relevant current
code/documents. Use `slice2/robinhood-read-shadow`; main stays untouched and PR #1
draft until its verification gates are satisfied. Keep the frozen deployment separate.
Read this file first after README, then current status and the next milestone's code.
Do not restart strategy/broker research unless a specific implementation question,
changed primary evidence or explicit user direction requires it. The requested
October 10 AI-role pass is complete as [P0](AI_TRADER_RESEARCH_PLAN.md); continue
through its bounded delivery packages, not another open-ended research cycle.

Every slice must deliver a milestone capability or reproduce and close a concrete
blocker to it. Record the failing case, fix and acceptance evidence. Generic
hardening without such a requirement leaves the queue. Avoid micro-check turns,
repeated approvals, whole-suite reruns for document-only edits and setup churn.
For application changes, run appropriate behavioral/regression and installed-package
checks, broaden only for unresolved concerns, and push verified branch changes.
If credentials/host access block acceptance, bundle the necessary operator evidence
into one useful procedure and continue independent code work.

Update milestone status as **not implemented**, **fixture verified**, **provider
verified**, **host verified**, or **live canary accepted**, with commit/test/evidence
references. These states are not interchangeable. A passing local test never grants
provider, deployment or profitability proof. Preserve source/operator evidence
separately from our own observations and record failures openly.

Current milestone state: M0 research complete; **M1 fixture verified** with
`app.options.models`, `app.options.governor` and `tests/test_option_admission.py`.
**M2 local lifecycle core is fixture verified** with `app.options.engine`, its separate
durable local venue and `tests/test_option_execution.py`. See [OPTIONS_EXECUTION.md](OPTIONS_EXECUTION.md)
for proof and precise boundaries. **M3's completed-bar Degen/contract selection and
durable PAPER coordination are fixture verified** with `app.options.degen`,
`selection`, `coordinator` and `tests/test_degen_options.py`; see [DEGEN_PAPER.md](DEGEN_PAPER.md).
Its separate headless schema/sample capture also has fixture/native process proof;
see [OPTIONS_READ_CAPTURE.md](OPTIONS_READ_CAPTURE.md). It produces evidence only,
not an execution feed. [Optional bounded model selection](OPTIONS_MODEL_SELECTION.md)
also has fixture/native proof, including durable usage, HOLD and original admission
ceilings. The [first M4 stored observer](OPTIONS_OBSERVER.md) has fixture/native proof
for opportunities, exact positions, management, order/fill distinctions and unknown
costs. M4 browser visual acceptance and full economic/cohort evaluation remain open.
M3 authenticated normalized collection/model acceptance and M5–M8 are not complete
for options. M7 now has shared Degen/Swing PAPER candidate arbitration and a first
locked next-session daily-breakout adaptation with session-close protection.
Native bounded Swing carry and deterministic shared Scope selection now have
fixture integration. Shared Scope paid entry/management, single-session A/B/C/D
tape comparison, continuous runtime inputs and combined native Scope/Swing carry
now have fixture integration. Session-close Scope series now retain independent
accounts, closing evidence and full costs. Combined carry replay/export,
original Swing families and the mixed stock/options native owner, paid contracts,
continuous runtime and independent common-tape replay/export are fixture integrated. Scope
native execution/loss integration is fixture implemented within its explicit profile/quantity
boundaries; authentic provider and prospective performance acceptance remain open. Existing
runtime services still execute equities only; local M2 is not an options deployment.
Some underlying stock-engine/host procedures already exist and are reused, but do
not mark an options milestone complete from that prior work. Report concrete
delivered capabilities, their evidence level, and the next acceptance gate.
Do not use engineering completion percentages. LIVE readiness and profitability
remain unestablished.

## References and evidence checkpoint

- [Reasoning trader research, decision contract and completion plan](AI_TRADER_RESEARCH_PLAN.md).
- [Options/SignalFlow/broker/model research](OPTIONS_LIVE_PIVOT_RESEARCH.md) and
  [pinned source manifest](research/signalflow_options_sources.json).
- [Latest engineering and historical operator status](SLICE2_STATUS.md).
- [Second printed operator report](SHADOW2_EVIDENCE.md); first report remains in status.
- [M1 delivered options admission](OPTIONS_ADMISSION.md).
- [M2 delivered local options lifecycle](OPTIONS_EXECUTION.md).
- [First M3 Degen execution path and remaining collector gate](DEGEN_PAPER.md).
- [M3 private schema/sample acquisition and operator procedure](OPTIONS_READ_CAPTURE.md).
- [P2 entry-plan contract, native worker and durable PAPER integration](OPTIONS_ENTRY_REASONING.md).
- [Arm D replay/export, all-call accounting and stored decision/fill attribution](OPTIONS_MANAGED_REPLAY.md).
- [Paired session accounting evaluator](OPTIONS_EVALUATION.md), [sealed common tape](OPTIONS_MARKET_TAPE.md) and [native first-session A/B/C export](OPTIONS_EVALUATION_EXPORT.md), and [independent replay](OPTIONS_REPLAY.md) with [multi-session state/export](OPTIONS_REPLAY_SERIES.md).
- [M3 optional candidate model selection and cost authority](OPTIONS_MODEL_SELECTION.md).
- [First M4 private stored observer and remaining acceptance](OPTIONS_OBSERVER.md).
- [Isolated runtime](PAPER_RUNTIME.md), [host acceptance](PAPER_HOST.md),
  [bounded model acceptance](PAPER_MODEL_ACCEPTANCE.md),
  [evidence checkpoints](EXECUTION_CHECKPOINTS.md) and
  [independent archive host](CHECKPOINT_ARCHIVE_HOST.md).

Initial planning checkpoint: pre-edit branch/PR head
`a55b6bcf512669a8ebb0afa84fd271ff4deca1ad`, tree
`9399594922eea2ba59a5759281fb0d1ff72e3af2`; main
`b5359aaf396e692d2142d7e02908f1544e045ee6`, PR #1 draft. Source-of-truth/evidence
work changed documentation only. It did not install services, alter application
code, call a model/broker/provider or validate profitability. The current M1
implementation and verification checkpoint is recorded at the top of status.
