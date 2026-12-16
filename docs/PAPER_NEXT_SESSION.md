# Current PAPER operator procedure

December 16, 2026, New York. The `0126433` BUILD candidate is stopped and failed.
Its inner combined workload passed, but the parent recovery controller raised
`ModuleNotFoundError` before recording the required lifetime memory evidence.
[Supplied result](PAPER_COMBINED_HOST_20261216.json) and
[repair/validation](PAPER_RECOVERY_IMPORT_20261216.md).

Preserve candidate `/var/lib/trade-bot-paper-soak/trade-bot-candidate-wo6jkjco`
and recovery `/var/lib/trade-bot-paper-soak/trade-bot-recovery-check-8jhxpi2p`.
The old BUILD launch is withdrawn. A separately pinned repaired harness will
reuse the exact image through the existing PINNED_IMAGE candidate path; do not
rerun the old harness, edit its failed record or start duration.

Runtime: `0126433ae39f4e960718caf771af5f3d63afe969`.
Image: `sha256:ac2738fce3ec56a41743985993341162c3371480d4a59a764fff3f99bca48cec`.
The full host traceback was requested; the compact result names only its class.
The replacement launch command will be pinned after publication of the repaired
harness. Preserve account, limits, enrollment, timer, review hold and deployment.
