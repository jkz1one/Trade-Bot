"""Offline entry-plan contract and deterministic review; never execution authority."""

from app.options.models import parse_underlying
from datetime import datetime, timedelta
from decimal import Context, Decimal, localcontext
from typing import Annotated, Literal

from pydantic import Field, ValidationInfo, model_validator

from app.mixed.entry import StockEntryEvidence
from app.mixed.portfolio_accounting import PortfolioHistory
from app.options.degen import DegenScan
from app.options.engine import clock, fingerprint
from app.options.governor import admit_option
from app.options.models import (
    Money,
    Name,
    OptionAccount,
    OptionAdmission,
    OptionLimits,
    OptionProposal,
    OptionQuote,
    OptionRecord,
    SessionWindow,
    UnderlyingObservation,
)
from app.options.scope_reasoning import ScopeReasoningEvidence
from app.options.selection import DegenCandidate, SwingCandidate
from app.options.swing import SwingScan

Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
MAX_PACKET_BYTES = 256 * 1024


class EntryReasoningPolicy(OptionRecord):
    mixed_shortlist: Literal["mixed-choice-only-v1"] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    mixed_selection: Literal["mixed-paid-entry-v1"] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    version: Literal["option-entry-reasoning-v1"] = "option-entry-reasoning-v1"
    scope_carry: Literal["shared-scope-carry-v1"] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    scope_selection: Literal["scope-fixed-plan-v1", "scope-fixed-shortlist-v1"] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    scope_carry_shortlist: Literal["scope-carry-shortlist-v1"] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    max_horizon_seconds: int = Field(gt=0, le=21600, strict=True)
    max_carry_horizon_seconds: int | None = Field(
        default=None, gt=21600, le=5184000, strict=True, exclude_if=lambda v: v is None
    )
    max_target_fraction: Money = Field(gt=0, le=Decimal(".1"))
    max_trigger_fraction: Money = Field(gt=0, le=Decimal(".1"))
    minimum_reward_risk: Money = Field(gt=0, le=100)

    @model_validator(mode="after")
    def combined(self):
        if self.mixed_shortlist is not None and self.mixed_selection is None:
            raise ValueError("Mixed shortlist requires complete mixed entry evidence")
        if self.mixed_selection is not None and self.scope_selection == "scope-fixed-shortlist-v1":
            raise ValueError("Mixed full reasoning cannot use the old shortlist adapter")
        paired = self.scope_selection is not None and self.max_carry_horizon_seconds is not None
        shortlist = paired and self.scope_selection == "scope-fixed-shortlist-v1"
        if paired != (self.scope_carry is not None) or shortlist != (
            self.scope_carry_shortlist is not None
        ):
            raise ValueError("Shared Scope carry reasoning requires explicit full-plan enrollment")
        return self


class EntryOpportunity(OptionRecord):
    candidate: DegenCandidate | SwingCandidate
    scan: DegenScan | SwingScan
    quote: OptionQuote
    underlying: UnderlyingObservation
    session: SessionWindow
    evidence_ids: tuple[Digest, Digest, Digest]

    @model_validator(mode="after")
    def references(self):
        if self.evidence_ids != tuple(
            fingerprint(x) for x in (self.scan, self.quote, self.underlying)
        ):
            raise ValueError("Evidence IDs must name the exact supplied scan and quotes")
        return self


