# Current PAPER operator procedure

## Increase usable storage before offline reporting

The [December 22 recheck](PAPER_SCHEMA_PASSED_HOST_20261222.json) at 23:38
New York confirmed a 434,159,616-byte shortfall on the root filesystem.
Reporting never started. Preserve both cleanup claims, all receipts and
the passed candidate. No more cleanup, unchanged probes or candidate reruns.

1. Preview the existing Droplet's [resize options](https://docs.digitalocean.com/products/droplets/how-to/resize/).
   Look for 2 vCPUs, 4 GiB RAM and 120 GiB disk within the earlier $35/month
   Droplet limit before backups and tax. Confirm availability, actual cost,
   permanent disk growth and a maintenance window with the operator.
   Keep the server running during this decision. If unavailable, review the
   [separately backed up volume option](PAPER_SCHEMA_CANDIDATE_20261222.md).
   Never mount a volume over retained evidence.
2. For an approved disk resize, verify the installed release, active timer,
   persisted review hold, idle controller and absence of running or scheduled
   work before a guarded SSH shutdown. Preserve the enabled timer and hold.
   With the server off, take a snapshot and wait for completion before applying
   the approved change. Keep all existing backups and snapshots.
3. After boot, verify the enlarged filesystem, unchanged installed release
   `2d538b7`, timer, `SESSION_STOPPED_REVIEW_REQUIRED`, idle workers,
   dashboard and SHADOW state, retained evidence and pinned image. Stop
   on any discrepancy. No deployment, account change or resume.

## After verified expansion

Use the pinned [advance-offline command](../scripts/paper-schema-candidate.py)
from `c03f79830549385359f12c6ad4dcf4d82806f8d5` once. It has no cleanup
action. It checks the prior receipts and absence of a follow claim,
then measures the evidence filesystem. Require 8 GiB
including the 2 GiB reserve and 24,576 available inodes. A fit triggers
reverification of candidate uqox5ypm on 8c2890c, followed by another
measurement. Only a continuing fit can start or schedule offline reporting
and duration. Share the summary.

- BLOCKED at STORAGE requires reviewing actual filesystem growth and the
  new forecast. No repeated polls, reserve change or cleanup.
- STARTED or OFFLINE_SCHEDULED indicates a detached service or timer.
  Use its returned status command after about 6.5 hours from actual activation.
- On another block, ALREADY_CLAIMED, a missing reply or an uncertain launch,
  inspect the indicated stage or existing trade-bot-follow-uqox5ypm record.
  Do not restart.

Keep the December 22 provider attempt closed. Preserve evidence, images,
backups, accounts, timers and review hold. Daily PAPER stays paused.
LIVE stays disabled. Offline success alone cannot authorize installation.
