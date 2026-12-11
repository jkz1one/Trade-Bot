# Finite qualification jobs during host maintenance

## Evidence and decision

The follow-up [operator journal](PAPER_MAINTENANCE_HOST_20261211.json) shows a
host-wide restart wave, including the candidate, while `unattended-upgrade` was
active. This strongly supports package maintenance as the interruption trigger.
The excerpt does not contain an audit identifying the exact restart caller. The
original candidate remains interrupted and unqualified; preparation success does
not establish that its remaining trading phases would have passed.

Ubuntu 24.04's documented automatic library-restart behavior matches this failure.
Use its scoped service override for the four finite qualification controllers.
This is a targeted continuation of the [delivery plan](DELIVERY_PLAN.md), not a
change to the trading design or acceptance requirements. A replay engine cannot
turn interrupted continuous evidence into a pass. More CPU or longer trading
timeouts cannot prevent an externally requested service stop. Disabling all
updates would affect unrelated services unnecessarily.

## Implementation

`scripts/paper-maintenance-check.py prepare` checks the paused host, refuses active
APT daily-upgrade maintenance, records the installed needrestart version, and
atomically installs one root-owned drop-in. The anchored rule matches only
`trade-bot-{candidate,preflight,provider,release-gate}-<eight-character-id>.service`.
It defers their needrestart library restart until these bounded jobs exit. It does
not change update timers, Docker/containerd policy, or trading services.

The helper evaluates the actual trusted root configuration with Perl, including
its drop-ins. It requires all matching finite-service overrides to reject restart
and verifies representative unrelated units have unchanged selections. Existing
different or unsafe policy files are refused, never overwritten. Both the exact
policy and effective selections are rechecked after the probe. The drop-in remains
installed if a later check fails; subsequent preparation verifies it idempotently.

A disposable systemd service then runs with `RuntimeMaxSec=5`, `TimeoutStopSec=5`
and `Restart=no`. Its actual SIGTERM must produce the persisted interruption
receipt. The launcher waits at most 25 seconds. Only `MAINTENANCE_CHECK_PASSED`
returns success to the next command; failed or interrupted preparation blocks
candidate launch. This proves host termination/receipt handling, not a package
update simulation or protection from manual restarts, package maintainer scripts,
daemon/container termination, or reboot.

The candidate tolerates at most two failed read-only Docker inspections, stopping
on the third failure across a stage. It retains the count and original stage
deadline. Isolation errors, failed workloads, launches, financial actions and
terminal qualification are never retried. An unavailable observation is not a
successful workload result.

The launch review also found a gap before the candidate received its child evidence
path. The soak launcher now saves the first create/start failure before cleanup,
including TERM and lost acknowledgments. Cleanup resolves only its unique generated
name or exact container ID and verifies full image/isolation identity before stop.
Cleanup failure is retained separately. A confirmed launch followed by an unavailable
first Docker observation returns its evidence path explicitly as unavailable, so the
controller can track the worker; neither creation nor start is repeated.

No application or dependency bytes change. Reuse runtime
`e88cb0623529d3f106744de66681f5a852e833fa` and image
`sha256:905a55cccd0b23936a87c62c35c611f2e450686f653da120839082e9e5f77334`.
New controller evidence is required, but a rebuild is not. Original account,
enrollment, limits, review hold and failed receipts remain intact.

## Validation and next decision

[Local validation](PAPER_MAINTENANCE_VALIDATION_20261211.json) passes 497 installed-package
checks across nine affected suites, with no failures or skips. An initial collection
error from the external test bootstrap is retained; its path correction changed no
application or test code. Validation distinguishes real
Perl/filesystem/signal checks from doubled Docker/systemd calls. Review covered
configuration loading and scope, first-cause persistence, no replay, fixed
observation budgets and launch cleanup. This is automated engineering review,
not an independent human audit or target-host acceptance.

The [current operator procedure](PAPER_NEXT_SESSION.md) installs and verifies the
scoped correction, runs the short host probe, then starts one fresh candidate on
the retained image. If preparation fails, inspect its evidence instead of running
the expensive candidate. The existing loaded recovery, repeated entry, activity,
duration and authentic-provider acceptance remain required. No connected PAPER
resume, live order or profitability claim is established by this repair.

## Primary references inspected

- [Ubuntu 24.04 needrestart change](https://discourse.ubuntu.com/t/needrestart-changes-in-ubuntu-24-04-service-restarts/44671): APT transactions can restart affected services automatically; `override_rc` permits a scoped service exclusion.
- [needrestart 3.6 configuration](https://sources.debian.org/src/needrestart/3.6-4%2Bdeb12u3/ex/needrestart.conf/): the main configuration loads `conf.d` itself. Verification evaluates that entry point rather than inventing a separate inclusion order.
- [Current upstream configuration](https://github.com/liske/needrestart/blob/master/ex/needrestart.conf) and [implementation](https://github.com/liske/needrestart/blob/master/needrestart): newer files call `set_verbosity` around drop-ins. With no quiet/verbose CLI flags, the verifier's no-op preserves service-selection semantics. Unknown configuration code fails the check.
- [systemd service behavior](https://www.freedesktop.org/software/systemd/man/255/systemd.service.html): runtime expiry stops the disposable service. `Restart=no` alone does not prevent an explicit restart request.
