# When can a new PAPER order use a quote?

December 17, 2026 · Local reproduction · [Readiness review](TRADING_SYSTEM_REVIEW_20261217.md) · [Measurements](PAPER_ORDER_CLOCK_REVIEW_20261217.json)

**The simulator can fill against an observation whose source time precedes the call to its local venue.** This is consistent with the [v1 assumption](MIXED_QUOTE_FILLS.md) that liquidity after an attempt may count once the order is acknowledged. It is a simulation limitation when estimating executable returns. The test observes no real account and demonstrates no incorrect accounting in the retained run.

## Decision and setup

Test whether the v1 filter enforces quote origin after the venue could have received an order. If it does, an executable quote originating inside an injected pre-call delay must receive zero fills. A quote supplied after return must remain usable. A lost acknowledgment must retain the halt and never double-submit.

The isolated installed application matches the six relevant runtime files byte-for-byte. The test uses the existing scripted portfolio option fixture with its own limits, an unmodified native child and four independent disposable owners. It needs no broker access, model credentials or paid requests. The 35-second limit and first failed assertion or exception stop an invocation. An initial import failed before any case ran. Adding the test package parent after installed packages resolved the import. The completed invocation took 11.67 seconds.

The wrapper waits 250 ms before invoking the original process function. It advances the fixture's logical clock by the measured elapsed time after return or exception. Each next packet is delivered another 100 ms later. This lets the quote's source time vary independently of its receipt. Nothing changes the order price or the venue's validation rules. The fixture clocks are constructed for event ordering. These measurements are unsuitable as host latency estimates.

| Independent case | Quote origin | Call began | Function returned or failed | Packet delivered | State after one market packet |
| --- | ---: | ---: | ---: | ---: | --- |
| At attempt | 0 ms | 251 ms | 754 ms | 854 ms | Open, zero fills |
| During injected delay | 100 ms | 251 ms | 760 ms | 860 ms | **Partial, one fill** |
| After return | 705 ms | 251 ms | 655 ms | 755 ms | Partial, one fill |
| Lost acknowledgment | 100 ms | 251 ms | 765 ms | 865 ms | Unknown reconciled to open, zero fills, entry halt retained |

All times are relative to each case's attempt. Every case submitted once. The three successful acknowledgments had a journal time equal to the attempt. The lost reply had no acknowledgment event at the first read. There is only one sample per condition. The harness varies relative ordering deliberately. It does not establish how often prices move during that interval or whether that quote was still available.

## Interpretation and response

[Option dispatch](../app/mixed/portfolio_options.py) records the attempt before the [process handoff](../app/mixed/portfolio_execution.py). An order must already be open or partially filled when [quote processing](../app/mixed/quote_fills.py) runs. The quote must originate later than `attempted_at`. Origin before the native call remains possible. The subsequent [venue validation](../app/options/venue.py) checks a fresh, valid quote against a simulated acceptance time supplied by the caller.

Keep the existing artifact and evaluation history intact. For a versioned realism comparison, record the attempt, actual handoff and acknowledgment boundaries in addition to source and receive time. A pre-handoff quote cannot prove executable liquidity after arrival. Between handoff and acknowledgment, the true order of events may be uncertain. Compare a conservative post-acknowledgment assumption on the same future recorded tape, using fresh evidence for every change in displayed size. Apply to entries and exits. Recompute the whole path including no-fill opportunities, subsequent trades, reservations and costs. A later genuine broker fill always requires reconciliation even if the simulated timing convention would exclude it.

Do not replace the old acknowledgment timestamp with the current wall clock in isolation. Preserve clock domains, unknown outcomes, crash recovery, replay compatibility and deterministic accounting. Include the recovered-order case where the original acknowledgment never arrives. If a reliable boundary is unavailable, mark that economic comparison inconclusive. The operational qualification and the economic comparison answer separate questions.

<details>
<summary>Exact local diagnostic source</summary>

This source is retained for engineering reproduction against the installed package in a network-disabled test namespace. It is outside the host procedure. The completed check used isolated Python with bytecode disabled and warnings treated as errors. All four cases used the same implementation with separate temporary directories.

