"""Admin panel API: access control, user management, free Pro, bans, payments and the audit log."""
import uuid

ADMIN = "admin@example.com"  # listed in ADMIN_EMAILS by conftest


def _id(client, headers):
    return client.get("/api/auth/me", headers=headers).json()["id"]


def test_admin_routes_are_admin_only(client, user, admin):
    assert client.get("/api/admin/overview").status_code == 401
    assert client.get("/api/admin/overview", headers=user).status_code == 403
    assert client.get("/api/admin/overview", headers=admin).status_code == 200
    me = client.get("/api/admin/me", headers=admin).json()
    assert me["email"] == ADMIN


def test_overview_and_user_list(client, admin, uploaded):
    h, _ = uploaded
    ov = client.get("/api/admin/overview", headers=admin).json()
    assert ov["users"]["total"] >= 2 and ov["content"]["resumes"] >= 1 and len(ov["signups_30d"]) == 30
    uid = _id(client, h)
    email = client.get("/api/auth/me", headers=h).json()["email"]
    found = client.get("/api/admin/users", headers=admin, params={"q": email[:12]}).json()
    row = next(u for u in found["items"] if u["id"] == uid)
    assert row["resumes"] == 1 and row["tier"] == "free" and not row["banned"]
    detail = client.get(f"/api/admin/users/{uid}", headers=admin).json()
    assert detail["counts"]["resumes"] == 1 and detail["user"]["email"] == email
    assert client.get("/api/admin/users/999999", headers=admin).status_code == 404


def test_ban_and_unban(client, admin, user):
    uid = _id(client, user)
    r = client.post(f"/api/admin/users/{uid}/ban", headers=admin, json={"reason": "spam uploads"})
    assert r.status_code == 200 and r.json()["banned"]
    blocked = client.get("/api/auth/me", headers=user)
    assert blocked.status_code == 403 and blocked.json()["detail"]["code"] == "account_suspended"
    assert "spam uploads" in blocked.json()["detail"]["message"]
    banned = client.get("/api/admin/users", headers=admin, params={"filter": "banned"}).json()["items"]
    assert any(u["id"] == uid for u in banned)
    assert client.post(f"/api/admin/users/{uid}/unban", headers=admin).status_code == 200
    assert client.get("/api/auth/me", headers=user).status_code == 200


def test_admin_cannot_ban_or_delete_self(client, admin):
    aid = _id(client, admin)
    assert client.post(f"/api/admin/users/{aid}/ban", headers=admin, json={}).status_code == 400
    assert client.delete(f"/api/admin/users/{aid}", headers=admin).status_code == 400
    assert client.post(f"/api/admin/users/{aid}/admin", headers=admin, json={"is_admin": False}).status_code == 400


def test_grant_and_revoke_pro(client, admin, user):
    uid = _id(client, user)
    r = client.post(f"/api/admin/users/{uid}/grant-pro", headers=admin, json={"days": 45, "note": "beta tester"})
    assert r.status_code == 200 and r.json()["tier"] == "pro"
    assert client.get("/api/subscriptions/current", headers=user).json()["tier"] == "pro"
    pro = client.get("/api/admin/users", headers=admin, params={"filter": "pro"}).json()["items"]
    assert any(u["id"] == uid for u in pro)
    assert client.post(f"/api/admin/users/{uid}/grant-pro", headers=admin, json={"days": 0}).status_code == 422
    r = client.post(f"/api/admin/users/{uid}/revoke-pro", headers=admin, json={"reason": "test over"})
    assert r.json()["tier"] == "free"
    assert client.get("/api/subscriptions/current", headers=user).json()["tier"] == "free"


def test_reset_usage_promote_and_delete(client, admin, make_user):
    h = make_user(f"target-{uuid.uuid4().hex[:6]}@example.com")
    uid = _id(client, h)
    client.post("/api/jobs/analyze", headers=h, json={"text": "Backend engineer with Python, FastAPI, PostgreSQL and Docker experience " * 2})
    assert client.post(f"/api/admin/users/{uid}/reset-usage", headers=admin).status_code == 200
    assert client.post(f"/api/admin/users/{uid}/admin", headers=admin, json={"is_admin": True}).json()["is_admin"]
    assert client.get("/api/admin/overview", headers=h).status_code == 200  # now an admin
    assert client.post(f"/api/admin/users/{uid}/admin", headers=admin, json={"is_admin": False}).status_code == 200
    assert client.get("/api/admin/overview", headers=h).status_code == 403
    assert client.delete(f"/api/admin/users/{uid}", headers=admin).json()["deleted"]
    assert client.get(f"/api/admin/users/{uid}", headers=admin).status_code == 404


def test_payments_refund_and_audit(client, admin, pro_user):
    uid = _id(client, pro_user)
    pays = client.get("/api/admin/payments", headers=admin, params={"status": "paid"}).json()["items"]
    mine = next(p for p in pays if p["user_id"] == uid)
    r = client.post(f"/api/admin/payments/{mine['id']}/refund", headers=admin)
    assert r.status_code == 200, r.text
    assert client.get("/api/subscriptions/current", headers=pro_user).json()["tier"] == "free"
    log = client.get("/api/admin/audit", headers=admin).json()["items"]
    assert any(a["action"] == "payment.refund" and a["target_user_id"] == uid for a in log)

    sysinfo = client.get("/api/admin/system", headers=admin).json()
    assert sysinfo["models_ready"] and sysinfo["admin_emails_configured"] >= 1