class EntryPacket(OptionRecord):
    """Created by trusted software from admitted evidence, never from model output."""

    version: Literal["option-entry-packet-v1", "portfolio-entry-packet-v2"] = (
        "option-entry-packet-v1"
    )
    portfolio_history: "PortfolioHistory | None" = Field(
        default=None, exclude_if=lambda v: v is None
    )
    mode: Literal["PAPER"] = "PAPER"
    decision_id: Digest
    cycle_key: Name
    model_configuration_hash: Digest
    as_of: datetime
    valid_until: datetime
    account: OptionAccount
    limits: OptionLimits
    policy: EntryReasoningPolicy
    stocks: tuple[StockEntryEvidence, ...] = Field(
        default=(), max_length=24, exclude_if=lambda v: not v
    )
    opportunities: tuple[EntryOpportunity, ...] = Field(max_length=24)
    scope: ScopeReasoningEvidence | None = Field(default=None, exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def preflight(self, info: ValidationInfo):
        if (self.version == "portfolio-entry-packet-v2") != (self.portfolio_history is not None):
            raise ValueError("Explicit portfolio entry packet and original history required")
        expected_key = "degen:" + str(int(self.as_of.timestamp()) // 300)
        if self.portfolio_history is not None:
            from app.mixed.accounting import _reconstruct, reconstruct
            from app.mixed.governor import _account

            expected_key += ":portfolio:0"
            h = self.portfolio_history
            # JSON validation just parsed every nested history field. Python
            # inputs may contain unchecked model_copy instances, so still reparse
            # those before replay. Neither path retains validation across calls.
            with localcontext(Context(prec=192)):
                projected = _reconstruct(h) if info.mode == "json" else reconstruct(h)
                candidate_account = _account(
                    h, projected, self.account.reconciled, self.account.entry_halted
                ) if self.opportunities else None
            if (
                (
                    h.account_id,
                    h.population_id,
                    projected.ledger.cash,
                    projected.ledger.settled_cash,
                )
                != (
                    self.account.account_id,
                    self.limits.population_id,
                    self.account.cash,
                    self.account.settled_cash,
                )
                or h.captured_at != self.as_of
                or projected.reserved_cash != self.account.reserved_cash
            ):
                raise ValueError("Original portfolio model account binding changed")
        if (
            self.cycle_key != expected_key
            or not self.as_of < self.valid_until
            or self.valid_until.timestamp() > (int(self.as_of.timestamp()) // 300 + 1) * 300
        ):
            raise ValueError("Packet must expire within its original five-minute opportunity")
        if self.stocks and self.policy.mixed_selection is None:
            raise ValueError("Stock reasoning requires explicit mixed enrollment")
        if len({o.candidate.candidate_id for o in self.stocks}) != len(self.stocks):
            raise ValueError("Unique stock reasoning candidates required")
        for o in self.stocks:
            if (
                o.as_of != self.as_of
                or o.account.account_id != self.account.account_id
                or o.history.population_id != self.limits.population_id
                or o.history.policy.options.model_copy(
                    update={
                        "exit_fee_per_order": Decimal(0),
                        "exit_fee_per_contract": o.history.policy.options.exit_fee_per_contract
                        + o.history.policy.options.exit_fee_per_order,
                    }
                )
                != self.limits
                or self.valid_until > o.admission.approval_expires_at
            ):
                raise ValueError("Original stock packet owner and deadline required")
        if not self.opportunities and self.scope is None and not self.stocks:
            raise ValueError("At least one entry opportunity required")
        if self.scope is not None:
            p = self.scope
            expected_account = self.account
            if self.portfolio_history is not None:
                from app.mixed.portfolio_accounting import candidate_blockers, remaining_budget

                budget = remaining_budget(h, projected, "SPX")
                expected_account = self.account.model_copy(
                    update={
                        "daily_loss_available": budget,
                        "total_loss_available": budget,
                        "entry_blockers": candidate_blockers(h, projected, "SPX", ""),
                    }
                )
            if (
                self.policy.scope_selection is None
                or not self.as_of <= p.binding.evaluated_at < self.valid_until
                or self.valid_until > p.binding.valid_until
                or p.account != expected_account
                or p.binding.population_id != self.limits.population_id
                or p.binding.account_id != self.limits.account_id
            ):
                raise ValueError("Scope evidence requires its explicit policy and owner binding")
        ids = [o.candidate.candidate_id for o in self.opportunities]
        if len(set(ids)) != len(ids):
            raise ValueError("Duplicate entry candidates")
        for o in self.opportunities:
            c, s = o.candidate, o.scan
            setup = [
                x
                for x in s.observations
                if x.family == c.family and x.right == c.instrument.contract.right
            ]
            if (
                (isinstance(c, SwingCandidate) != isinstance(s, SwingScan))
                or (
                    isinstance(s, SwingScan)
                    and (
                        s.seed.instrument != c.instrument
                        or s.seed.history.symbol != s.symbol
                        or s.seed.target_session != o.session.opens_at.date()
                        or s.higher_timeframe_through != s.seed.history.bars[-1].closes_at
                        or s.seed.created_at >= o.session.opens_at
                    )
                )
                or s.issues
                or s.evaluated_at != self.as_of
                or s.completed_through is None
                or s.higher_timeframe_through is None
                or not s.higher_timeframe_through <= s.completed_through <= self.as_of
                or s.last_close is None
                or len(setup) != 1
                or setup[0].status != "CONFIRMED"
                or setup[0].invalidation != c.proposal.underlying_invalidation
                or c.symbol != s.symbol
                or c.symbol != c.instrument.contract.underlying
                or c.instrument != o.quote.instrument
                or c.proposal.contract != c.instrument.contract
                or c.proposal.action != "OPEN_LONG"
                or c.candidate_id
                != fingerprint(
                    {"scan": s, "instrument": c.instrument, "family": c.family, "quote": o.quote}
                )
            ):
                raise ValueError("Exact confirmed setup, candidate and evidence binding required")
            if self.portfolio_history is not None:
                from app.mixed.portfolio_admission import _admit_with_account

                # This validator already reconstructed this exact history above.
                # Each candidate still uses its own contract, quote and exposure.
                actual = _admit_with_account(
                    c.proposal,
                    o.quote,
                    o.underlying,
                    h,
                    projected,
                    candidate_account,
                    o.session,
                    now=self.as_of,
                )
            else:
                actual = admit_option(
                    c.proposal,
                    o.quote,
                    o.underlying,
                    self.account,
                    self.limits,
                    o.session,
                    now=self.as_of,
                )
            if (
                actual != c.admission
                or actual.outcome != "APPROVED"
                or actual.valid_until is None
                or self.valid_until > actual.valid_until
            ):
                raise ValueError("Reproducible admission and original expiry required")
        if len(self.model_dump_json().encode()) > MAX_PACKET_BYTES:
            raise ValueError("Entry packet capacity exceeded")
        return self


class EntryPlan(OptionRecord):
    """Strict model output. All prices refer to the underlying, never option premium."""

    version: Literal["option-entry-plan-v1"] = "option-entry-plan-v1"
    decision_id: Digest
    packet_hash: Digest
    action: Literal["HOLD", "ENTER"]
    candidate_id: Digest | None = None
    condition: Literal["NOW", "ABOVE", "BELOW"] | None = None
    underlying_trigger: Money | None = Field(default=None, gt=0)
    underlying_invalidation: Money | None = Field(default=None, gt=0)
    underlying_target: Money | None = Field(default=None, gt=0)
    horizon_seconds: int | None = Field(default=None, gt=0, le=21600, strict=True)
    evidence_ids: tuple[Digest, ...] = Field(min_length=1, max_length=8)
    thesis: str = Field(min_length=1, max_length=500)
    uncertainty: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def coherent(self):
        if not self.thesis.strip() or not self.uncertainty.strip():
            raise ValueError("Nonblank thesis and uncertainty required")
        if len(set(self.evidence_ids)) != len(self.evidence_ids):
            raise ValueError("Duplicate evidence references")
        terms = (
            self.candidate_id,
            self.condition,
            self.underlying_invalidation,
            self.underlying_target,
            self.horizon_seconds,
        )
        if self.action == "HOLD":
            if any(x is not None for x in (*terms, self.underlying_trigger)):
                raise ValueError("HOLD cannot carry entry terms")
        elif any(x is None for x in terms) or (
            (self.condition == "NOW") != (self.underlying_trigger is None)
        ):
            raise ValueError("ENTER requires complete coherent underlying terms")
        return self


class CarryEntryPlan(EntryPlan):
    version: Literal["option-entry-plan-carry-v1"] = "option-entry-plan-carry-v1"
    horizon_seconds: int | None = Field(default=None, gt=0, le=5184000, strict=True)


class SharedScopeEntryPlan(EntryPlan):
    version: Literal["shared-scope-entry-plan-v1"] = "shared-scope-entry-plan-v1"
    scope: bool = Field(strict=True)

    @model_validator(mode="after")
    def coherent(self):
        if not self.scope:
            return super().coherent()
        if (
            self.action != "ENTER"
            or self.candidate_id is None
            or any(
                x is not None
                for x in (
                    self.condition,
                    self.underlying_trigger,
                    self.underlying_invalidation,
                    self.underlying_target,
                    self.horizon_seconds,
                )
            )
            or not self.thesis.strip()
            or not self.uncertainty.strip()
            or len(set(self.evidence_ids)) != len(self.evidence_ids)
        ):
            raise ValueError("Scope selects its fixed plan without replacement trading terms")
        return self


class SharedScopeCarryEntryPlan(SharedScopeEntryPlan):
    version: Literal["shared-scope-carry-plan-v1"] = "shared-scope-carry-plan-v1"
    horizon_seconds: int | None = Field(default=None, gt=0, le=5184000, strict=True)


class ScopeShortlistPlan(SharedScopeEntryPlan):
    """B's choice-only receipt; no family may acquire replacement geometry."""

    version: Literal["shared-scope-shortlist-plan-v1"] = "shared-scope-shortlist-plan-v1"

    @model_validator(mode="after")
    def coherent(self):
        if (
            (self.action == "ENTER") != (self.candidate_id is not None)
            or (self.action == "HOLD" and self.scope)
            or any(
                x is not None
                for x in (
                    self.condition,
                    self.underlying_trigger,
                    self.underlying_invalidation,
                    self.underlying_target,
                    self.horizon_seconds,
                )
            )
            or not self.thesis.strip()
            or not self.uncertainty.strip()
            or len(set(self.evidence_ids)) != len(self.evidence_ids)
        ):
            raise ValueError("Shortlist selection cannot replace original trading terms")
        return self


class ScopeCarryShortlistPlan(ScopeShortlistPlan):
    version: Literal["shared-scope-carry-shortlist-plan-v1"] = (
        "shared-scope-carry-shortlist-plan-v1"
    )


class MixedEntryPlan(SharedScopeCarryEntryPlan):
    version: Literal["mixed-entry-plan-v1"] = "mixed-entry-plan-v1"
    stock: bool = Field(strict=True)

    @model_validator(mode="after")
    def coherent(self):
        if not self.stock:
            return super().coherent()
        if self.scope:
            raise ValueError("Choose one asset and family")
        # Shares retain their full original source plan, as Scope does.
        values = self.model_dump()
        values.pop("stock")
        values.update(version="shared-scope-carry-plan-v1", scope=True)
        SharedScopeCarryEntryPlan.model_validate(values)
        return self


class MixedShortlistPlan(ScopeShortlistPlan):
    version: Literal["mixed-shortlist-plan-v1"] = "mixed-shortlist-plan-v1"
    stock: bool = Field(strict=True)

    @model_validator(mode="after")
    def one_asset(self):
        if self.stock and (self.scope or self.action != "ENTER"):
            raise ValueError("Only one supplied stock, option or Scope choice required")
        return self


def plan_class(policy):
    if policy.mixed_shortlist is not None:
        return MixedShortlistPlan
    if policy.mixed_selection is not None:
        return MixedEntryPlan
    if policy.scope_carry is not None and policy.scope_selection == "scope-fixed-shortlist-v1":
        return ScopeCarryShortlistPlan
    if policy.scope_carry is not None:
        return SharedScopeCarryEntryPlan
    if policy.scope_selection == "scope-fixed-shortlist-v1":
        return ScopeShortlistPlan
    if policy.scope_selection is not None:
        return SharedScopeEntryPlan
    return CarryEntryPlan if policy.max_carry_horizon_seconds is not None else EntryPlan


class EntryReview(OptionRecord):
    execution_authority: Literal[False] = False
    outcome: Literal["HOLD", "REJECTED", "ELIGIBLE"]
    reasons: tuple[Name, ...]
    packet_hash: Digest
    plan: (
        MixedShortlistPlan
        | MixedEntryPlan
        | EntryPlan
        | CarryEntryPlan
        | SharedScopeEntryPlan
        | ScopeShortlistPlan
        | ScopeCarryShortlistPlan
        | SharedScopeCarryEntryPlan
    )
    proposal: OptionProposal | None = None
    admission: OptionAdmission | None = None
    exit_by: datetime | None = None


def review_entry_plan(packet, plan, *, quote, underlying, account, now):
    """Pure review after cost settlement using fresh caller-owned account/quotes.

    ELIGIBLE is not an order approval for dispatch. The durable coordinator
    retains the complete review/target/horizon and independently re-admits.
    No receipt, model call, reservation, journal mutation or recovery occurs here.
    """
    now = clock(now)
    packet = EntryPacket.model_validate(packet.model_dump(warnings=False))
    return _review_validated_entry_plan(
        packet, plan, quote=quote, underlying=underlying, account=account, now=now
    )


def _review_validated_entry_plan(packet, plan, *, quote, underlying, account, now):
    """Review using a packet freshly validated in this synchronous call stack.

    This avoids repeating original-history preflight inside a single review. It
    does not reuse current admission: plan, account, quote and deadline checks
    below still run, and callers must validate again at the next boundary.
    """
    now = clock(now)
    plan = plan_class(packet.policy).model_validate(plan.model_dump(warnings=False))
    digest = fingerprint(packet)

    def result(outcome, *reasons, **values):
        return EntryReview(
            outcome=outcome, reasons=reasons, packet_hash=digest, plan=plan, **values
        )

    if plan.packet_hash != digest or plan.decision_id != packet.decision_id:
        return result("REJECTED", "PLAN_PACKET_MISMATCH")
    known = {fingerprint(packet.account)}
    for o in packet.opportunities:
        known.update(o.evidence_ids)
    known.update(fingerprint(o) for o in packet.stocks)
    if packet.scope is not None:
        known.add(fingerprint(packet.scope.model_dump(mode="json")))
    if not set(plan.evidence_ids) <= known:
        return result("REJECTED", "UNKNOWN_EVIDENCE_REFERENCE")
    if not packet.as_of <= now < packet.valid_until:
        return result("REJECTED", "ORIGINAL_PLAN_DEADLINE_EXPIRED")
    if plan.action == "HOLD":
        return result("HOLD", "MODEL_HOLD")
    if getattr(plan, "stock", False):
        from app.mixed.entry import review_original

        try:
            review_original(packet, plan)
        except ValueError:
            return result("REJECTED", "ORIGINAL_STOCK_PLAN_REQUIRED")
        return result("ELIGIBLE", "FIXED_STOCK_PLAN_SELECTED")
    if getattr(plan, "scope", False):
        p = packet.scope
        if (
            p is None
            or plan.candidate_id != fingerprint(p.model_dump(mode="json"))
            or fingerprint(p.model_dump(mode="json")) not in plan.evidence_ids
        ):
            return result("REJECTED", "ORIGINAL_SCOPE_PLAN_REQUIRED")
        if (
            quote != p.quote
            or underlying != p.underlying
            or account != p.account
            or now != p.binding.evaluated_at
        ):
            return result("REJECTED", "SCOPE_OWNED_POST_COST_REVIEW_REQUIRED")
        return result(
            "ELIGIBLE",
            "FIXED_SCOPE_PLAN_SELECTED",
            proposal=p.proposal,
            admission=p.admission,
            exit_by=p.entry_time_protection.exit_by,
        )
    opportunity = next(
        (o for o in packet.opportunities if o.candidate.candidate_id == plan.candidate_id), None
    )
    if opportunity is None:
        return result("REJECTED", "UNKNOWN_CANDIDATE")
    if not set(opportunity.evidence_ids) <= set(plan.evidence_ids):
        return result("REJECTED", "SELECTED_EVIDENCE_REQUIRED")
    quote = OptionQuote.model_validate(quote.model_dump(warnings=False))
    underlying = parse_underlying(underlying.model_dump(warnings=False))
    account = OptionAccount.model_validate(account.model_dump(warnings=False))
    if (
        quote.instrument != opportunity.quote.instrument
        or account.captured_at < packet.account.captured_at
        or quote.source_at < opportunity.quote.source_at
        or underlying.source_at < opportunity.underlying.source_at
    ):
        return result("REJECTED", "EVIDENCE_IDENTITY_OR_TIME_REGRESSION")
    with localcontext(Context(prec=192)):
        return _review(packet, plan, opportunity, quote, underlying, account, now, result)


def _review(packet, plan, o, quote, underlying, account, now, result):
    c, p = o.candidate, packet.policy
    if p.scope_selection == "scope-fixed-shortlist-v1" or p.mixed_shortlist is not None:
        ceiling = c.admission
        limits = packet.limits.model_copy(
            update={
                "max_contracts": min(packet.limits.max_contracts, ceiling.quantity),
                "max_entry_debit": min(packet.limits.max_entry_debit, ceiling.entry_debit),
                "max_full_premium_loss": min(
                    packet.limits.max_full_premium_loss, ceiling.full_premium_loss
                ),
            }
        )
        # The original proposal (including its debit cap and thesis) is immutable.
        admission = admit_option(c.proposal, quote, underlying, account, limits, o.session, now=now)
        if admission.outcome != "APPROVED":
            return result("REJECTED", *admission.reasons)
        if admission.limit_price > ceiling.limit_price:
            return result("REJECTED", "ORIGINAL_PRICE_CEILING_EXCEEDED")
        admission = admission.model_copy(
            update={
                "valid_until": min(admission.valid_until, ceiling.valid_until, packet.valid_until),
            }
        )
        # No invented target or model horizon: native family/session protection owns exits.
        return result(
            "ELIGIBLE", "FIXED_SHORTLIST_SELECTED", proposal=c.proposal, admission=admission
        )
    stop, target = plan.underlying_invalidation, plan.underlying_target
    assert stop is not None and target is not None and plan.horizon_seconds is not None
    call = c.instrument.contract.right == "CALL"
    original = c.proposal.underlying_invalidation
    assert original is not None
    if (call and stop < original) or (not call and stop > original):
        return result("REJECTED", "INVALIDATION_WIDENS_SETUP")
    anchor = o.underlying.ask if call else o.underlying.bid
    if abs(target - anchor) > anchor * p.max_target_fraction:
        return result("REJECTED", "TARGET_OUTSIDE_FROZEN_ENVELOPE")
    exit_by = packet.as_of + timedelta(seconds=plan.horizon_seconds)
    carry = o.scan.carry_terms if isinstance(o.scan, SwingScan) else None
    horizon_cap = p.max_horizon_seconds
    deadline = min(o.session.entry_cutoff_at, c.instrument.contract.last_trading_at)
    if carry is not None:
        from app.robinhood.schedule import XNYSCalendar

        if p.max_carry_horizon_seconds is None:
            return result("REJECTED", "CARRY_REASONING_NOT_ENROLLED")
        horizon_cap, deadline = p.max_carry_horizon_seconds, carry.exit_at
        window = XNYSCalendar().current_window(exit_by)
        if window is None or window.session_date not in {
            s.session.isoformat() for s in carry.sessions
        }:
            return result("REJECTED", "CARRY_HORIZON_NOT_TRADING_SESSION")
        if target > carry.first_target if call else target < carry.first_target:
            return result("REJECTED", "CARRY_TARGET_WIDENS_ORIGINAL")
    if plan.horizon_seconds > horizon_cap or exit_by <= now or exit_by > deadline:
        return result("REJECTED", "HORIZON_OUTSIDE_FROZEN_ENVELOPE")
    entry = underlying.ask if call else underlying.bid
    risk, reward = (entry - stop, target - entry) if call else (stop - entry, entry - target)
    if risk <= 0 or reward <= 0 or reward < risk * p.minimum_reward_risk:
        return result("REJECTED", "INVALID_TARGET_RISK_GEOMETRY")
    trigger = plan.underlying_trigger
    if trigger is not None and abs(trigger - anchor) > anchor * p.max_trigger_fraction:
        return result("REJECTED", "TRIGGER_OUTSIDE_FROZEN_ENVELOPE")
    # Fresh admission checks source, entitlement, executable sizes and all money.
    ceiling = c.admission
    limits = packet.limits.model_copy(
        update={
            "max_contracts": min(packet.limits.max_contracts, ceiling.quantity),
            "max_entry_debit": min(packet.limits.max_entry_debit, ceiling.entry_debit),
            "max_full_premium_loss": min(
                packet.limits.max_full_premium_loss, ceiling.full_premium_loss
            ),
        }
    )
    proposal = OptionProposal(
        action="OPEN_LONG",
        contract=c.instrument.contract,
        underlying_invalidation=stop,
        max_entry_debit=ceiling.entry_debit,
        thesis=plan.thesis,
    )
    admission = admit_option(proposal, quote, underlying, account, limits, o.session, now=now)
    if admission.outcome != "APPROVED":
        return result("REJECTED", *admission.reasons)
    if admission.limit_price > ceiling.limit_price:
        return result("REJECTED", "ORIGINAL_PRICE_CEILING_EXCEEDED")
    if (plan.condition == "ABOVE" and underlying.bid < trigger) or (
        plan.condition == "BELOW" and underlying.ask > trigger
    ):
        return result("HOLD", "ENTRY_CONDITION_UNMET")
    admission = admission.model_copy(
        update={
            "valid_until": min(admission.valid_until, packet.valid_until, exit_by),
        }
    )
    return result(
        "ELIGIBLE",
        "OFFLINE_PLAN_VALIDATED",
        proposal=proposal,
        admission=admission,
        exit_by=exit_by,
    )
