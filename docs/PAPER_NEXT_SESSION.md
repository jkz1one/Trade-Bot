# Current PAPER operator procedure

## Inspect the retained build cache record

The [host result](PAPER_MAPPING_HOST_20261222.json) on ff6059f stopped
at CACHE with STILL_PRESENT. The selected record remained after the
single-ID request. Available space fell by 8,192 bytes. The current
deficit is 223,248,384 bytes. No candidate launched. Preserve the claim
and storage receipt. Do not retry the start command or clear its claim.

Use the privately supplied pinned SSH command for
[inspect-cache](../scripts/paper-schema-candidate.py) once. Share its
JSON only. The inspection verifies the storage stop, checks the local
builder and evidence device and reads the complete Buildx record list.
It does not delete cache, start a worker or modify the prior reservation.

- Check the direct and total dependent counts. Any dependent can keep
  the requested layer referenced. A zero count requires checking the
  daemon and filter behavior before drawing a conclusion.
- The group covers the selected record and its descendants. A positive
  outside_policy count prevents a group estimate. Independent leaf
  estimates exclude the group. No estimate counts toward available space.
- Stop on inconsistent evidence. Keep the 8 GiB requirement including
  the 2 GiB reserve and 24,576 available inodes. The next workload is
  still bounded offline history, recovery and repeated entry on 592e1c417cbb.

Keep the [December 22 rejection](PAPER_MAPPING_20261222.md) and the
consumed provider reservation closed. Preserve accounts, backups, images,
timers, review hold and evidence. Daily PAPER stays paused. LIVE stays off.
