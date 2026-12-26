import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from adapters.trai_parser import extract_trai_metrics, inspect_pdf_tables
from adapters.trai_watcher import download_pdf, find_latest_trai_pdf
from core.fundamentals import fetch_quarterly_guardrail
from core.schemas import OperatorSignal, SectorSnapshot
from core.signals import evaluate_telecom_signal
from core.validator import validate_trai_extraction


def run_trai_pipeline(source_url: str, pdf_path: Path) -> None:
    entities = json.loads((ROOT / "core/entities.json").read_text())["telecom"]
    parsed = extract_trai_metrics(pdf_path, entities)
    passed, notes = validate_trai_extraction(parsed)

    print("\n=== QA Validation Report ===")
    for note in notes:
        print(f"  {note}")

    if not passed:
        q_path = ROOT / "data/quarantine" / f"failed_{pdf_path.stem}.json"
        q_path.parent.mkdir(parents=True, exist_ok=True)
        q_path.write_text(json.dumps({"notes": notes, "parsed": parsed}, indent=2))
        print(f"\n[QUARANTINED] Validation failed. Saved debug output to {q_path}")
        sys.exit(1)

    signals: list[OperatorSignal] = []
    for isin, op in parsed["operators"].items():
        net_inc_cr, cov = fetch_quarterly_guardrail(op["ticker"])
        verdict, reason = evaluate_telecom_signal(
            op["net_adds_mn"], op["vlr_active_pct"], net_inc_cr, cov
        )
        signals.append(
            OperatorSignal(
                isin=isin,
                operator=op["canonical_name"],
                ticker=op["ticker"],
                total_subscribers_mn=op["total_subscribers_mn"],
                net_adds_mn=op["net_adds_mn"],
                vlr_active_pct=op["vlr_active_pct"],
                broadband_mn=op["broadband_mn"],
                broadband_share_pct=op["broadband_share_pct"],
                quarterly_net_income_cr=net_inc_cr,
                interest_coverage=cov,
                verdict=verdict,
                trap_reason=reason,
                mobile_page_ref=parsed["mobile_page_ref"],
                vlr_page_ref=parsed["vlr_page_ref"],
            )
        )

    snapshot = SectorSnapshot(
        sector="telecom",
        source="TRAI",
        report_period=parsed["report_period"],
        source_url=source_url,
        archived_pdf=str(pdf_path),
        validation_passed=passed,
        validation_notes=notes,
        generated_at=datetime.now(timezone.utc).isoformat(),
        signals=signals,
    )

    out_path = ROOT / "web/public/signals.json"
    out_path.write_text(snapshot.model_dump_json(indent=2))
    print(f"\n[VERIFIED] Wrote live snapshot -> {out_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf-url", type=str, default=None)
    parser.add_argument("--inspect", action="store_true")
    parser.add_argument("--force", action="store_true", help="Re-run even if PDF is cached")
    args = parser.parse_args()

    url = args.pdf_url or find_latest_trai_pdf()
    pdf_path, file_hash, is_new = download_pdf(url)
    print(f"[{'NEW' if is_new else 'CACHED'}] {pdf_path} (sha256={file_hash[:12]})")

    if args.inspect:
        inspect_pdf_tables(pdf_path)
    elif is_new or args.force or not (ROOT / "web/public/signals.json").exists():
        run_trai_pipeline(url, pdf_path)
    else:
        print("[SKIP] No new TRAI report detected. Use --force to refresh financials.")