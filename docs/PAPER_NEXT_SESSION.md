# Current PAPER operator procedure

## Increase usable storage before offline reporting

The [December 22 recheck](PAPER_SCHEMA_PASSED_HOST_20261222.json) at 23:38
New York confirmed a 434,159,616-byte shortfall on the root filesystem.
Reporting never started. Preserve both cleanup claims, all receipts and
the passed candidate. No more cleanup, unchanged probes or candidate reruns.

The operator attached a separate 60 GiB volume. Keep the Droplet size
and existing disk. [Stage a copy](../scripts/paper-volume-stage.py) once
under a temporary systemd service named paper-volume-1223. Use the pinned
branch helper with argument `stage` from the installed checkout. Allow
45 minutes per pass and 95 minutes overall. The service owns its temporary
worktree. Never stop the timer, write fstab, remount or rename evidence
during staging.

- COPY_VERIFIED confirms a checksum comparison and capacity on the copy
  only. The installed path still uses root. Keep both trees.
- On a block, timeout or lost reply, inspect the unit and its PAPER_VOLUME
  journal entry. Keep partial data. Do not repeat the copy or advance.
- Before switching, verify the persistent source mount and separate
  backup plan, recheck inactivity and compare the trees again under lock.
  Retain the original as rollback. Never mount over data. Require a
  reversible mapping at the original path that prevents writes to the
  underlying disk if the volume disappears. Revalidate mounted identity,
  receipts, host headroom and review hold before any offline handoff.

## Only after confirmed cutover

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
