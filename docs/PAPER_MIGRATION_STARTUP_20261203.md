# Migration helper startup repair

December 3, 2026. The first operator launch of helper revision
`d1ec6a937606a6f5fe9fcfb0050673691b6ee03d` exited before a migration result was
written. This was a diagnostic-helper defect, not evidence that the account
migration itself failed. Daily PAPER remains stopped.

## Observation and mechanism

The operator's retained directory is
`/var/lib/trade-bot-paper-soak/trade-bot-migration-check-ha7c2rva`.
The helper reused qualified runtime image
`sha256:70319495246ed723eacc0e1f3ba21f83ef5e583d3484fa89057fd660bdee530b`,
under 2 CPU/2 GiB, with the source mounted read-only. The container ran from
20:30:04.994583734 to 20:30:05.236273531 UTC, exited 1, had no restart or OOM,
and returned an empty `result`. Authentication and recovery were not reached.
The original failed receipt and log must remain intact.

The launcher mounts the helper at `/probe.py`. Its module-level
`Path(__file__).resolve().parents[1]` raises `IndexError: 1` at that location:
`/probe.py` has only one ancestor. The defect was reproduced by executing the
unchanged helper at that exact path in a private mount/user/network namespace,
before argument parsing. The operator traceback was requested but is not yet
available; the identified startup defect does not depend on guessing its text.

The prior tests imported the helper from its repository path and inspected Docker
arguments separately. They did not execute the relocated child. The implementing
agent missed that integration boundary in review. No capacity increase or runtime
change addresses this deterministic path error.

## Repair and validation

Host-only imports now resolve sibling helper files with `Path.with_name`, removing
the unused repository-root calculation from child startup. Application imports
occur inside the child's result-recording block. A missing child result is
explicitly labelled `MIGRATION_RESULT_MISSING`, with the retained worker-log path
included in the host receipt.

The new regression executes the actual child CLI at `/probe.py`, isolated Python
with warnings as errors, a read-only root and source, a separate writable evidence
mount, and no external network. It performs real SQLite copy, migration,
idempotence and publication on a disposable legacy owner, then checks the original
file identities. No path handling or migration call is mocked. It passed, along
with the existing legacy/already-migrated, corrupt-authority, active-lease,
output-protection, resource/mount and host-timeout checks: **9 passed in 8.72s**.
Ruff and whitespace checks pass after adding the explicit test subprocess
`check=False` argument. No application code, dependency, financial policy or
qualified image changed.

This is a local path/mount regression, not a Docker or real-account qualification.
Bubblewrap was available locally; tests explicitly skip this namespace case where
its prerequisites are absent. Docker remains unavailable in the local executor.
The implementing agent reviewed the final diff for path portability, source
preservation, failure visibility and unchanged image/resource/account boundaries.

## Official references and next action

- [Python 3.12 pathlib](https://docs.python.org/3.12/library/pathlib.html#pathlib.PurePath.parents)
  defines `parents` as the finite ancestor sequence. The documented root-parent
  behavior does not create another element in that sequence. `with_name` selects
  siblings without assuming repository depth.
- [Docker bind mounts](https://docs.docker.com/engine/storage/bind-mounts/)
  distinguishes host source from container destination. The executable sees
  `/probe.py`, not its deeper host worktree path; the original account mount
  remains explicitly read-only.

The repaired helper subsequently passed copy-only migration and authentication
[on the host](PAPER_MIGRATION_HOST_20261203.json), then started continuous recovery
in the same qualified image. Preserve the original failed receipt. These completed
entry and migration-copy checks do not need repeating without a changed source or
artifact. Host recovery and production handoff remain open. The current operator
procedure is [PAPER_NEXT_SESSION.md](PAPER_NEXT_SESSION.md).
