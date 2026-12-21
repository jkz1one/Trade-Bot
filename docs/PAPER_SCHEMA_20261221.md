# Equity quote schema change • December 21, 2026

[Operator evidence](PAPER_SCHEMA_HOST_20261221.json) · [Current procedure](PAPER_NEXT_SESSION.md) · [Repair 8c2890c](https://github.com/jkz1one/Trade-Bot/commit/8c2890c9cf369b08de0655115f5cb25b10ba1ffd)

## What failed

The operator verified the five-file backup and the catalog digest in the
provider receipt for the 10:05 a.m. New York reservation. The gate on
runtime `0126433` stopped at `VALIDATE_PLAN` with `SchemaContractChanged`.
Discovery returned metadata. No market read completed, no model request
ran and no order was submitted. The original owner was unchanged. No fresh
sample started the five-minute installation window. The blocked reservation
is consumed.

The change list compares with the packaged base. The [December 3 repair](PAPER_SCHEMA_IDENTITY_20261203.md)
already covers the optional history notice, the outer equity symbol and the
required row keys. The fourth path adds `data.not_found` to equity quotes.
A plain array of strings produced a different structural fingerprint.
Reconstructing the optional nullable array using the reviewed history
field matched the exact reported structure
`14fcc6a7745ee3920709df5ad5f48d539ff4c47b4ccc54f2dcff503b7898524e`.
Description text remains unobserved locally. The host replay checks the
complete original digest separately.

## Decision and boundaries

The [MCP output schema contract](https://modelcontextprotocol.io/specification/2025-06-18/server/tools#output-schema)
requires matching structured results and recommends client validation.
JSON Schema defines [required properties](https://json-schema.org/understanding-json-schema/reference/object#required)
separately from their allowed types, and [array items](https://json-schema.org/understanding-json-schema/reference/array#items)
constrain each element. Permit precisely this optional field with null or
a string array at this path. Reserve its name against the existing optional
scalar exception. Keep the original schema, raw batch, validation and
enrollment intact. Extra CPU or an unchanged retry cannot repair a
deterministic contract rejection. Ignoring all unknown fields would lose
a signal that a quote may be unavailable.

- A missing field, null or an empty list allows the existing checks to run.
  Catalog and input readiness require complete, consistent coverage.
- For partial continuous-feed batches, report a missing subject, exclude a
  contradictory quote and retain usable peers. Duplicate or unexpected
  missing identities reject the batch. All rows still require the existing
  quote identity, validation and timing checks before use.
- No extra provider call, persistent cache, financial write, new execution
  path or change to strategy, eligibility, deadlines or spending limits.

## Verification and next decision

The implementing agent reviewed the diff and compared both Git trees.
Only three application files differ from `0126433`. The release also
includes later test and host tooling. On the previous reader all ten
selected new checks failed. With the repair, 51 focused checks passed.
The final installed-package run on Linux CPython 3.12.16 with pinned
dependencies and warnings as errors passed **603 of 603** in 43.32 s.
This includes 81 revision pairings, valid and contradictory input probes,
partial feed retention, restart recovery, and 12 host-helper checks.
The latter use mocked host operations. The local package check does not
measure the server or establish that Docker or current provider reads work.

The [helper](../scripts/paper-schema-check.py) checks the retained failure
and original metadata identity, builds once from committed inputs, checks
the image and runs its installed reader against the packaged baseline
and retained plan with no network or host mounts. It never opens the
OAuth store. The existing builder has a 1,200-second timeout. Replay has
a 30-second process alarm and 45-second client timeout. The private
build directory prevents a second attempt from overwriting this build.
Plan 2 GiB of temporary growth plus 2 GiB reserve on the staging and
Docker filesystems. This is an allowance, not a measured upper bound.
The post-build candidate forecast is separate and excludes cleanup.
No cleanup is authorized.

Stop at the first failed check or report the image ID and space forecast.
An offline pass verifies the failed plan only. Test authentic inputs with
separate authorization before longer work. Keep the same immutable image
through fresh qualification and require a current provider pass before
any reviewed paused installation. The prior offline receipts belong to
`0126433`. Preserve the extra backup, original account and review hold.
