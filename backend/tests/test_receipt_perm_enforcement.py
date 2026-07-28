"""Retest backend permission enforcement for PUT/DELETE /api/receipts.

Bug: user_has_perm() at line 1472 was auto-bypassing branch role.
Expected after fix: only role=='admin' auto-bypasses. A branch user with
empty permissions on Receipt.edit/delete must receive 403.
"""
import os
import time
import uuid
import pytest
import requests

BASE_URL = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
API = f"{BASE_URL}/api"

ADMIN_EMAIL = "digital2csc@gmail.com"
ADMIN_PW = "laptopM@459"


def _login(email, pw):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw}, timeout=30)
    assert r.status_code == 200, f"Login failed for {email}: {r.status_code} {r.text}"
    return r.json()["token"]


def _h(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def admin_token():
    return _login(ADMIN_EMAIL, ADMIN_PW)


@pytest.fixture(scope="module")
def test_branch(admin_token):
    """Create a test branch with default empty permissions."""
    suffix = uuid.uuid4().hex[:8]
    email = f"testpermbranch_{suffix}@shreesamarth.com"
    payload = {
        "name": f"TEST PERM BRANCH {suffix}",
        "email": email,
        "password": "Branch@123",
        "active": True,
    }
    r = requests.post(f"{API}/branches", headers=_h(admin_token), json=payload, timeout=30)
    assert r.status_code == 200, f"Branch create: {r.status_code} {r.text}"
    branch = r.json()
    # Ensure permissions are empty (default_permissions has all False, effectively empty)
    branch_id = branch["id"]

    # Login as branch
    branch_token = _login(email, "Branch@123")

    # Seed a receipt scoped to that branch (branch user creating a receipt auto-scopes it)
    rc = requests.post(
        f"{API}/receipts",
        headers=_h(branch_token),
        json={"customer_name": "TEST_Perm Customer", "mobile": "9999900000", "amount": 100.0},
        timeout=30,
    )
    assert rc.status_code == 200, f"Receipt create: {rc.status_code} {rc.text}"
    receipt = rc.json()

    yield {
        "branch_id": branch_id,
        "branch_email": email,
        "branch_token": branch_token,
        "receipt_id": receipt["id"],
        "receipt": receipt,
    }

    # Cleanup: delete receipt as admin, delete branch
    requests.delete(f"{API}/receipts/{receipt['id']}", headers=_h(admin_token), timeout=30)
    requests.delete(f"{API}/branches/{branch_id}", headers=_h(admin_token), timeout=30)


class TestBranchWithoutPermission:
    """Branch user with empty Receipt.edit/delete permissions must be denied."""

    def test_put_receipt_denied_403(self, test_branch):
        r = requests.put(
            f"{API}/receipts/{test_branch['receipt_id']}",
            headers=_h(test_branch["branch_token"]),
            json={**test_branch["receipt"], "customer_name": "MODIFIED"},
            timeout=30,
        )
        assert r.status_code == 403, (
            f"Expected 403, got {r.status_code}. Body: {r.text}. "
            "Branch user without Receipt.edit permission SHOULD be blocked."
        )

    def test_delete_receipt_denied_403(self, test_branch):
        r = requests.delete(
            f"{API}/receipts/{test_branch['receipt_id']}",
            headers=_h(test_branch["branch_token"]),
            timeout=30,
        )
        assert r.status_code == 403, (
            f"Expected 403, got {r.status_code}. Body: {r.text}. "
            "Branch user without Receipt.delete permission SHOULD be blocked."
        )


class TestAdminCan:
    """Admin must always be allowed."""

    def test_admin_put_receipt_ok(self, admin_token, test_branch):
        r = requests.put(
            f"{API}/receipts/{test_branch['receipt_id']}",
            headers=_h(admin_token),
            json={**test_branch["receipt"], "customer_name": "ADMIN_EDITED"},
            timeout=30,
        )
        assert r.status_code == 200, f"Admin PUT failed: {r.status_code} {r.text}"


class TestBranchRegressionReads:
    """Branch user should still have access to the allowed read endpoints."""

    def test_get_receipts(self, test_branch):
        r = requests.get(f"{API}/receipts", headers=_h(test_branch["branch_token"]), timeout=30)
        assert r.status_code == 200, f"{r.status_code} {r.text}"

    def test_get_document_pending(self, test_branch):
        r = requests.get(
            f"{API}/dashboard/document-pending",
            headers=_h(test_branch["branch_token"]),
            timeout=30,
        )
        assert r.status_code == 200, f"{r.status_code} {r.text}"

    def test_get_pending_reminders(self, test_branch):
        r = requests.get(
            f"{API}/dashboard/pending-reminders",
            headers=_h(test_branch["branch_token"]),
            timeout=30,
        )
        assert r.status_code == 200, f"{r.status_code} {r.text}"

    def test_get_branches(self, test_branch):
        r = requests.get(f"{API}/branches", headers=_h(test_branch["branch_token"]), timeout=30)
        assert r.status_code == 200, f"{r.status_code} {r.text}"


class TestBranchWithPermissionGranted:
    """After explicit grant, branch user should be able to edit and delete."""

    def test_grant_and_edit_delete_ok(self, admin_token, test_branch):
        # Grant Receipt.edit and Receipt.delete
        # Fetch current perms
        gp = requests.get(
            f"{API}/branches/{test_branch['branch_id']}/permissions",
            headers=_h(admin_token),
            timeout=30,
        )
        assert gp.status_code == 200, f"{gp.status_code} {gp.text}"
        perms = gp.json()["permissions"]
        perms.setdefault("Receipt", {})
        perms["Receipt"]["edit"] = True
        perms["Receipt"]["delete"] = True

        # Set via /branches/{id}/permissions (dedicated route)
        sp = requests.put(
            f"{API}/branches/{test_branch['branch_id']}/permissions",
            headers=_h(admin_token),
            json={"permissions": perms},
            timeout=30,
        )
        assert sp.status_code == 200, f"{sp.status_code} {sp.text}"

        # PUT should now succeed
        put = requests.put(
            f"{API}/receipts/{test_branch['receipt_id']}",
            headers=_h(test_branch["branch_token"]),
            json={**test_branch["receipt"], "customer_name": "BRANCH_GRANTED_EDIT"},
            timeout=30,
        )
        assert put.status_code == 200, f"PUT with grant expected 200, got {put.status_code} {put.text}"

        # DELETE should now succeed
        dele = requests.delete(
            f"{API}/receipts/{test_branch['receipt_id']}",
            headers=_h(test_branch["branch_token"]),
            timeout=30,
        )
        assert dele.status_code == 200, f"DELETE with grant expected 200, got {dele.status_code} {dele.text}"
