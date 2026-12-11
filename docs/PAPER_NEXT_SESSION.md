# Current PAPER operator procedure

Updated December 11 New York, 2026, under the approved delivery plan.

## Current result

Candidate `trade-bot-candidate-yfqyo5q6` did not finish. Its preparation passed,
then the controller received SIGTERM and terminated its owned recovery worker.
The service was started again and refused replay. Containerd also started in that
interval. The [retained evidence](PAPER_CONTROLLER_INTERRUPTION_HOST_20261210.json)
does not identify who or what requested the restart. Do not attribute it to a
keyboard action or an application timeout.

Preserve candidate, recovery `trade-bot-recovery-check-qv1avp0q`, and image
`sha256:905a55cccd0b23936a87c62c35c611f2e450686f653da120839082e9e5f77334`.
The runtime is `e88cb0623529d3f106744de66681f5a852e833fa`. No bounded pass exists
for it. The controller repair changes host helpers only; it does not require
rebuilding these application bytes. Old `fd36022` passes do not qualify this image.

## Next action: identify the service restart trigger

One read-only action, already requested in chat. Do not repeat it if output has
already been provided. It changes no services, settings, accounts or evidence.

```bash
journalctl --utc --since "2026-12-10 06:34:00 UTC" --until "2026-12-10 06:37:00 UTC" --no-pager -o short-iso | grep -Ei 'needrestart|unattended|apt-daily|Stopping|Stopped|Starting|Started|restart' | tail -n 100
```

Provide that output for diagnosis. If it does not identify the trigger, keep the
cause unknown and narrow the read-only investigation; do not infer package updates
solely from timing. Do not restart the candidate service or launch a replacement
qualification before the cause and narrow mitigation have been established.
`Restart=no` does not prevent an external maintenance restart.

## Remaining execution order

After the trigger is resolved, verify the host service behavior with a short
controlled disposable check. Reuse the retained immutable runtime with the repaired
helper, then complete loaded CALL/PUT recovery, entry and repeated entry. Each
attempt gets new evidence; an interrupted workload is never resumed into a pass.
Follow with the matching short activity/reporting proof and the 21,480-second
measured duration. The accelerated session proof is not a six-hour runtime pass.

The existing release controller then verifies production-image/helper compatibility,
sealed migration on an account copy, authentic DEGEN SPY/QQQ observations and
model metadata authentication. A closed market performs no provider calls and does
not invalidate completed offline proof. [Release contract](PAPER_RELEASE_GATES_20261207.md).

The current blocked step is host interruption attribution. No new launch command
is published here until its correction has been reviewed against the evidence.

## Paused boundary

The original owner, enrollment, $1,000 PAPER bankroll, model/risk budgets, scheduler
and review hold remain unchanged. Installation and connected PAPER resume remain
separate controlled actions. No authentic structured model response, complete
connected trading session, profitable strategy or $200 live pilot is established.
LIVE remains disabled. The last confirmed deployment remains
`2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`.
