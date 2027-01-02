# Keeping the next PAPER qualification offline

December 17, 2026, New York. [Host procedure](PAPER_NEXT_SESSION.md) · [Local evidence](PAPER_OFFLINE_FOLLOW_LOCAL_20261217.json)

## Decision and scope

[The terminal server read](PAPER_PUBLICATION_PASSED_HOST_20261217.json) at 22:30:55 Eastern reverified the three receipts for `trade-bot-candidate-txlcy3pb`. Preserve that run. Repeating it would spend time and disk without testing the next requirement. Its runtime is `0126433`, its candidate helper is `4555787`, and its storage profile is `row-checkpoint-v1`. The reader at `e702795` applies the stronger entry and live-read checks. This observation came from the operator. Local calculations rechecked identity, stage order, arithmetic and ratios. The host holds the underlying files.

The prior [follow controller](PAPER_FOLLOW_20261211.md) continued to production-image checks, migration on a copy and the provider gate even with no provider date. An omitted date selected the New York date at handoff. Running each offline test manually would lose the guarded handoff and require a second launch. Another controller or larger host would leave the scope ambiguity intact.

Revision `0e6bd907af6ebd7b70f32cc64bd4a9cb0172753c` keeps the existing [controller](../scripts/paper-follow.py). The start CLI requires exactly one of `--offline-only`, `--release-today` or `--provider-session`. Only the first applies to this step. The second explicitly selects the former date-at-handoff behavior. The last retains the designated session behavior. Python 3.12 [mutually exclusive groups](https://docs.python.org/3.12/library/argparse.html#mutual-exclusion) enforce the required choice. The start parser disables abbreviations. Historical workers and receipts without the new field keep their original interpretation.

1. Offline mode requires a completed candidate and binds the selection to both the saved reservation and service action. The worker verifies the three existing stages before starting reporting. It never starts the candidate.
2. Reporting uses two consecutive scheduled slots in 335 seconds. Duration requires the matching stopped reporting proof and the same full reporting harness descriptor. It exercises six scheduled slots over 21,480 continuous seconds. The [local cutoff warning](PAPER_ENTRY_MARGINS_20261217.md) still applies. No clock, delay, admission, memory, accounting or recovery threshold changed.
3. The [existing forecasts](PAPER_STORAGE_20261217.md#before-reporting-and-duration) run before reservation, reporting and duration. The [operator sample](PAPER_REPORTING_FORECAST_HOST_20261217.json) showed 10.94 GiB available. The 6 GiB allowance still includes later work, leaving 4.94 GiB against a 2 GiB reserve. The calculation grants no disk reservation. A shortfall or unavailable measurement stops advancement.
4. End after the first failure or after duration. No release, migration, provider callback, trading account access or scheduled resumption follows from this scope. Subsequent release checks can reverify the stopped duration separately. Even a successful offline run leaves trading readiness false.

## Recovery and evidence

[systemd-run 255](https://www.freedesktop.org/software/systemd/man/255/systemd-run.html) starts a transient service asynchronously. A successful launch response proves no workload outcome. An exclusive directory claim survives a lost reply. The existing [nonblocking exclusive lock](https://docs.python.org/3.12/library/fcntl.html#fcntl.flock) rejects simultaneous controllers. Repeated matching requests return the existing reservation, and a different scope is rejected. A lost response or interruption never authorizes a relaunch. The historical unit name still contains `release-gate` even when the action is `offline-worker`. Inspect the saved scope and stage.

Terminal status reuses the [duration verifier](../scripts/paper-release-gate.py) with qualification disabled. It checks the stopped container, runtime, image, pinned sources, reporting and candidate prerequisites. The reader checks canonical paths, service identity, helper and checkout, compares the execution counts with the stopped progress and checks for changes during verification. The two summaries, progress files and host receipts use the existing bounded harness reader. The system reads the larger pinned sources only through the existing stopped verifier. This costs additional disk I/O on terminal inspection. No sampling loop or database writes were added.

Require fresh receipt and qualification digests plus both workloads' measurements under `verified_offline`. A mismatch returns `INCOMPLETE` with `OFFLINE_EVIDENCE_UNVERIFIED` and the exception class. The original files stay unchanged. An unavailable reader or an unreadable top-level receipt supplies no pass. Never use `recorded_status` from a duplicate request for acceptance.

## Local verification and limitations

Each selection used the installed Python 3.12 package, two CPUs by affinity, a 240-second maximum and warnings as errors. Counts overlap. The [results](PAPER_OFFLINE_FOLLOW_LOCAL_20261217.json) include test report hashes.

| Decision tested | Before | After |
| --- | --- | --- |
| Saved scope, first failure, completed duration and lost reply | 7 failures in 9, including one silent fall-through and six absent API cases | 9 passed |
| Fresh terminal proof and blocked provider callbacks | 16 failures in 21, including an unverified stored pass | 21 passed |
| First regression selection | 913 passed before the subsequent CLI review | Superseded by final selection |
| Missing, mixed or abbreviated scope, source links and reservation substitution | 7 failures in 25 | 25 passed |
| Final selection across 15 modules | Includes earlier cases | 993 passed, zero skips |

A separate 75-second-bounded rehearsal used real Git and detached worktrees in an isolated local clone, a reconstructed candidate header and simulated host privileges, filesystem counters, image inspection and service delivery. Losing the reply produced one simulated service request. An identical request returned the existing claim. Selecting release instead failed with `FOLLOW_BINDING_CHANGED`. Both receipts stayed byte-identical across retries. Only `scripts/paper-soak-host.py` differs from the runtime among the six reporting overlay files. The effective inputs match the [prior checked file set](PAPER_ENTRY_MARGINS_20261217.md). The new helper revision remains part of both new descriptors. No old reporting proof transfers.

The implementing agent reviewed the diff separately for launch scope, concurrency, input substitution, first-failure handling, accounting isolation, evidence retention, extra I/O and error disclosure. No target Docker, systemd, provider, broker, model service or original account was exercised locally. There is no new target reporting or duration observation.

## Maintenance signals

The server banner reported a required restart and a cloud-init notice. [Ubuntu USN-9759-1](https://ubuntu.com/security/notices/USN-9759-1) identifies OpenStack ConfigDrive instance data and lists the Ubuntu 24.04 fix at `26.2-0ubuntu1~24.04.3`. The banner alone establishes neither exposure nor credential safety. Keep raw [cloud-init instance data](https://docs.cloud-init.io/en/latest/explanation/instancedata.html) private. A root metadata query can reveal passwords.

[Ubuntu automatic reboot](https://ubuntu.com/server/docs/how-to/software/automatic-updates/) is configurable. A pending reboot alone does not establish a scheduled interruption. [logind ScheduledShutdown](https://www.freedesktop.org/software/systemd/man/255/org.freedesktop.login1.html) reports a shutdown scheduled through that interface. Check it together with the upgrade timer and reboot policy before planning the uninterrupted run. These signals cannot exclude every source of interruption. No reboot, update, alert removal or credential change was made.

## Avoiding an upgrade during qualification

The [later operator reply](PAPER_UPGRADE_WINDOW_HOST_20261217.json) reports ConfigDrive and the fixed Ubuntu 24.04 package. It shows no scheduled logind action, no printed APT reboot setting and a pending reboot. The timer showed approximately 2 hours 23 minutes remaining. The exact trigger was truncated. [Ubuntu 24.04 can restart affected services](https://ubuntu.com/server/docs/how-to/software/automatic-updates/) even when automatic reboots are off. A [previous restart wave](PAPER_MAINTENANCE_HOST_20261211.json) interrupted a candidate. The [verified December 11 policy](PAPER_MAINTENANCE_PASS_HOST_20261211.json) covered finite controllers but left Docker and containerd alone. Its current state has not been reconfirmed.

The [upstream advisory](https://github.com/canonical/cloud-init/security/advisories/GHSA-wc3f-vmp9-4rp3) concerns a provisioning password where present. The first operator command used a [cloud-init template](https://docs.cloud-init.io/en/latest/explanation/instancedata.html) to test membership of the field in a nonempty metadata mapping. Only an explicit absence marker with a successful exit could proceed. See the [prelaunch stop](#configdrive-prelaunch-stop) below. Preserve access and the alert. No login change or switch to connected operation is authorized.

### Bounded scheduling decision

Revision `7d618dd8ab12708731fa9aa8f99a189211e3f344` changes only the host follow script and its tests. A fixed wall time guessed from a truncated timer risks another interrupted run. Manual sequencing would require another overnight terminal session. Use the same service, with one transient [systemd-run timer](https://www.freedesktop.org/software/systemd/man/255/systemd-run.html) only when needed. No polling daemon, daily schedule, APT override or automatic retry is introduced.

- Read logind's shutdown state, the calendar timer's [next realtime trigger in microseconds](https://www.freedesktop.org/software/systemd/man/255/org.freedesktop.systemd1.html) and the upgrade service state. A scheduled shutdown, unusable time or non-idle service blocks the request. The existing reservation check precedes new sampling so a lost response cannot duplicate work.
- Use the existing 33,780-second ceiling as a conservative planning interval. The actual measured workloads still require 335 and 21,480 seconds. If the next upgrade is within that ceiling, choose one [relative activation](https://www.freedesktop.org/software/systemd/man/255/systemd.timer.html) 30 minutes beyond its observed trigger, rounding the delay up to whole seconds. That buffer is an engineering choice. It supplies no evidence that maintenance finished. Timer setup and host scheduling can move actual activation later. The service timeout starts with the service.
- Before candidate revalidation, reporting and duration, check shutdown, upgrade inactivity and the new forward window. For a delayed launch require the recorded delay to match its inputs, the planned time to have passed and a fresh APT timer trigger since observation. A trigger establishes no particular package outcome. A changed window, failed check or interrupted service stops advancement. No protection against other administrative actions, clock changes, daemon failure or host loss is inferred. Only stopped, reverified results count.
- The timer shares the service basename. A waiting timer projects `OFFLINE_SCHEDULED`. The saved claim stays single-use across disconnection. Missing both service and timer reports interruption. Review the original evidence rather than recreating either. A reboot can remove the transient units.

### Checks and limits

[Local evidence](PAPER_UPGRADE_WINDOW_LOCAL_20261217.json) records overlapping selections. Before the change, eight of ten checks failed including immediate dispatch in the observed window. The initial timer change still let nine of thirteen cases through the worker on changed conditions. Review exposed an unchecked delay edit and added a common-basename assertion, two failures in twenty. The latter was a consistency check, with no observed systemd naming failure. All focused selections then passed. The final installed selection passed 949 of 949 across 12 modules, with warnings as errors and no skips. Test results are local.

One isolated Git rehearsal with simulated host responses used 8,580 seconds to the next trigger and produced one 10,380-second timer request. The duplicate reused the claim and changing scope was refused. Runtime and six reporting file hashes matched the previous rehearsal. Local Jinja and shell checks allowed one valid absence and blocked eleven other cases without printing a synthetic secret. A private D-Bus exercise could not open a socket in this workspace. Local systemd 257 verified equivalent unit files with an inert executable. Ubuntu service activation, cloud-init rendering and actual host qualification remain unobserved.

The implementing agent separately reviewed the timer handoff, loss of acknowledgment, ambiguous metadata, early or missed activation, changed receipts, scope, accounting isolation and extra work. Added host observations occur at boundaries outside measured trading. No application, image, original account, acceptance check, trading deadline, storage reserve or financial setting changed.

## ConfigDrive prelaunch stop

The [operator result](PAPER_CONFIGDRIVE_HOST_20261217.json) was
`CONFIGDRIVE_REVIEW_REQUIRED`. The command at `4eca78d` matches the
previously recorded shell digest. Its first predicate exits before the
checkout, Git operations, follow claim, systemd or Docker. This observation
does not supply a query exit code or a reason for the failed predicate.
The earlier bounded pass still stands.

The initial shell guard tested for absence of the field and discarded
query errors. That conflated several outcomes. In seven synthetic Jinja
and shell probes, an absent field in a populated mapping would continue.
A null, empty or populated field, empty mapping, unexpected field type and
a failed query all produced the operator's marker. These are possible
mechanisms. There is no evidence yet identifying which occurred on this host.

The [current procedure](PAPER_NEXT_SESSION.md) uses one local read of
cloud-init's [root-readable JSON cache](https://docs.cloud-init.io/en/latest/development/internal_files.html).
The [upstream advisory](https://github.com/canonical/cloud-init/security/advisories/GHSA-wc3f-vmp9-4rp3)
identifies the affected field under `ds.meta_data`. Ubuntu [lists the installed
version as fixed](https://ubuntu.com/security/CVE-2026-122155). The version
does not resolve whether a credential was previously exposed. A field in
the private cache alone cannot show that a login still accepts it.

The operator reads only a classification. No values, fragments, digests
of credentials, metadata, account files or raw errors are requested.
[Isolated Python](https://docs.python.org/3.12/using/cmdline.html) ignores
Python environment options. The command disables core dumps in the subshell,
uses a [nonblocking open without following the final link](https://docs.python.org/3.12/library/os.html#os.open)
and checks the same descriptor for a regular root-owned file, private mode
and a size of 1 byte through 16 MiB before parsing. The size bound is local
to this diagnostic. The host and parent directory are trusted. This is
a point-in-time observation and grants no launch authority.

[Local diagnostic checks](PAPER_CONFIGDRIVE_LOCAL_20261217.json) exercised
18 synthetic cases with the fixture owner substituted for root. They cover
missing and malformed data, wrong file ownership, permissive mode, a
symbolic link, unexpected types and nonempty values including whitespace.
The fixed labels matched and no synthetic secret was printed. Inputs were
unchanged. The implementing agent separately reviewed shell ordering,
scope, privacy and the absence of any launch or account mutation.
The actual root cache, host policy and field state were not inspected locally.

## Offline handoff after authentication review

The [December 18 operator observations](PAPER_CONFIGDRIVE_AUTH_HOST_20261218.json)
resolve the ambiguity of the earlier prelaunch marker. Three private reads
reported a nonempty string. The installed package matches [Ubuntu's fixed
version](https://ubuntu.com/security/CVE-2026-122155). The reported SSH
configuration disables password and keyboard-interactive authentication
and enables public keys. The root password status is locked. The
[Ubuntu OpenSSH manual](https://manpages.ubuntu.com/manpages/noble/man5/sshd_config.5.html)
describes authentication controls and connection-specific Match rules.
A password lock does not remove SSH-key access. These checks describe the
current reported configuration. They do not exclude historical exposure,
credential reuse, connection-specific exceptions or compromise.

The field-absence predicate was too broad for the isolated offline run.
Cloud-init retaining a private provisioning field is consistent with a
patched system, and its presence alone does not make the current root
password usable. The existing fixture uses network isolation, a read-only
runtime, bounded evidence mounts, no credential mounts, no model or provider
service and no original account writes. The implementing agent reviewed
the launch scope again and removed the field-absence predicate from the
operator command only. Preserve the notice and access configuration.
Address the remaining security questions before connected operation under
the existing hardening plan. This decision is not host security certification.

The [operator procedure](PAPER_NEXT_SESSION.md) uses the same previously
reviewed launch segment at `7d618dd`. No application, controller,
acceptance threshold, risk setting or runtime image changed. The earlier
949-check local run and isolated command rehearsal remain applicable.
Shell syntax and the Git pin are rechecked. The initial failed command
never launched anything. Actual reporting and duration remain unverified.

## Target launch observed

The [operator response](PAPER_OFFLINE_FOLLOW_START_HOST_20261218.json)
confirms STARTED for `trade-bot-follow-txlcy3pb`. At 01:47:59 Eastern,
the next upgrade was about 86,263 seconds away, beyond the existing
33,780-second planning ceiling. No timer delay was required. Offline-only
scope is true, provider session is null and LIVE is false. The nominal
335-second reporting and 21,480-second duration workloads total 21,815
seconds. Counting from the sampled start places their earliest nominal
finish at 07:51:34 Eastern, before setup and stopped verification. The
launch receipt does not establish that reporting started or passed,
and contains no new resource measurements. Read the existing reservation
through the current operator procedure. Preserve all earlier evidence.
