# Current PAPER operator procedure

## Advance the verified candidate once

[The 15:45 New York check](PAPER_SCHEMA_PASSED_HOST_20261222.json)
reverified all three stages of uqox5ypm on 8c2890c. The reporting forecast
was short by 2,948,661,248 bytes. Keep the 8 GiB minimum including the
2 GiB reserve and require 24,576 available inodes.

Use the supplied pinned [follow-offline command](../scripts/paper-schema-candidate.py)
once. It checks the saved proofs, runtime, review hold, locks and capacity.
If needed it can prune only the [55 reviewed build cache records](PAPER_SCHEMA_CANDIDATE_20261222.md)
under the exact fingerprint from the check. It remeasures before starting
the existing offline controller. It cannot advance to release or provider.
Share the returned summary. No server result from this command is recorded yet.

- STARTED or OFFLINE_SCHEDULED means a detached service or delayed timer
  was requested. Preserve it. Use its returned status command after the
  reporting and duration window. Allow about 6.5 hours from actual activation.
- On BLOCKED, ALREADY_CLAIMED, a missing reply or any uncertainty, stop.
  Inspect the existing reporting-1222 claim, storage and launch receipts
  and any trade-bot-follow-uqox5ypm record before further action. Never
  retry cleanup, launch the candidate again or widen the selector.
- If storage remains short, review added capacity and backup coverage.
  Never credit estimated savings or spend the reserve.

Keep the December 22 provider attempt closed. Preserve evidence, images,
backups, accounts, timers and review hold. Daily PAPER stays paused.
LIVE stays disabled. Offline success alone cannot authorize installation.
