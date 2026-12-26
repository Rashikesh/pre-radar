import hashlib
import json
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

TRAI_INDEX_URL = "https://www.trai.gov.in/release-publication/reports/telecom-subscriptions-reports"
RAW_DIR = Path("data/raw/trai")
MANIFEST_PATH = Path("data/manifest.json")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    )
}


def load_manifest() -> dict:
    if MANIFEST_PATH.exists():
        return json.loads(MANIFEST_PATH.read_text())
    return {"downloaded_hashes": {}}


def save_manifest(manifest: dict) -> None:
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2))


def find_latest_trai_pdf() -> str:
    resp = requests.get(TRAI_INDEX_URL, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.lower().endswith(".pdf") and any(
            token in href.lower() for token in ("tsd", "pr_no", "sites/default/files")
        ):
            return urljoin(TRAI_INDEX_URL, href)

    raise RuntimeError("No TRAI PDF link detected on index page.")


def download_pdf(pdf_url: str) -> tuple[Path, str, bool]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest()

    resp = requests.get(pdf_url, headers=HEADERS, timeout=60)
    resp.raise_for_status()
    content = resp.content

    sha256 = hashlib.sha256(content).hexdigest()
    filename = Path(pdf_url.split("?")[0]).name or f"trai_{sha256[:10]}.pdf"
    dest = RAW_DIR / filename

    if sha256 in manifest["downloaded_hashes"] and dest.exists():
        return dest, sha256, False

    dest.write_bytes(content)
    manifest["downloaded_hashes"][sha256] = {"url": pdf_url, "file": str(dest)}
    save_manifest(manifest)
    return dest, sha256, True