```python
"""Diagnostic only, run in a network-disabled namespace with the installed app and test helpers."""
import asyncio
import json
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

import app
import pytest

root = Path.cwd()
site = Path(app.__file__).parent
assert "site-packages" in site.parts
for rel in ("mixed/portfolio_execution.py", "mixed/portfolio_options.py", "mixed/quote_fills.py",
            "options/process.py", "options/venue.py", "options/worker.py"):
    assert (site / rel).read_bytes() == (root / "app" / rel).read_bytes()
sys.path.extend((str(root / "tests"), str(root)))
from test_mixed_entry import owner
from test_mixed_native_owner import changed
from test_mixed_selection import stock_frame
from test_option_runtime import enable, policy, step
from app.mixed import portfolio_execution
from app.options.coordinator import DegenFrame
from app.options.runtime import OptionRuntime
from app.options.runtime_models import PortfolioRuntimePacket


def probe(path, patch, case):
    with owner(path, patch, choice="OPTION", portfolio=True, delay=0) as (c, v, clock, state):
        r = OptionRuntime(c, policy(path, mixed_inputs="mixed-runtime-inputs-v1",
            simulated_fills="mixed-quote-fills-v1"), create=True)
        enable(r)
        real = portfolio_execution.run_option_process
        timing = {}
        if case == "lost_ack":
            v.fault = "LOST_ACK"

        async def delayed(*args, **kwargs):
            assert not timing and kwargs["now"] == clock[0]
            timing["attempt"] = clock[0]
            started = time.monotonic()
            await asyncio.sleep(.25)
            timing["before_native_s"] = time.monotonic() - started
            try:
                return await real(*args, **kwargs)
            finally:
                timing["returned_s"] = time.monotonic() - started
                clock[0] = timing["attempt"] + timedelta(seconds=timing["returned_s"])

        patch.setattr(portfolio_execution, "run_option_process", delayed)

        def deliver(seq, kind, frame):
            packet = PortfolioRuntimePacket(sequence=seq, kind=kind, recorded_at=clock[0],
                population_id=c.engine.limits.population_id,
                frame=changed(frame, portfolio_version="portfolio-frame-v2"))
            feed = Path(r.policy.feed_file)
            feed.write_text(packet.model_dump_json())
            feed.chmod(0o600)
            asyncio.run(step(r))

        frame = stock_frame()
        deliver(1, "CYCLE", frame)
        t = timing["attempt"]
        with c.engine.journal.read() as db:
            order, = db.execute("SELECT attempted_at,status FROM execution_portfolio_orders")
            assert datetime.fromisoformat(order[0]) == t
            assert order[1] == ("UNKNOWN" if case == "lost_ack" else "OPEN"), order[1]
            ack = db.execute("SELECT occurred_at FROM execution_events WHERE kind='PORTFOLIO_ACKNOWLEDGED'").fetchone()
        assert v.submit_count == 1
        source = {"at_attempt": t, "in_transit": t + timedelta(milliseconds=100),
                  "after_return": clock[0] + timedelta(milliseconds=50),
                  "lost_ack": t + timedelta(milliseconds=100)}[case]
        clock[0] += timedelta(milliseconds=100)
        assert 0 <= (clock[0] - source).total_seconds() < 2
        q = changed(frame.quotes[0], source_at=source, received_at=clock[0], ask_size=1)
        u = changed(frame.underlyings[0], source_at=source, received_at=clock[0])
        deliver(2, "MARKET", DegenFrame(quotes=(q,), underlyings=(u,)))
        opened, = v.snapshot(clock[0]).orders
        assert v.submit_count == 1
        assert all(fill.quote.source_at == source for fill in opened.fills)
        with c.engine.journal.read() as db:
            halted = db.execute("SELECT halted FROM execution_control").fetchone()[0]
            final = db.execute("SELECT status FROM execution_portfolio_orders").fetchone()[0]
        return dict(case=case, quote_source_s=(source-t).total_seconds(),
                    native_call_start_s=round(timing["before_native_s"], 6),
                    native_return_or_failure_s=round(timing["returned_s"], 6),
                    quote_delivered_s=(clock[0]-t).total_seconds(),
                    ack_journal_s=(datetime.fromisoformat(ack[0])-t).total_seconds() if ack else None,
                    initial_status=order[1], status_after_market=final, submits=v.submit_count,
                    fill_count=len(opened.fills), halted=bool(halted))


for case in ("at_attempt", "in_transit", "after_return", "lost_ack"):
    with tempfile.TemporaryDirectory() as tmp, pytest.MonkeyPatch.context() as patch:
        print(json.dumps(probe(Path(tmp), patch, case)), flush=True)
```

</details>
