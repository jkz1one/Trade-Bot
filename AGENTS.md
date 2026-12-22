# Trade-Bot engineering instructions

Read `docs/SOURCE_OF_TRUTH.md` and `docs/DELIVERY_PLAN.md` before implementation.
`docs/PAPER_NEXT_SESSION.md` is the only current operator procedure. Dated proof
documents and old Git revisions are evidence, not additional launch instructions.
Latest user instructions take precedence.

Follow the approved delivery sequence and change rule in `docs/DELIVERY_PLAN.md`.
Change direction only with recorded evidence for a more efficient, logical path
that preserves the required outcome and safeguards. Routine implementation choices
within that plan remain authorized; do not create a competing work order.

## Work and review

- Before a nontrivial fix, identify the failing observable, exact artifact/config,
  supporting evidence, remaining uncertainty, likely mechanism and a discriminating
  check. Reuse the current investigation; do not create another broad test campaign.
- Read applicable official documentation for the actual dependency/protocol version.
  Cite the behavior being relied on in the decision or change description. A link
  alone does not establish correctness; inspect integration code and failure cases.
- Look for a working project helper, supported platform feature or maintained
  library before building a new component. Prefer reuse when it meets the
  reliability, safety and resource requirements. Explain any gap that needs
  custom code in the existing decision record.
- Compare a simpler established design, a targeted repair and capacity changes when
  relevant. Do not preserve growing complexity solely because it is already written.
- Review the completed diff separately for correctness, complexity, concurrency,
  accounting, recovery, performance and observability as applicable. Say when review
  is by the implementing agent; do not describe it as an independent human audit.
- Use the smallest representative regression first. Match production artifact and
  resource constraints for performance claims. Include failures and denominators.
  Synthetic success, installed unit tests and real-provider operation are distinct.
- Every experiment needs a decision it can change, a bounded cost/duration, success
  and stop conditions, and retained results. A failure changes the hypothesis or
  implementation; unchanged reruns require an explicit variability experiment.
- Do not turn one or three successful starts into a percentile/reliability claim.
  Long qualification must follow representative repeated entry/exit/recovery under
  load on the same immutable artifact; it is not a way to discover basic entry bugs.
- Preserve valid HOLD/rejection behavior. Do not relax original quote/plan deadlines,
  risk controls or strategy definitions to manufacture trades or passing fixtures.

## Capacity and scope

- One CPU/1 GiB is the measured comparison baseline, not a permanent product limit.
  Separate hardware/container capacity from risk, capital and model-spending limits.
  Use workload growth, CPU/I/O/memory pressure and user-visible latency to decide
  whether to simplify code, increase capacity or both. Do not require a new OOM to
  justify a sizing decision. Do not infer adequate capacity from idle host percentages.
- Qualify each strategy's required inputs and economics separately. Missing evidence
  stays unavailable; an engine test cannot establish strategy profitability.
- `docs/ENGINEERING_REVIEW_20261129.md` records the current findings and open decisions.
  Complete its bounded architecture/capacity decision before another cache patch or
  endurance launch. Ordinary authorized offline work does not need repeated approval.

## Repository and operator boundaries

- Work on `slice2/robinhood-read-shadow`; preserve `main`,
  `feat/event-awareness-baseline`, newer work and draft PR #1 metadata.
- The server at `/opt/trade-bot-dashboard` is operator-managed. Do not assume direct
  access or claim host checks without supplied output. Preserve deployed accounts,
  worker evidence, limits, timer and review hold. No implicit deploy/resume/reset.
- Supply one consolidated, phone-safe operator action only when host-only evidence
  is necessary; do useful independent work first. Keep long commands on one line.
- Do not use subagents unless the user explicitly requests them.
