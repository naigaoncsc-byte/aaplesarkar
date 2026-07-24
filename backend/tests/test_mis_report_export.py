"""
Backend tests for MIS Report PDF/Excel export filters + TOTALS.

Verifies the bug fix where:
  - /api/export-pdf/mis-report and /api/export/mis-report now respect
    rng, date_from, date_to, type, branch_id filters
  - PDF includes TOTALS row + summary line (Records:, totals per column)
"""
import io
import os
import re
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from openpyxl import load_workbook
from pdfminer.high_level import extract_text

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") or \
           open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].strip().splitlines()[0]

ADMIN_EMAIL = "admin@shreesamarth.com"
ADMIN_PASSWORD = "admin123"

TODAY = datetime.now(timezone.utc).date()
YESTERDAY = TODAY - timedelta(days=1)


# ---------- fixtures ----------
@pytest.fixture(scope="module")
def admin_token():
    r = requests.post(f"{BASE_URL}/api/auth/login",
                      json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=30)
    assert r.status_code == 200, f"admin login failed: {r.status_code} {r.text}"
    return r.json()["token"]


@pytest.fixture(scope="module")
def admin_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture(scope="module")
def branches(admin_headers):
    r = requests.get(f"{BASE_URL}/api/branches", headers=admin_headers, timeout=30)
    assert r.status_code == 200
    return r.json()


@pytest.fixture(scope="module")
def seeded_receipts(admin_headers, branches):
    """Create at least 2 receipts today (Service+Receipt) & 1 yesterday for testing."""
    created_ids = []
    branch_id = branches[0]["id"] if branches else None
    prefix = "TEST_MIS_"

    def _mk_receipt(doc_date, rtype, amount, advance=0, paid=0):
        payload = {
            "doc_no": f"{prefix}{uuid.uuid4().hex[:8]}",
            "doc_date": doc_date,
            "type": rtype,
            "service_name": f"{prefix}Service",
            "customer_name": f"{prefix}Customer",
            "mobile": "9999999999",
            "agent_name": "",
            "payment_type": "Cash",
            "amount": amount,
            "fee": 0,
            "advance": advance,
            "paid_amount": paid,
            "balance": max(0, amount - advance - paid),
            "status": "Pending",
            "operator": "Administrator",
            "branch_id": branch_id,
        }
        r = requests.post(f"{BASE_URL}/api/receipts", json=payload,
                          headers=admin_headers, timeout=30)
        assert r.status_code in (200, 201), f"create receipt failed: {r.status_code} {r.text}"
        return r.json()

    # 2 today (Service and Receipt), 1 yesterday
    r1 = _mk_receipt(TODAY.isoformat(), "Service", 1000, advance=200)
    r2 = _mk_receipt(TODAY.isoformat(), "Receipt", 500, paid=500)
    r3 = _mk_receipt(YESTERDAY.isoformat(), "Service", 700, advance=100)
    created_ids = [r1.get("id"), r2.get("id"), r3.get("id")]

    yield {"ids": created_ids, "today_ids": [r1.get("id"), r2.get("id")],
           "yesterday_id": r3.get("id"), "branch_id": branch_id}

    # cleanup
    for rid in created_ids:
        if rid:
            try:
                requests.delete(f"{BASE_URL}/api/receipts/{rid}",
                                headers=admin_headers, timeout=15)
            except Exception:
                pass


# ---------- helpers ----------
def _pdf_text(content: bytes) -> str:
    return extract_text(io.BytesIO(content))


def _assert_pdf_headers(resp):
    assert resp.status_code == 200, f"status={resp.status_code} body={resp.content[:200]}"
    assert resp.content.startswith(b"%PDF-"), "Not a PDF"
    cd = resp.headers.get("Content-Disposition", "")
    assert "attachment" in cd.lower(), f"missing attachment header: {cd}"
    assert resp.headers.get("content-type", "").startswith("application/pdf")


