"""Regression: BUG-1 branch user without Receipt.edit/delete permission
must be blocked at server level on PUT/DELETE /api/receipts/{id}.
Admin must succeed."""
import os
import pytest
import requests

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')
ADMIN_EMAIL = "digital2csc@gmail.com"
ADMIN_PASS = "laptopM@459"
BRANCH_EMAIL = "testbranchperm@shreesamarth.com"
BRANCH_PASS = "Branch@123"


def _login(email, password):
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, f"login failed for {email}: {r.status_code} {r.text}"
    data = r.json()
    return data.get("token") or data.get("access_token")


@pytest.fixture(scope="module")
def admin_token():
    return _login(ADMIN_EMAIL, ADMIN_PASS)


@pytest.fixture(scope="module")
def branch_setup(admin_token):
    """Create branch (empty perms) + one receipt scoped to it. Cleanup after."""
    h = {"Authorization": f"Bearer {admin_token}"}
    # Try to create branch; if 400 conflict, look up existing
    br_resp = requests.post(f"{BASE_URL}/api/branches", json={
        "name": "TEST BRANCH PERM",
        "email": BRANCH_EMAIL,
        "password": BRANCH_PASS,
        "active": True,
    }, headers=h)
    if br_resp.status_code >= 400:
        # already exists? find it
        listing = requests.get(f"{BASE_URL}/api/branches", headers=h).json()
        existing = next((b for b in listing if b.get("email") == BRANCH_EMAIL), None)
        assert existing, f"branch create failed: {br_resp.status_code} {br_resp.text}"
        branch = existing
        # reset password
        requests.put(f"{BASE_URL}/api/branches/{branch['id']}", json={
            **branch, "password": BRANCH_PASS, "active": True
        }, headers=h)
    else:
        branch = br_resp.json()

    branch_id = branch["id"]

    # Seed receipt
    rec_resp = requests.post(f"{BASE_URL}/api/receipts", json={
        "branch_id": branch_id,
        "doc_no": "TEST_PERM_003",
        "doc_date": "2026-07-29",
        "type": "Service",
        "service_name": "PAN Card",
        "customer_name": "PERM TEST",
        "mobile": "9111000111",
        "amount": 300,
        "advance": 300,
        "paid_amount": 300,
        "balance": 0,
        "status": "Pending",
    }, headers=h)
    assert rec_resp.status_code in (200, 201), f"receipt seed failed: {rec_resp.status_code} {rec_resp.text}"
    receipt = rec_resp.json()

    yield {"branch_id": branch_id, "receipt": receipt}

    # Cleanup
    requests.delete(f"{BASE_URL}/api/receipts/{receipt['id']}", headers=h)
    requests.delete(f"{BASE_URL}/api/branches/{branch_id}", headers=h)


@pytest.fixture(scope="module")
def branch_token(branch_setup):
    return _login(BRANCH_EMAIL, BRANCH_PASS)


def test_branch_user_has_empty_receipt_perms(branch_token):
    r = requests.get(f"{BASE_URL}/api/auth/me", headers={"Authorization": f"Bearer {branch_token}"})
    assert r.status_code == 200
    me = r.json()
    assert me.get("role") == "branch"
    perms = (me.get("permissions") or {}).get("Receipt") or {}
    assert not perms.get("edit"), f"expected Receipt.edit=false, got {perms}"
    assert not perms.get("delete"), f"expected Receipt.delete=false, got {perms}"


def test_branch_put_receipt_forbidden(branch_token, branch_setup):
    """BRANCH user without Receipt.edit permission must get 403 on PUT."""
    rec = branch_setup["receipt"]
    r = requests.put(
        f"{BASE_URL}/api/receipts/{rec['id']}",
        json={**rec, "customer_name": "HACKED"},
        headers={"Authorization": f"Bearer {branch_token}"},
    )
    assert r.status_code == 403, f"expected 403, got {r.status_code}: {r.text}"


def test_branch_delete_receipt_forbidden(branch_token, branch_setup):
    """BRANCH user without Receipt.delete permission must get 403 on DELETE."""
    rec = branch_setup["receipt"]
    r = requests.delete(
        f"{BASE_URL}/api/receipts/{rec['id']}",
        headers={"Authorization": f"Bearer {branch_token}"},
    )
    assert r.status_code == 403, f"expected 403, got {r.status_code}: {r.text}"


