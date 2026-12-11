# One PAPER runtime artifact — December 2, 2026

Status: candidate implementation reviewed and locally checked. No host execution,
deployment, resume, migration or full-duration pass is established here.

## Decision before implementation

The November 28 entry pass and failed duration launch used different image IDs
from the same source revision. The failure also had less original admission time
remaining. Neither observation proves that rebuilding caused the entry failure.
The independently demonstrated release flaw is that the old qualification image
and production image have separate Dockerfiles, installed dependency sets and
entrypoints, and `paper-release.py` builds again after qualification.

Use `Dockerfile.shadow` once for new qualification and later release handoff.
Keep its normal runtime packages, installed application, default user and command.
Include immutable offline helper files and install their five pinned helper
packages in a separate `qualification-deps` directory (`packaging` already exists
in the unchanged build closure). Only an explicit fixture
bootstrap appends that directory to its import path. Native children start a new
isolated interpreter and do not inherit it. This adds inert files to the image;
it does not install pytest or Ruff into runtime site-packages. Ruff is not shipped.
The historical separate soak Dockerfile remains a development/historical option;
its image cannot satisfy the new production-artifact receipt.

Alternatives considered: mounting a host test tree and dependencies over the
runtime requires extra source pins, immutable mounting and import-boundary checks;
Docker mounts can hide existing image files. A derived test image still has a
different image identity. Installing all development dependencies globally is
simpler but changes application import resolution unnecessarily. Inert in-image
support with explicit loading keeps one image and no executable bind mount.

New v4 host receipts bind the production artifact kind and Dockerfile/build-input
hash. Historical v1–v3 status/qualification meanings remain readable; they are not
upgraded into production-image evidence. Short-stage reuse requires the v4 entry
predecessor and its independently pinned terminal evidence. The release preflight
requires the matching v4 repeated-entry receipt, rechecks its evidence and uses
the exact image ID in every subprocess. There is no build fallback when an image
pin is supplied. The release result says read checks completed, not fully qualified.

Deployment and new duration starts remain blocked: fresh-account entry repetition
is not supported financial-history capacity, same-owner controller recovery,
endurance or provider/strategy qualification. The existing activation/rollback
code remains regression-tested behind the blocked promotion boundary.

## Official behavior used