# ---------- PDF: rng=Today ----------
class TestPdfMisReportToday:
    def test_pdf_today_only_today_rows_and_totals(self, admin_headers, seeded_receipts):
        r = requests.get(f"{BASE_URL}/api/export-pdf/mis-report",
                         params={"rng": "Today", "type": "All"},
                         headers=admin_headers, timeout=60)
        _assert_pdf_headers(r)
        text = _pdf_text(r.content)

        # subtitle should show today twice
        today_iso = TODAY.isoformat()
        assert f"Range: {today_iso} to {today_iso}" in text, \
            f"Expected Range subtitle for today. Text head:\n{text[:400]}"

        # TOTALS row appears exactly once
        totals_count = len(re.findall(r"\bTOTALS\b", text))
        assert totals_count == 1, f"Expected 1 TOTALS row, got {totals_count}"

        # Yesterday's date should NOT appear as a data row
        # (subtitle only contains today's date)
        assert YESTERDAY.isoformat() not in text, \
            f"Yesterday's date {YESTERDAY.isoformat()} leaked into Today-only PDF"

        # Records: N should appear in summary
        m = re.search(r"Records:\s*(\d+)", text)
        assert m, f"'Records:' not found in PDF summary. Text tail:\n{text[-500:]}"
        # summary Records + subtitle Records both present
        assert len(re.findall(r"Records:\s*\d+", text)) >= 1


# ---------- PDF: rng=Custom yesterday->today ----------
class TestPdfMisReportCustomRange:
    def test_pdf_custom_range_yesterday_to_today(self, admin_headers, seeded_receipts):
        r = requests.get(f"{BASE_URL}/api/export-pdf/mis-report",
                         params={"rng": "Custom",
                                 "date_from": YESTERDAY.isoformat(),
                                 "date_to": TODAY.isoformat(),
                                 "type": "All"},
                         headers=admin_headers, timeout=60)
        _assert_pdf_headers(r)
        text = _pdf_text(r.content)

        assert f"Range: {YESTERDAY.isoformat()} to {TODAY.isoformat()}" in text, \
            f"Expected Range subtitle. Head: {text[:400]}"
        assert re.findall(r"\bTOTALS\b", text) == ["TOTALS"], "TOTALS should appear once"

        # Records: >= today records + yesterday record we seeded
        m = re.search(r"Records:\s*(\d+)", text)
        assert m, "Records: missing"
        assert int(m.group(1)) >= 3, f"Expected >=3 records got {m.group(1)}"


# ---------- PDF: Today vs Last 90 Days ----------
class TestPdfLast90DaysVsToday:
    def test_last90_ge_today(self, admin_headers, seeded_receipts):
        r_today = requests.get(f"{BASE_URL}/api/export-pdf/mis-report",
                               params={"rng": "Today"},
                               headers=admin_headers, timeout=60)
        r_90 = requests.get(f"{BASE_URL}/api/export-pdf/mis-report",
                            params={"rng": "Last 90 Days"},
                            headers=admin_headers, timeout=60)
        _assert_pdf_headers(r_today)
        _assert_pdf_headers(r_90)

        n_today = int(re.search(r"Records:\s*(\d+)", _pdf_text(r_today.content)).group(1))
        n_90 = int(re.search(r"Records:\s*(\d+)", _pdf_text(r_90.content)).group(1))

        assert n_90 >= n_today, f"Last 90 Days ({n_90}) should be >= Today ({n_today})"

        # Range subtitle for Last 90 Days should reflect helper resolved dates
        text_90 = _pdf_text(r_90.content)
        expected_from = (TODAY - timedelta(days=89)).isoformat()
        assert f"Range: {expected_from} to {TODAY.isoformat()}" in text_90


