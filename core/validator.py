def validate_trai_extraction(parsed: dict) -> tuple[bool, list[str]]:
    """Deterministic cross-foot & sanity assertions (zero LLM math)."""
    notes: list[str] = []
    passed = True

    operators = parsed.get("operators", {})
    if len(operators) < 3:
        return False, [f"Expected at least 3 tracked operators, found {len(operators)}."]

    for isin, data in operators.items():
        name = data["canonical_name"]
        printed_curr = data.get("curr_total")
        summed_curr = data.get("lsa_sum_curr")

        # 1. Cross-foot check: sum of 22 LSAs must match printed Total row
        if printed_curr and summed_curr:
            diff = abs(printed_curr - summed_curr)
            if diff > 10:
                passed = False
                notes.append(
                    f"[FAIL] {name}: Printed total ({printed_curr:,}) != LSA sum ({summed_curr:,}), diff={diff:,}"
                )
            else:
                notes.append(f"[OK] {name}: 22-LSA cross-foot verified ({printed_curr:,} subs).")
        else:
            passed = False
            notes.append(f"[FAIL] {name}: Missing printed total or LSA sum.")

        # 2. VLR bounds check
        vlr = data.get("vlr_active_pct")
        if vlr is None or not (10.0 <= vlr <= 105.0):
            passed = False
            notes.append(f"[FAIL] {name}: Suspicious VLR value ({vlr}).")

    # 3. Industry net-add sanity check
    total_adds_mn = sum(d["net_adds_mn"] for d in operators.values())
    if abs(total_adds_mn) > 30.0:
        passed = False
        notes.append(f"[FAIL] Tracked net adds ({total_adds_mn:+.2f}M) exceed monthly sanity ceiling.")
    else:
        notes.append(f"[OK] Tracked private telcos net adds: {total_adds_mn:+.2f}M.")

    # 4. Broadband share ceiling check (catches Total-row overwrites)
    bb_shares = [
        d["broadband_share_pct"]
        for d in operators.values()
        if d.get("broadband_share_pct") is not None
    ]
    if bb_shares:
        total_bb_share = round(sum(bb_shares), 2)
        if total_bb_share > 100.5 or any(s >= 95.0 for s in bb_shares):
            passed = False
            notes.append(f"[FAIL] Broadband share sum ({total_bb_share}%) exceeds 100% ceiling.")
        else:
            notes.append(f"[OK] Tracked mobile broadband share sum: {total_bb_share}%.")

    return passed, notes