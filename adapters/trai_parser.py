import re
from pathlib import Path

import pdfplumber


def _clean_text(cell: str | None) -> str:
    return re.sub(r"\s+", " ", cell or "").strip()


def _parse_num(cell: str | None) -> float | None:
    if not cell:
        return None
    cleaned = re.sub(r"[\s,%]", "", cell)
    if cleaned in ("", "-", "–", "NA", "N/A"):
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _match_entity(label: str, entities: list[dict]) -> dict | None:
    norm = _clean_text(label).lower()
    if any(skip in norm for skip in ("overall", "total", "all india", "all-india")):
        return None
    for ent in entities:
        for alias in ent["aliases"]:
            if re.search(rf"\b{re.escape(alias.lower())}\b", norm):
                return ent
    return None

def inspect_pdf_tables(pdf_path: Path) -> None:
    """Scans the PDF and prints candidate pages containing VLR and operator tables."""
    keywords = ("peak vlr", "vlr", "vodafone idea", "bharti airtel", "reliance jio")
    with pdfplumber.open(pdf_path) as pdf:
        print(f"Loaded {pdf_path.name} ({len(pdf.pages)} pages)")
        for idx, page in enumerate(pdf.pages, start=1):
            text = (page.extract_text() or "").lower()
            hits = [k for k in keywords if k in text]
            if len(hits) >= 2:
                tables = page.extract_tables() or []
                print(f"\n--- Page {idx} | Hits: {hits} | Tables: {len(tables)} ---")
                for t_idx, table in enumerate(tables[:2]):
                    print(f"  Table {t_idx + 1} (first 5 rows):")
                    for row in table[:5]:
                        print(f"    {[_clean_text(c) for c in row]}")


