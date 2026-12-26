def evaluate_telecom_signal(
    net_adds_mn: float,
    vlr_pct: float,
    net_income_cr: float | None,
    interest_cov: float | None,
) -> tuple[str, str]:
    """Deterministic anti-volume-trap classification."""
    unprofitable = (net_income_cr is not None and net_income_cr < 0) or (
        interest_cov is not None and interest_cov < 1.0
    )

    if net_adds_mn > 0 and (vlr_pct < 90.0 or unprofitable):
        return (
            "VOLUME_TRAP",
            f"Positive headline adds ({net_adds_mn:+.2f}M), but VLR is {vlr_pct:.2f}% with stressed profitability/debt coverage.",
        )
    if net_adds_mn > 0 and vlr_pct >= 95.0 and not unprofitable:
        return (
            "QUALITY_GROWTH",
            f"High active base ({vlr_pct:.2f}% VLR) backed by positive quarterly earnings.",
        )
    return ("NEUTRAL", f"Mixed trend (Net adds: {net_adds_mn:+.2f}M, VLR: {vlr_pct:.2f}%).")
