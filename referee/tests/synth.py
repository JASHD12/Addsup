"""SYNTHETIC test data: invented companies in the Financial Statement Data Sets layout.

None of these companies, accession numbers or values are real.

ALPHA (CIK 9000001), calendar year:
  FY2023 revenue 1,000m first reported, restated to 1,020m in the FY2024 10-K;
  FY2024 revenue 1,100m first reported, restated to 1,150m in the FY2025 10-K;
  FY2023 diluted EPS 11.93, shown as 1.19 after a ten-for-one split in the FY2024 10-K;
  nine months to 30 Sep 2024 revenue 790m, so Q4 FY2024 = 1,100 - 790 = 310m.
BETA (CIK 9000002): total assets at 31 Dec 2024 filed as 7,000m, then as 7m (factor 1,000),
  then again as 7,000m.
GAMMA (CIK 9000003): retailer whose fiscal 2024 ends on 1 Feb 2025.
"""

from __future__ import annotations

from pathlib import Path

SUB_HEADER = [
    "adsh", "cik", "name", "sic", "countryba", "form", "period", "fye", "fy", "fp",
    "filed", "accepted", "prevrpt", "detail", "instance",
]  # fmt: skip
NUM_HEADER = [
    "adsh", "tag", "version", "ddate", "qtrs", "uom", "segments", "coreg", "value", "footnote",
]  # fmt: skip

# adsh, cik, name, form, period, fye, fy, fp, accepted
SUBS = [
    ("9000001-24-000001", 9000001, "SYNTHETIC ALPHA CORP", "10-K", "20231231", "1231", 2023,
     "FY", "2024-02-15 16:00:00.0"),
    ("9000001-24-000002", 9000001, "SYNTHETIC ALPHA CORP", "10-Q", "20240331", "1231", 2024,
     "Q1", "2024-05-02 16:00:00.0"),
    ("9000001-24-000003", 9000001, "SYNTHETIC ALPHA CORP", "10-Q", "20240930", "1231", 2024,
     "Q3", "2024-11-01 16:00:00.0"),
    ("9000001-25-000001", 9000001, "SYNTHETIC ALPHA CORP", "10-K", "20241231", "1231", 2024,
     "FY", "2025-02-14 16:05:00.0"),
    ("9000001-26-000001", 9000001, "SYNTHETIC ALPHA CORP", "10-K", "20251231", "1231", 2025,
     "FY", "2026-02-13 16:00:00.0"),
    ("9000002-25-000001", 9000002, "SYNTHETIC BETA INC", "10-K", "20241231", "1231", 2024,
     "FY", "2025-03-01 09:00:00.0"),
    ("9000002-25-000002", 9000002, "SYNTHETIC BETA INC", "10-Q", "20250331", "1231", 2025,
     "Q1", "2025-05-01 09:00:00.0"),
    ("9000002-26-000001", 9000002, "SYNTHETIC BETA INC", "10-K", "20251231", "1231", 2025,
     "FY", "2026-03-01 09:00:00.0"),
    ("9000003-25-000001", 9000003, "SYNTHETIC GAMMA STORES", "10-K", "20250201", "0201", 2024,
     "FY", "2025-03-20 08:00:00.0"),
    ("9000009-25-000001", 9000009, "SYNTHETIC 8-K ONLY", "8-K", "20241231", "1231", 2024,
     "FY", "2025-01-10 08:00:00.0"),
]  # fmt: skip

