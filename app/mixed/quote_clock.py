"""Collector source ordering. Never alter a quote or reset its freshness."""
from app.options.models import OptionQuote


def _observed_etf(quote):
    return (type(quote) is OptionQuote and quote.source == 'robinhood-mcp'
            and quote.simulation_basis == 'ROBINHOOD_OBSERVED_V1'
            and quote.instrument.simulation_terms == 'STANDARD_ETF_INTRADAY_V1'
            and quote.instrument.provider == 'robinhood'
            and quote.instrument.contract.underlying in ('SPY', 'QQQ'))


def _aligned(quote):
    g = quote.greeks
    return (g is not None and g.instrument == quote.instrument
            and g.source == quote.source and g.source_at == quote.source_at
            and g.received_at == quote.received_at and g.simulation_basis == quote.simulation_basis
            and g.entitlement == quote.entitlement == 'UNKNOWN'
            and quote.source_at <= quote.received_at)


def source_conflict(old, new):
    if new.source_at != old.source_at:
        return new.source_at < old.source_at
    omit = {'received_at', 'receipt_sha256', 'provider_updated_at'}
    if not (_observed_etf(old) and _observed_etf(new)):
        return old.model_dump(exclude=omit) != new.model_dump(exclude=omit)
    if new.received_at < old.received_at:
        return True
    if old.greeks is None and new.greeks is None:
        return old.model_dump(exclude=omit) != new.model_dump(exclude=omit)
    if not (_aligned(old) and _aligned(new)):
        return True
    # The provider's updated_at clocks the book. Keep the original analytics
    # in the packet. Only the equal-clock comparison may omit these values.
    ignored = {'received_at'}
    if old.greeks.provenance == new.greeks.provenance == 'OBSERVED':
        for key in ('delta', 'implied_volatility'):
            if getattr(old.greeks, key) is not None and getattr(new.greeks, key) is not None:
                ignored.add(key)
    exclude = dict.fromkeys(omit, True) | {'greeks': ignored}
    return old.model_dump(exclude=exclude) != new.model_dump(exclude=exclude)