def test_admin_put_receipt_succeeds(admin_token, branch_setup):
    rec = branch_setup["receipt"]
    r = requests.put(
        f"{BASE_URL}/api/receipts/{rec['id']}",
        json={**rec, "remark_1": "admin ok"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert r.status_code in (200, 201), f"admin PUT failed: {r.status_code} {r.text}"


def test_branch_with_perms_can_put_and_delete(admin_token, branch_setup):
    """After granting Receipt.edit + Receipt.delete via PUT /api/branches/{id},
    branch user should be able to PUT and DELETE receipts (200)."""
    h_admin = {"Authorization": f"Bearer {admin_token}"}
    branch_id = branch_setup["branch_id"]

    # Fetch current permissions
    gp = requests.get(f"{BASE_URL}/api/branches/{branch_id}/permissions", headers=h_admin)
    assert gp.status_code == 200, gp.text
    perms = gp.json().get("permissions") or {}
    perms.setdefault("Receipt", {})
    perms["Receipt"]["view"] = True
    perms["Receipt"]["edit"] = True
    perms["Receipt"]["delete"] = True

    # Grant via PUT /api/branches/{id}/permissions (the dedicated endpoint;
    # BranchUpdate model doesn't include 'permissions' so /api/branches/{id}
    # silently drops it -- this is a real API quirk to note.)
    up = requests.put(
        f"{BASE_URL}/api/branches/{branch_id}/permissions",
        json={"permissions": perms},
        headers=h_admin,
    )
    assert up.status_code == 200, f"grant perms failed: {up.status_code} {up.text}"

    # Verify persisted
    gp2 = requests.get(f"{BASE_URL}/api/branches/{branch_id}/permissions", headers=h_admin)
    assert gp2.status_code == 200
    got = gp2.json().get("permissions") or {}
    assert got.get("Receipt", {}).get("edit") is True
    assert got.get("Receipt", {}).get("delete") is True

    # Re-login branch to pick up new perms
    btoken = _login(BRANCH_EMAIL, BRANCH_PASS)
    bh = {"Authorization": f"Bearer {btoken}"}

    # Create a fresh receipt as admin scoped to branch
    rc = requests.post(f"{BASE_URL}/api/receipts", json={
        "branch_id": branch_id,
        "doc_no": "TEST_PERM_GRANT_001",
        "doc_date": "2026-07-29",
        "type": "Service",
        "service_name": "PAN Card",
        "customer_name": "GRANTED TEST",
        "mobile": "9111000113",
        "amount": 400,
        "paid_amount": 400,
        "balance": 0,
        "status": "Pending",
    }, headers=h_admin)
    assert rc.status_code in (200, 201), rc.text
    rec = rc.json()

    # PUT with perms → 200
    pu = requests.put(
        f"{BASE_URL}/api/receipts/{rec['id']}",
        json={**rec, "remark_1": "branch edit ok"},
        headers=bh,
    )
    assert pu.status_code == 200, f"branch PUT with edit perm failed: {pu.status_code} {pu.text}"

    # DELETE with perms → 200
    de = requests.delete(f"{BASE_URL}/api/receipts/{rec['id']}", headers=bh)
    assert de.status_code in (200, 204), f"branch DELETE with delete perm failed: {de.status_code} {de.text}"

    # Verify actually deleted
    lookup = requests.get(f"{BASE_URL}/api/receipts", headers=h_admin)
    if lookup.status_code == 200:
        assert not any(r.get("id") == rec["id"] for r in lookup.json()), "receipt still exists after delete"


def test_admin_can_delete_receipt_last(admin_token, branch_setup):
    """Not actually deleting (fixture teardown will); test with a fresh receipt."""
    h = {"Authorization": f"Bearer {admin_token}"}
    rec = requests.post(f"{BASE_URL}/api/receipts", json={
        "branch_id": branch_setup["branch_id"],
        "doc_no": "TEST_PERM_003_DEL",
        "doc_date": "2026-07-29",
        "type": "Service",
        "service_name": "PAN Card",
        "customer_name": "DEL TEST",
        "mobile": "9111000112",
        "amount": 100,
        "paid_amount": 100,
        "balance": 0,
        "status": "Pending",
    }, headers=h).json()
    r = requests.delete(f"{BASE_URL}/api/receipts/{rec['id']}", headers=h)
    assert r.status_code in (200, 204), f"admin DELETE failed: {r.status_code} {r.text}"