M = 1_000_000
G = "us-gaap/2023"
# adsh, tag, ddate, qtrs, uom, value (, segments, coreg, version)
NUMS: list[tuple[str, ...]] = [
    # ALPHA FY2023 10-K
    ("9000001-24-000001", "Revenues", "20231231", "4", "USD", str(1000 * M)),
    ("9000001-24-000001", "Revenues", "20221231", "4", "USD", str(900 * M)),
    ("9000001-24-000001", "NetIncomeLoss", "20231231", "4", "USD", str(100 * M)),
    ("9000001-24-000001", "EarningsPerShareDiluted", "20231231", "4", "USD/shares", "11.93"),
    ("9000001-24-000001", "Assets", "20231231", "0", "USD", str(5000 * M)),
    # rows that must be ignored: a dimension, a co-registrant, a custom tag
    ("9000001-24-000001", "Revenues", "20231231", "4", "USD", "1", "Segment=X;", "", G),
    ("9000001-24-000001", "Revenues", "20231231", "4", "USD", "2", "", "SUBCO", G),
    ("9000001-24-000001", "Revenues", "20231231", "4", "USD", "3", "", "", "9000001-24-000001"),
    # ALPHA 10-Qs
    ("9000001-24-000002", "Revenues", "20240331", "1", "USD", str(250 * M)),
    ("9000001-24-000003", "Revenues", "20240930", "1", "USD", str(270 * M)),
    ("9000001-24-000003", "Revenues", "20240930", "3", "USD", str(790 * M)),
    ("9000001-24-000003", "EarningsPerShareDiluted", "20240930", "3", "USD/shares", "0.95"),
    # ALPHA FY2024 10-K: FY2023 revenue restated, EPS split-adjusted
    ("9000001-25-000001", "Revenues", "20241231", "4", "USD", str(1100 * M)),
    ("9000001-25-000001", "Revenues", "20231231", "4", "USD", str(1020 * M)),
    ("9000001-25-000001", "NetIncomeLoss", "20241231", "4", "USD", str(132 * M)),
    ("9000001-25-000001", "OperatingIncomeLoss", "20241231", "4", "USD", str(180 * M)),
    ("9000001-25-000001", "EarningsPerShareDiluted", "20241231", "4", "USD/shares", "1.30"),
    ("9000001-25-000001", "EarningsPerShareDiluted", "20231231", "4", "USD/shares", "1.19"),
    ("9000001-25-000001", "Assets", "20241231", "0", "USD", str(6000 * M)),
    # ALPHA FY2025 10-K: FY2024 revenue restated
    ("9000001-26-000001", "Revenues", "20251231", "4", "USD", str(1200 * M)),
    ("9000001-26-000001", "Revenues", "20241231", "4", "USD", str(1150 * M)),
    # BETA: suspect total assets
    ("9000002-25-000001", "Assets", "20241231", "0", "USD", str(7000 * M)),
    ("9000002-25-000002", "Assets", "20241231", "0", "USD", str(7 * M)),
    ("9000002-25-000002", "Assets", "20250331", "0", "USD", str(7100 * M)),
    ("9000002-26-000001", "Assets", "20241231", "0", "USD", str(7000 * M)),
    # GAMMA: fiscal 2024 ends 1 Feb 2025, fiscal 2023 ends 3 Feb 2024
    ("9000003-25-000001", "RevenueFromContractWithCustomerExcludingAssessedTax", "20250201",
     "4", "USD", str(500 * M)),
    ("9000003-25-000001", "RevenueFromContractWithCustomerExcludingAssessedTax", "20240203",
     "4", "USD", str(450 * M)),
    ("9000003-25-000001", "EntityCommonStockSharesOutstanding", "20250315", "0", "shares",
     "12345678", "", "", "dei/2024"),
    # 8-K filer: not a form the referee reads
    ("9000009-25-000001", "Revenues", "20241231", "4", "USD", str(1 * M)),
]  # fmt: skip


def _quarter(accepted: str) -> str:
    return f"{accepted[:4]}q{(int(accepted[5:7]) - 1) // 3 + 1}"


def write_quarters(root: Path) -> Path:
    """Write one folder per calendar quarter of acceptance (like the SEC's data sets)."""
    quarter_of = {s[0]: _quarter(s[8]) for s in SUBS}
    subs: dict[str, list[str]] = {}
    nums: dict[str, list[str]] = {}
    for adsh, cik, name, form, period, fye, fy, fp, accepted in SUBS:
        filed = accepted[:10].replace("-", "")
        row = [adsh, str(cik), name, "1000", "US", form, period, fye, str(fy), fp, filed]
        row += [accepted, "0", "1", f"syn-{adsh}.htm"]
        subs.setdefault(quarter_of[adsh], []).append("\t".join(row))
    for n in NUMS:
        adsh, tag, ddate, qtrs, uom, value = n[:6]
        segments, coreg, version = (n[6], n[7], n[8]) if len(n) > 6 else ("", "", G)
        row = [adsh, tag, version, ddate, qtrs, uom, segments, coreg, value, ""]
        nums.setdefault(quarter_of[adsh], []).append("\t".join(row))
    for q, lines in subs.items():
        folder = root / q
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "sub.txt").write_text("\t".join(SUB_HEADER) + "\n" + "\n".join(lines) + "\n")
        body = "\n".join(nums.get(q, []))
        (folder / "num.txt").write_text("\t".join(NUM_HEADER) + "\n" + body + "\n")
    return root
