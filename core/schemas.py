from pydantic import BaseModel, Field


class OperatorSignal(BaseModel):
    isin: str
    operator: str
    ticker: str
    total_subscribers_mn: float
    net_adds_mn: float
    vlr_active_pct: float = Field(ge=0.0, le=100.0)
    broadband_mn: float | None = None
    broadband_share_pct: float | None = None
    quarterly_net_income_cr: float | None = None
    interest_coverage: float | None = None
    verdict: str
    trap_reason: str
    mobile_page_ref: int
    vlr_page_ref: int


class SectorSnapshot(BaseModel):
    sector: str
    source: str
    report_period: str
    source_url: str
    archived_pdf: str
    validation_passed: bool
    validation_notes: list[str]
    generated_at: str
    signals: list[OperatorSignal]