def extract_trai_metrics(pdf_path: Path, entities: list[dict]) -> dict:
    """Semantically locates and extracts Mobile Subs (LSA), Peak VLR (LSA), and Mobile Broadband."""
    result: dict = {
        "report_period": "Unknown",
        "mobile_page_ref": None,
        "vlr_page_ref": None,
        "broadband_page_ref": None,
        "operators": {
            ent["isin"]: {
                "isin": ent["isin"],
                "canonical_name": ent["canonical_name"],
                "ticker": ent["ticker"],
                "prev_total": None,
                "curr_total": None,
                "lsa_sum_prev": 0.0,
                "lsa_sum_curr": 0.0,
                "total_subscribers_mn": 0.0,
                "net_adds_mn": 0.0,
                "vlr_active_pct": None,
                "broadband_mn": None,
                "broadband_share_pct": None,
            }
            for ent in entities
        },
    }

    with pdfplumber.open(pdf_path) as pdf:
        for page_num, page in enumerate(pdf.pages, start=1):
            tables = page.extract_tables() or []
            for table in tables:
                if len(table) < 4:
                    continue

                header0 = [_clean_text(c) for c in table[0]]
                header1 = [_clean_text(c) for c in table[1]]
                h0_joined = " ".join(header0).lower()

                # 1. LSA Cellular Mobile Subscribers Table (e.g., Page 29)
                # Signature: starts with LSA, has Airtel + Vi + Jio + MTNL, excludes Wireline (APSFL/Tata)
                if (
                    header0[0].lower() == "lsa"
                    and "bharti airtel" in h0_joined
                    and "vodafone idea" in h0_joined
                    and "mtnl" in h0_joined
                    and "apsfl" not in h0_joined
                    and "overall" not in h0_joined
                    and result["mobile_page_ref"] is None
                ):
                    col_map: dict[str, tuple[int, int]] = {}
                    for col_idx, col_name in enumerate(header0):
                        ent = _match_entity(col_name, entities)
                        if ent and col_idx + 1 < len(header1):
                            col_map[ent["isin"]] = (col_idx, col_idx + 1)
                            if result["report_period"] == "Unknown" and header1[col_idx + 1]:
                                result["report_period"] = header1[col_idx + 1]

                    for row in table[2:]:
                        label = _clean_text(row[0]).lower()
                        if not label:
                            continue

                        is_skip_row = any(
                            k in label
                            for k in (
                                "net addition",
                                "growth",
                                "market share",
                                "%",
                                "sub-total",
                                "sub total",
                                "urban",
                                "rural",
                            )
                        )
                        if is_skip_row:
                            continue

                        is_total_row = label.startswith(
                            ("total", "all india", "all-india", "grand total")
                        )

                        for isin, (prev_i, curr_i) in col_map.items():
                            prev_val = _parse_num(row[prev_i]) if prev_i < len(row) else None
                            curr_val = _parse_num(row[curr_i]) if curr_i < len(row) else None
                            if prev_val is None or curr_val is None:
                                continue

                            op = result["operators"][isin]
                            if is_total_row:
                                op["prev_total"] = int(round(prev_val))
                                op["curr_total"] = int(round(curr_val))
                            else:
                                op["lsa_sum_prev"] += prev_val
                                op["lsa_sum_curr"] += curr_val

                        if is_total_row:
                            break  # Stop before post-total breakdown rows
                    # Finalize integer sums and Mn figures (only accept if values look like full mobile base > 50M)
                    sample_val = next(
                        (op["curr_total"] or op["lsa_sum_curr"] for op in result["operators"].values()),
                        0,
                    )
                    if sample_val > 50_000_000:
                        result["mobile_page_ref"] = page_num
                        for op in result["operators"].values():
                            op["lsa_sum_prev"] = int(round(op["lsa_sum_prev"]))
                            op["lsa_sum_curr"] = int(round(op["lsa_sum_curr"]))
                            curr = op["curr_total"] or op["lsa_sum_curr"]
                            prev = op["prev_total"] or op["lsa_sum_prev"]
                            op["total_subscribers_mn"] = round(curr / 1e6, 2)
                            op["net_adds_mn"] = round((curr - prev) / 1e6, 3)

                # 2. LSA Peak VLR Table (e.g., Page 36)
                # Signature: starts with LSA, has Airtel + Vi + Jio + Overall
                elif (
                    header0[0].lower() == "lsa"
                    and "bharti airtel" in h0_joined
                    and "vodafone idea" in h0_joined
                    and "overall" in h0_joined
                    and result["vlr_page_ref"] is None
                ):
                    vlr_cols: dict[str, int] = {}
                    for col_idx, col_name in enumerate(header0):
                        ent = _match_entity(col_name, entities)
                        if ent:
                            vlr_cols[ent["isin"]] = col_idx

                    for row in table[1:]:
                        label = _clean_text(row[0]).lower()
                        if label.startswith(("total", "all india", "overall")):
                            for isin, col_idx in vlr_cols.items():
                                val = _parse_num(row[col_idx]) if col_idx < len(row) else None
                                if val is not None:
                                    result["operators"][isin]["vlr_active_pct"] = round(val, 2)
                            result["vlr_page_ref"] = page_num
                            break

                # 3. Mobile Broadband Subscriber Base Table (e.g., Page 26)
                elif "mobile broadband subscriber base" in h0_joined and result["broadband_page_ref"] is None:
                    for row in table[1:]:
                        cells = [_clean_text(c) for c in row if _clean_text(c)]
                        if len(cells) < 3:
                            continue
                        ent = next((_match_entity(c, entities) for c in cells if _match_entity(c, entities)), None)
                        if not ent:
                            continue

                        # Handle shifted merged columns by scanning for share (%) and numeric Mn value
                        share_val = None
                        base_val = None
                        for c in cells[1:]:
                            if "%" in c:
                                share_val = _parse_num(c)
                            elif not _match_entity(c, entities):
                                num = _parse_num(c)
                                if num is not None and base_val is None:
                                    base_val = num

                        if base_val is not None:
                            result["operators"][ent["isin"]]["broadband_mn"] = round(base_val, 2)
                        if share_val is not None:
                            result["operators"][ent["isin"]]["broadband_share_pct"] = round(share_val, 2)
                    result["broadband_page_ref"] = page_num

    return result
