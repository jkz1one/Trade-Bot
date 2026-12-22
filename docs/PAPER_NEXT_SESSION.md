# Current PAPER operator procedure

## Observe the existing bounded run

[The launch receipt](PAPER_MAPPING_HOST_20261222.json) identifies
`trade-bot-candidate-uqox5ypm` with helper 2ba6ebf and runtime 8c2890c.
Both storage deficits cleared at launch. No terminal result is available.
Preserve both reservations. Never repeat either cleanup or start command.

Use the supplied read-only SSH command once about 90 minutes after launch.
The service is detached. It has a 9,000-second ceiling. Use the candidate's
own [status reader](../scripts/paper-candidate-check.py) for this step.
Share the summary and [reporting forecast](../scripts/paper-storage.py).
On a shortage the command also requests disk types, sizes, filesystem
types and aggregate old private build cache estimates. It changes no storage.

- CREATED or RUNNING leaves the outcome open. Any forecast is provisional.
- On a failed, interrupted or incomplete result, retain the original
  evidence and diagnose that stage. Do not advance on a missing receipt.
- Require BOUNDED_CHECKS_PASSED with all three verified stages, image
  592e1c417cbb, row-checkpoint-v1 and the original release and helper.
  Review history, CALL and PUT recovery, single entry and all three repeats.
- Before the next step require a fresh reporting forecast of 8 GiB including
  the 2 GiB reserve, and 24,576 available inodes. A shortfall blocks reporting.

For a later offline follow use the [reviewed controller](PAPER_SCHEMA_CANDIDATE_20261222.md)
from a separately pinned revision with the first-run reader check.
Do not use the candidate's older follow script. No follow has been requested.
Keep the December 22 provider attempt closed, all evidence, images, backups,
accounts, timers and review hold intact. Daily PAPER stays paused. LIVE stays off.