- [Docker build contexts](https://docs.docker.com/build/concepts/context/): a tar
  stream is the filesystem context and `-f` resolves within it. Both builders use
  an allowlisted `git archive` of a clean commit, retaining archive and build log.
- [Docker run](https://docs.docker.com/engine/containers/run/): positional commands
  replace CMD; ENTRYPOINT requires an explicit override. Offline runs explicitly
  select Python in the same image; normal production CMD and USER stay unchanged.
  The existing connected and offline launchers both explicitly use UID 0; the
  Dockerfile default UID does not imply their effective worker UID.
- [Docker bind mounts](https://docs.docker.com/engine/storage/bind-mounts/): mounts
  hide existing data and are writable unless read-only is requested. Qualification
  mounts only disposable evidence and a read-only caller manifest; the stopped
  verifier mounts the evidence read-only as well.
- [pip install target](https://pip.pypa.io/en/stable/cli/pip_install/#cmdoption-t):
  `--target` installs into the designated directory. `--no-deps` uses the explicitly
  pinned closure instead of resolving extra runtime dependencies.
- [Python 3.12 isolated mode](https://docs.python.org/3.12/using/cmdline.html#cmdoption-I):
  `-I` excludes the script/current directory and user site and ignores PYTHONPATH.
  Fixture code exposes only its tests namespace and explicit helper path; it must
  not put the application source checkout ahead of the installed application.

These are interface contracts, not a Docker-version or host-performance claim.
The production base remains Python 3.12.15 slim-bookworm. A mutable base tag can
produce a different build; the retained immutable image ID, not the source SHA or
tag alone, is what later stages reuse.

## Bounded verification plan

First check source/config identity, isolated helper imports, invalid/stale receipts,
changed image/manifest/resources, historical receipt compatibility, no rebuild on
reuse or install failure, and activation rollback ordering. Use one local isolated
bootstrap check to exercise helper imports with a separate target directory and
an actual native child. No new six-hour run. Docker is unavailable in this workspace;
Docker orchestration tests simulate inspect/create/start and must be labeled so.
Stop on a failed invariant; retain failures and the corrective diff. The supported
financial-history envelope remains the next separate performance obligation.

## Results and limits

[Machine-readable result](PAPER_RUNTIME_ARTIFACT_20261202.json) retains the exact
build-input hash, application identity, test sources, counts and intermediate
failures. Final combined result: **490 passed, zero failed/skipped**, 19.17 seconds
reported by pytest. This is a relevant regression suite, not the whole repository.
The installed app matches all 343 source files and the existing 60 runtime pins.
Python is 3.12.16 and SQLite is 3.53.1 locally, distinct from the image's unbuilt
Python 3.12.15 base. No production `app/` file changed in this work item.

The actual isolated import check creates a separate runtime environment without
pytest, explicitly loads copied qualification dependencies, and places a raising
source `app/__init__.py` plus PYTHONPATH trap outside the installed package. It
then runs a real native snapshot/reconciliation, existing CALL and PUT tests for
partial entry/exit fills and settled sale credits, and a fresh isolated child
that still cannot import pytest. All pass. This tests the import contract, not
Docker layers or host latency. Package roots are linked from the existing local
installation; fixture dependencies are copied to a separate target directory.

Simulated host checks cover immutable image/config changes, build allowlisting,
changed manifests/resources/evidence, v3/v4 compatibility, stopped verification,
reuse without rebuild, missing-image refusal, release pin propagation and rollback
ordering. The allowlisted Git archive is real; Docker build/inspect/create/start
responses in those tests are simulated. The native two-generation pipeline also
runs against the actual installed app, preserves source inputs/account identity
and verifies the authenticated read-only dashboard response.

Initial failures were retained rather than counted as passes. They exposed a
missing copied helper, root/umask assumptions in host fixtures, an omitted explicit
source helper in the isolated import fixture, an incorrect singular snapshot
field assertion, and test-runner imports outside the installed package. The
production identity and permission checks were preserved. The final runner uses
isolated Python, an explicit tests namespace and empty pytest `pythonpath`, inside
a root user/network namespace with loopback only. The targeted correction passed
38 checks before the final combined run. Counts for earlier partial runs are in
the result JSON; they are not independent repetitions or reliability estimates.

Lock regeneration/check and `git diff --check` pass. New files and changed core
modules pass Ruff; 11 existing diagnostics in older modified files remain, with
no new diagnostic counts relative to the base. No repository-wide lint pass is
claimed.

## Review by the implementing assistant

- **Correctness:** one build recipe and allowlisted committed context; a separate
  clean-commit check prevents working-tree substitution. v4 image labels, release,
  command, user, workdir, manifest and exact image ID are checked. Old evidence
  retains its historical meaning. Native imports stay within the installed app.
- **Complexity:** one small shared build/image helper replaces separate build
  implementations. The legacy soak recipe stays only for historical/development
  use. No persistent native process, mutable executable mount or runtime cache
  was introduced. Fixture packages add image content but not runtime imports.
- **Concurrency/accounting:** production app and financial authority are unchanged.
  Existing host locks, active-worker refusal and review-hold preconditions remain.
  Offline fixtures retain disposable data and no network/credentials. This work
  makes no concurrent live-worker compatibility claim.
- **Recovery:** missing or changed image/evidence fails closed before provider or
  timer work; pinned installation refuses a rebuild. The existing rollback path
  passes the previous configured image ID explicitly. Full deployment stays blocked
  and its activation/rollback paths are tested only with a stubbed qualification.
- **Performance:** no new performance conclusion. Helpers load only in qualification;
  v4 `/tmp` is 128 MiB, matching connected worker launch, rather than the prior
  fixture's 256 MiB. Its effect under actual Docker needs host verification.
- **Observability:** v4 receipts identify the production artifact kind; release
  read checks report `CANDIDATE_READ_CHECKED`, not full qualification. Build
  archive/log, original failures and independent terminal verification remain.

Next establish the supported financial-history envelope and continuous-controller
recovery, then exercise this exact production image on the resized host. A v4
short pass permits repeated-entry verification only; neither authorizes deployment
or six-hour endurance. Sustained provider feed, strategy inputs/economics and
connected acceptance remain separate obligations. No server action is requested
by this local implementation record.
