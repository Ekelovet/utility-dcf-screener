# NextEra Energy (`NEE`) — Reconciled Consolidated Reinvestment Scope & `UFCF_0 <= 0` Boundary Halt

## 1. Why the Prior Example Was Reconciled

In `v1.1.0`, NextEra Energy (`NEE`) used **consolidated** Operating Cash Flow (`$12,348.67M`, 3-year average FY2023–FY2025 across FPL + NEER + Corporate) paired with Yahoo Finance's `Capital Expenditure` line (`$9,112.00M`), which maps only to FPL capital expenditures (`$8,671.00M`), nuclear fuel (`$379.00M`), and other CapEx (`$62.00M`), **omitting** NEER's separate `"Independent power and other investments of NEER"` investing line (`$15,704.00M` 3-year average).

Because `NEE` is a publicly traded consolidated parent holding company (FPL is not separately traded), consolidated Operating Cash Flow must be paired with **consolidated** capital reinvestment.

## 2. Official FY2025 Form 10-K Cash Flow Reconciliation ($ in Millions)

Source: NextEra Energy, Inc. FY2025 Form 10-K, Consolidated Statements of Cash Flows (SEC EDGAR CIK `0000753308`, Accession `0000753308-26-000015`, filed `2026-02-13`).

| Cash Flow Line Item (Consolidated) | FY2025 | FY2024 | FY2023 | 3-Year Average |
| :--- | :---: | :---: | :---: | :---: |
| **Net cash provided by operating activities (OCF)** | $12,485 | $13,260 | $11,301 | **$12,348.67** |
| Capital expenditures of FPL | $8,719 | $7,992 | $9,302 | $8,671.00 |
| Nuclear fuel purchases | $553 | $399 | $185 | $379.00 |
| Other capital expenditures | $2 | $123 | $61 | $62.00 |
| *Subtotal (= Yahoo Finance `Capital Expenditure`)* | *$9,274* | *$8,514* | *$9,548* | *$9,112.00* |
| **Independent power and other investments of NEER** | **$15,332** | **$16,215** | **$15,565** | **$15,704.00** |
| **Consolidated Gross CapEx & Project Investments** | **$24,606** | **$24,729** | **$25,113** | **$24,816.00** |
| *Memo: Sale of independent power & other investments of NEER* | *$1,115* | *$2,659* | *$1,883* | *$1,885.67* |
| *Memo: Consolidated Net Reinvestment (Gross minus NEER sales)* | *$23,491* | *$22,070* | *$23,230* | *$22,930.33* |

## 3. Resulting Consolidated Unlevered FCF (`UFCF_0`) & Guardrail Halt

- **Consolidated OCF (3-yr avg):** `$12,348.67M`
- **Consolidated Gross CapEx & NEER Investments (3-yr avg):** `$24,816.00M`
- **Consolidated Levered FCF (`OCF - CapEx`):** `-$12,467.33M`
- **Interest Expense:** `$4,572.00M` | **Effective Tax Rate:** `10.00%` *(Clamped from raw `-17.70%` due to FY2025 renewable tax credit benefit of `-$802M` on `$4,530M` pretax income)*
- **After-Tax Interest Add-Back:** `$4,114.80M`
- **Consolidated Baseline `UFCF_0`:** **`-$8,352.53M` (`<= 0`)**
  *(Even under net-of-asset-sales reinvestment of `$22,930.33M`, consolidated `UFCF_0` remains deeply negative at `-$6,466.87M`.)*

Because baseline consolidated `UFCF_0 <= 0`, a single-stage positive-growth Unlevered DCF is financially inapplicable (NextEra's consolidated growth capex is financed largely via project debt, differential-membership tax-equity partnerships, and equity units rather than steady-state operating cash flow). As designed, the workflow **halts cleanly with exit code 1** rather than forcing a meaningless positive valuation.

## 4. Reproducible Offline Command & Expected Output

```bash
python3 skills/utility-dcf-screener/scripts/dcf_workflow_script.py \
  --ticker NEE --offline \
  --offline-snapshot skills/utility-dcf-screener/data/nee_fy2025_run.json \
  --snapshot-out /tmp/nee_replay.json \
  --report-out /tmp/nee_replay.md
```

Expected exit code: `1`

```text
[ERROR] Validation Error: ufcf_0 (-$8,352.53M) must be > 0 [OCF $12,348.67M - CapEx $24,816.00M (Consolidated FY2023-2025 10-K 3-yr avg (CIK 0000753308, filed 2026-02-13): FPL CapEx ($8,671.00M) + Nuclear Fuel ($379.00M) + Other CapEx ($62.00M) + NEER Independent Power & Other Investments ($15,704.00M) = $24,816.00M gross (net of $1,885.67M/yr NEER asset-sale recycling proceeds = $22,930.33M, also negative UFCF_0)) + After-Tax Interest $4,114.80M]. Single-stage positive-UFCF Unlevered DCF is not applicable when baseline UFCF_0 <= 0.
```

> **Automatic Detection Guardrail:** Even if run live *without* `--capex-override`, `dcf_workflow_script.py` now compares `Investing Cash Flow` (`-$23,198.67M` avg) and `Net Investment Purchase And Sale` (`-$14,392.00M` avg) against Yahoo Finance `Capital Expenditure` (`$9,112.00M`) and automatically raises a prominent `Reinvestment Scope Advisory` warning instructing the analyst to reconcile consolidated 10-K reinvestment scope.
