# Current PAPER operator procedure

## Switch the verified copy and advance offline

The [December 23 host journal](PAPER_SCHEMA_CANDIDATE_20261222.md) confirms
COPY_VERIFIED. The duplicate stopped at EXISTING_COPY. Do not repeat staging.
The original remains authoritative until the switch succeeds.

Use the pinned [switch-offline helper](../scripts/paper-volume-switch.py)
once in a transient paper-switch-1223 service from the installed checkout,
with a detached helper worktree. Keep the timer, review hold, accounts,
images and backups. No fstab changes. The helper checks the device, systemd
mount file, space and inactive workers under the existing locks. It repeats
only the read-only checksum comparison. It renames the original to
`/var/lib/trade-bot-paper-soak.root-1223`, protects the empty underlying
directory against writes and starts a persistent systemd bind mount.
It checks the mounted inode and enablement before calling advance-offline
in the same revision. Require 8 GiB including the 2 GiB reserve and
24,576 available inodes. The existing handoff revalidates the image,
three passed receipts, host resources and space before launch.

Inspect PAPER_SWITCH in the unit journal if SSH disconnects. On an
uncertain result do not repeat either action. Check the unit, mount
identity and both trees before any repair. If the original was renamed,
keep it intact. Before rollback, exclude pending services and workers,
preserve any new volume writes separately, disable and stop only the new
bind unit, verify an empty unmounted placeholder, remove its immutable
flag and replace that empty directory with the retained original. Never
restore stale evidence over newer work. Root remains short of space.

After the workers stop, plan a separate volume snapshot and restore check
before relying on new evidence for promotion. Keep the original until
explicit retirement approval. No reboot test or snapshot is established.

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