# ---------- Excel export ----------
class TestExcelMisReport:
    def test_excel_today_service_only_with_totals(self, admin_headers, seeded_receipts):
        r = requests.get(f"{BASE_URL}/api/export/mis-report",
                         params={"rng": "Today", "type": "Service"},
                         headers=admin_headers, timeout=60)
        assert r.status_code == 200
        assert "spreadsheetml" in r.headers.get("content-type", "")
        assert "attachment" in r.headers.get("Content-Disposition", "").lower()

        wb = load_workbook(io.BytesIO(r.content))
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        assert len(rows) >= 2, "Expected header + at least 1 row"
        headers = list(rows[0])
        data_rows = rows[1:]

        # last row must be TOTALS
        last = data_rows[-1]
        assert last[headers.index("doc_no")] == "TOTALS", \
            f"Last row should be TOTALS, got: {last}"

        # All non-total rows should be Service and doc_date == today
        type_idx = headers.index("type")
        date_idx = headers.index("doc_date")
        today_iso = TODAY.isoformat()
        for row in data_rows[:-1]:
            assert row[type_idx] == "Service", f"non-Service row leaked: {row}"
            assert str(row[date_idx]) == today_iso, \
                f"non-today row leaked: date={row[date_idx]}"

        # Totals row sums match sum of column values
        amt_idx = headers.index("amount")
        total_amt = float(last[amt_idx] or 0)
        expected = sum(float(r[amt_idx] or 0) for r in data_rows[:-1])
        assert abs(total_amt - expected) < 0.01, \
            f"Totals amount {total_amt} != expected sum {expected}"


# ---------- PDF: branch_id filter (admin) ----------
class TestPdfBranchFilter:
    def test_pdf_branch_id_filter_admin(self, admin_headers, branches, seeded_receipts):
        if not branches:
            pytest.skip("No branches to test branch filter")
        branch_id = branches[0]["id"]
        r = requests.get(f"{BASE_URL}/api/export-pdf/mis-report",
                         params={"rng": "Last 90 Days", "branch_id": branch_id},
                         headers=admin_headers, timeout=60)
        _assert_pdf_headers(r)
        text = _pdf_text(r.content)

        # subtitle should reference the branch id
        assert f"Branch: {branch_id}" in text, \
            f"Expected Branch: {branch_id} in subtitle. Head:\n{text[:500]}"
        # records must be >= our seeded today+yesterday branch receipts (3)
        m = re.search(r"Records:\s*(\d+)", text)
        assert m and int(m.group(1)) >= 3


# ---------- PDF: preset ranges (Yesterday / This Month) ----------
class TestPdfPresetRanges:
    def test_pdf_yesterday(self, admin_headers, seeded_receipts):
        r = requests.get(f"{BASE_URL}/api/export-pdf/mis-report",
                         params={"rng": "Yesterday"},
                         headers=admin_headers, timeout=60)
        _assert_pdf_headers(r)
        text = _pdf_text(r.content)
        y = YESTERDAY.isoformat()
        assert f"Range: {y} to {y}" in text, \
            f"Yesterday subtitle wrong. Head:\n{text[:400]}"
        # TOTALS row present iff there are rows
        m = re.search(r"Records:\s*(\d+)", text)
        assert m
        if int(m.group(1)) > 0:
            assert "TOTALS" in text

    def test_pdf_this_month(self, admin_headers, seeded_receipts):
        r = requests.get(f"{BASE_URL}/api/export-pdf/mis-report",
                         params={"rng": "This Month"},
                         headers=admin_headers, timeout=60)
        _assert_pdf_headers(r)
        text = _pdf_text(r.content)
        first_of_month = TODAY.replace(day=1).isoformat()
        assert f"Range: {first_of_month} to {TODAY.isoformat()}" in text, \
            f"This Month subtitle wrong. Head:\n{text[:400]}"


# ---------- branch-session scoping (skipped without creds) ----------
class TestBranchSessionScoping:
    def test_branch_login_scopes_receipts(self, branches):
        """Only runnable if a branch has a known plaintext password.
        test_credentials.md does not list any -> skip."""
        pytest.skip("No branch credentials available in /app/memory/test_credentials.md")
