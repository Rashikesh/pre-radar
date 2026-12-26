import math
import yfinance as yf


def _safe_float(val) -> float | None:
    if val is None:
        return None
    try:
        num = float(val)
        return None if math.isnan(num) else num
    except (TypeError, ValueError):
        return None


def fetch_quarterly_guardrail(ticker_symbol: str) -> tuple[float | None, float | None]:
    """Returns (quarterly_net_income_inr_cr, interest_coverage) via yfinance."""
    try:
        stmt = yf.Ticker(ticker_symbol).quarterly_income_stmt
        if stmt is None or stmt.empty:
            return None, None

        col = stmt.columns[0]
        net_inc = _safe_float(stmt.loc["Net Income", col]) if "Net Income" in stmt.index else None
        ebit = _safe_float(stmt.loc["EBIT", col]) if "EBIT" in stmt.index else None
        interest = _safe_float(stmt.loc["Interest Expense", col]) if "Interest Expense" in stmt.index else None

        net_inc_cr = round(net_inc / 1e7, 2) if net_inc is not None else None
        cov = round(ebit / abs(interest), 2) if ebit is not None and interest not in (None, 0.0) else None
        return net_inc_cr, cov
    except Exception:
        return None, None
