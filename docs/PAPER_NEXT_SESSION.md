# Current PAPER operator procedure

## Observe the existing bounded run

[The launch receipt](PAPER_MAPPING_HOST_20261222.json) identifies
`trade-bot-candidate-uqox5ypm` with helper 2ba6ebf and runtime 8c2890c.
At 14:21 New York it was running financial history, 11 minutes after
launch. The separate reporting estimate was 760,590,336 bytes short.
Preserve both reservations. Never repeat either cleanup or start command.

Use the supplied SSH command once at or after 15:40 New York on December 22.
The detached service started at 14:09:45 with a 9,000-second ceiling.
The [reporting-preview action](../scripts/paper-schema-candidate.py) uses
the unchanged [candidate reader](../scripts/paper-candidate-check.py).
Share the output. This updates Git metadata and uses a temporary detached
worktree. It never claims work, prunes cache or starts reporting.

- CANDIDATE_PENDING leaves the outcome open. Leave the service alone.
- On a failed, interrupted or incomplete result, retain the original
  evidence and diagnose that stage. Do not advance on a missing receipt.
- Require BOUNDED_CHECKS_PASSED with all three verified stages, image
  592e1c417cbb, row-checkpoint-v1 and the original release and helper.
  Review history, CALL and PUT recovery, single entry and all three repeats.
- Before the next step require a fresh reporting forecast of 8 GiB including
  the 2 GiB reserve, and 24,576 available inodes. A shortfall blocks reporting.
  The preview only checks build cache dependencies on a byte shortage with
  sufficient inodes. ESTIMATE_ONLY grants no space or deletion authority.
  Preserve the result and stop on any shortage or unverified inspection.

For a later offline follow use the [reviewed controller](PAPER_SCHEMA_CANDIDATE_20261222.md)
from a separately pinned revision including the 8d6f50d reader check.
Do not use the candidate's older follow script. No follow has been requested.
Keep the December 22 provider attempt closed, all evidence, images, backups,
accounts, timers and review hold intact. Daily PAPER stays paused. LIVE stays off.
