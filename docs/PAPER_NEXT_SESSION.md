# Current PAPER operator procedure

## Check clock health and the selected cache record

[The December 22 replay](PAPER_MAPPING_HOST_20261222.json) reproduced an
option timestamp ahead of receipt and check. The input attempt is closed.
Do not use the earlier timer, provider launch or first replay command again.

Use the privately supplied single root SSH command for the
[clock comparison](PAPER_MAPPING_20261222.md). It runs the updated
[offline helper](../scripts/paper-mapping-replay.py) in a temporary
checkout with the selected build cache ID. Only the helper checkout is
removed. Share the JSON only. Keep free-form logs, addresses and raw
records on the host.

Check the three samples in order. Positive maximum offsets mean a source
ahead of its own receipt. Counts use unrounded comparisons. Check host
synchronization separately. If synchronization is unavailable or timing
suggests a local problem, investigate before a fresh provider request.
No result here makes the third sample usable.

Inspect the filtered cache estimate and actual filesystem forecast. Stop
on an unavailable or ambiguous result. No deletion without explicit
approval, a fresh record check and a new free-space measurement afterward.
Keep the full 8 GiB forecast including the 2 GiB reserve. Once the
forecast passes, the next stage is bounded offline history, recovery and
entry on retained image 592e1c417cbb. No rebuild or release approval here.

Preserve the original account, five-file backup, images, evidence, review
hold and previous installation watcher. Daily PAPER stays paused. LIVE
stays disabled.
