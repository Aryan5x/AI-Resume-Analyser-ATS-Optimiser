"""End-to-end API tests: auth, isolation, analysis, optimizer, versions, tracker, payments, Pro gating, DB rules."""
from __future__ import annotations

import json

import pytest
from conftest import JD_BACKEND, SYNTH


# ------------------------------------------------------------------ auth
def test_register_login_me_logout(client, make_user):
    email = "flow@example.com"
    make_user(email)
    assert client.post("/api/auth/register", json={"email": email, "password": "Passw0rd!"}).status_code == 409
    assert client.post("/api/auth/login", json={"email": email, "password": "wrong-pass1"}).status_code == 401
    tok = client.post("/api/auth/login", json={"email": email, "password": "Passw0rd!"}).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    me = client.get("/api/auth/me", headers=h).json()
    assert me["email"] == email and me["subscription"]["tier"] == "free"
    assert client.post("/api/auth/logout", headers=h).status_code == 204
    assert client.get("/api/auth/me", headers=h).status_code == 401  # revoked token


@pytest.mark.parametrize("pw", ["short1", "lettersonly", "12345678"])
def test_weak_passwords_rejected(client, pw):
    assert client.post("/api/auth/register", json={"email": "weak@example.com", "password": pw}).status_code == 422


def test_protected_routes_require_auth(client):
    for path in ("/api/resumes", "/api/analysis/history", "/api/applications", "/api/dashboard/analytics", "/api/subscriptions/current"):
        assert client.get(path).status_code == 401


# ------------------------------------------------------------------ resumes + isolation
def test_upload_parse_correct_and_isolation(client, uploaded, make_user):
    h, r = uploaded
    assert r["file_type"] == "pdf" and r["parsed"]["name"] == "Aarav Kapoor" and r["detected_category"]
    upd = client.put(f"/api/resumes/{r['id']}", headers=h, json={"skills": ["Python", "reactjs", "Docker"], "summary": "Edited"}).json()
    assert upd["user_corrected"] and [s["name"] for s in upd["parsed"]["skills"]] == ["Python", "React", "Docker"]
    other = make_user()
    assert client.get(f"/api/resumes/{r['id']}", headers=other).status_code == 404
    assert client.delete(f"/api/resumes/{r['id']}", headers=other).status_code == 404
    assert client.get("/api/resumes", headers=other).json() == []


def test_upload_rejects_bad_files(client, user):
    r = client.post("/api/resumes/upload", headers=user, files={"file": ("notes.txt", b"hello", "text/plain")})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "unsupported_type"


# ------------------------------------------------------------------ analysis
def test_analysis_flow_free_user(client, uploaded):
    h, r = uploaded
    a = client.post("/api/analysis/analyze", headers=h, json={"resume_id": r["id"], "job_description": JD_BACKEND, "company": "Acme"})
    assert a.status_code == 201, a.text
    a = a.json()
    assert 0 <= a["ats_score"] <= 100 and a["ats"]["disclaimer"]
    assert {b["key"] for b in a["ats"]["breakdown"]} == {"required_skills", "preferred_skills", "semantic_similarity", "experience", "keywords", "education", "structure"}
    assert "Python" in a["skills"]["required"]["matched"] and a["suggestions"]
    assert a["tier"] == "free" and "fit_prediction" not in a and a["locked"] == ["advanced_semantic"]
    assert client.get(f"/api/analysis/{a['id']}", headers=h).json()["ats_score"] == a["ats_score"]
    hist = client.get("/api/analysis/history", headers=h).json()
    assert hist["total"] == 1 and hist["items"][0]["id"] == a["id"]
    assert client.post("/api/analysis/analyze", headers=h, json={"resume_id": r["id"], "job_description": "too short " * 2}).status_code == 422


def test_job_analyzer_endpoint(client, user):
    r = client.post("/api/jobs/analyze?save=true", headers=user, json={"text": JD_BACKEND, "company": "Acme"}).json()
    assert r["id"] and "Python" in [s["name"] for s in r["parsed"]["required_skills"]]
    assert len(client.get("/api/jobs", headers=user).json()) == 1
    jid = r["id"]
    assert client.delete(f"/api/jobs/{jid}", headers=user).status_code == 204
    assert len(client.get("/api/jobs", headers=user).json()) == 0
    assert client.delete(f"/api/jobs/{jid}", headers=user).status_code == 404


# ------------------------------------------------------------------ optimizer + versions
def test_rewrite_and_versions(client, uploaded):
    h, r = uploaded
    out = client.post("/api/optimizer/rewrite", headers=h, json={"bullet": "Worked on a dashboard for buyers using FastAPI", "resume_id": r["id"]}).json()
    assert out["provider"]["provider"] == "rule_based" and out["alternatives"]
    assert all(not alt.get("issues") for alt in out["alternatives"])
    v = client.post("/api/optimizer/save-version", headers=h, json={"resume_id": r["id"], "name": "Acme - Backend", "target_company": "Acme"})
    assert v.status_code == 201
    vid = v.json()["id"]
    assert client.get(f"/api/optimizer/versions/{vid}/download?format=pdf", headers=h).content[:4] == b"%PDF"
    assert client.get(f"/api/optimizer/versions/{vid}/download?format=docx", headers=h).content[:2] == b"PK"
    v2 = client.post("/api/optimizer/save-version", headers=h, json={"resume_id": r["id"], "name": "Second"}).json()["id"]
    cmp = client.post("/api/optimizer/versions/compare", headers=h, json={"version_a": vid, "version_b": v2, "job_description": JD_BACKEND}).json()
    assert cmp["similarity"] == 1.0 and cmp["a"]["ats_for_job"] == cmp["b"]["ats_for_job"]
    # Free plan allows 2 versions
    third = client.post("/api/optimizer/save-version", headers=h, json={"resume_id": r["id"], "name": "Third"})
    assert third.status_code == 402 and third.json()["detail"]["code"] == "limit_reached"
    a = client.post("/api/analysis/analyze", headers=h, json={"resume_id": r["id"], "version_id": vid, "job_description": JD_BACKEND}).json()
    assert a["version_id"] == vid


# ------------------------------------------------------------------ applications + dashboard
def test_application_tracker_and_dashboard(client, user):
    a = client.post("/api/applications", headers=user, json={"company": "Acme", "job_title": "Backend Engineer"}).json()
    assert a["status"] == "saved"
    a = client.put(f"/api/applications/{a['id']}", headers=user, json={"status": "applied"}).json()
    assert a["application_date"]
    client.post(f"/api/applications/{a['id']}/notes", headers=user, json={"content": "Referred by a friend"})
    a = client.post(f"/api/applications/{a['id']}/interviews", headers=user, json={"scheduled_at": "2030-01-05T10:00:00Z", "round_name": "Tech 1"}).json()
    assert a["status"] == "interview" and len(a["notes"]) == 1
    hist = client.get(f"/api/applications/{a['id']}", headers=user).json()["status_history"]
    assert [h["new"] for h in hist] == ["saved", "applied", "interview"]
    assert client.put(f"/api/applications/{a['id']}", headers=user, json={"status": "hired"}).status_code == 422
    d = client.get("/api/dashboard/analytics", headers=user).json()
    assert d["stats"]["applications"] == 1 and d["stats"]["upcoming_interviews"] == 1
    assert {f["status"] for f in d["funnel"]} == {"saved", "applied", "assessment", "interview", "offer", "rejected"}
    assert d["locked"] == ["advanced_analytics"]


# ------------------------------------------------------------------ Pro gating
def test_pro_endpoints_require_subscription(client, uploaded):
    h, r = uploaded
    body = {"resume_id": r["id"], "target_role": "Machine Learning Engineer", "target_company": "Google"}
    for ep in ("project-recommendations", "company-optimization", "career-gap-analysis", "skill-roadmap", "resume-optimization"):
        res = client.post(f"/api/pro/{ep}", headers=h, json=body)
        assert res.status_code == 402 and res.json()["detail"]["code"] == "pro_required", ep


# ------------------------------------------------------------------ payments
def test_payment_flow_signature_idempotency_and_cancel(client, make_user):
    h = make_user()
    plans = client.get("/api/subscriptions/plans").json()
    assert {p["code"] for p in plans["plans"]} == {"free", "pro_monthly", "pro_yearly"} and plans["payment_provider"] == "dev"
    order = client.post("/api/payments/create-order", headers=h, json={"plan_code": "pro_yearly"}).json()
    assert client.get("/api/subscriptions/current", headers=h).json()["status"] == "payment_pending"
    # a forged frontend "success" is rejected
    bad = client.post("/api/payments/verify", headers=h, json={"razorpay_order_id": order["order_id"], "razorpay_payment_id": "pay_x", "razorpay_signature": "deadbeef"})
    assert bad.status_code == 400
    assert client.get("/api/subscriptions/current", headers=h).json()["tier"] == "free"
    # failed orders can't be retried; create a fresh one
    order = client.post("/api/payments/create-order", headers=h, json={"plan_code": "pro_yearly"}).json()
    signed = client.post("/api/payments/dev/simulate", headers=h, json=signed_req(order)).json()
    ok = client.post("/api/payments/verify", headers=h, json=signed).json()
    assert ok["status"] == "paid" and ok["subscription"]["tier"] == "pro"
    again = client.post("/api/payments/verify", headers=h, json=signed).json()
    assert again["already_processed"] is True
    hist = client.get("/api/payments/history", headers=h).json()
    paid = [p for p in hist if p["status"] == "paid"][0]
    assert client.get(f"/api/payments/{paid['id']}/receipt", headers=h).content[:4] == b"%PDF"
    sub = client.post("/api/subscriptions/cancel", headers=h).json()
    assert sub["status"] == "cancelled" and sub["tier"] == "pro"  # access kept until period end
    assert client.post("/api/subscriptions/cancel", headers=h).status_code == 409


def signed_req(order):
    return {"order_id": order["order_id"]}


def test_webhook_signature_and_duplicate_events(client, make_user):
    from app.core.config import settings
    from app.services.payments.gateways import DevGateway
    h = make_user()
    order = client.post("/api/payments/create-order", headers=h, json={"plan_code": "pro_monthly"}).json()
    payload = json.dumps({"event": "payment.captured", "payload": {"payment": {"entity": {
        "id": "pay_webhook_1", "order_id": order["order_id"], "amount": order["amount"], "status": "captured", "card": {"last4": "4242"}}}}}).encode()
    gw = DevGateway(settings.dev_payment_secret)
    assert client.post("/api/payments/webhook", content=payload, headers={"X-Razorpay-Signature": "bad"}).status_code == 400
    hdr = {"X-Razorpay-Signature": gw.sign_webhook(payload), "X-Razorpay-Event-Id": "evt_1", "Content-Type": "application/json"}
    first = client.post("/api/payments/webhook", content=payload, headers=hdr).json()
    assert first["result"] == "activated"
    assert client.post("/api/payments/webhook", content=payload, headers=hdr).json()["status"] == "duplicate"
    assert client.get("/api/subscriptions/current", headers=h).json()["tier"] == "pro"


def test_refund_requires_admin_and_revokes_pro(client, make_user):
    h = make_user()
    admin = make_user("admin@example.com")
    order = client.post("/api/payments/create-order", headers=h, json={"plan_code": "pro_monthly"}).json()
    client.post("/api/payments/verify", headers=h, json=client.post("/api/payments/dev/simulate", headers=h, json={"order_id": order["order_id"]}).json())
    pid = client.get("/api/payments/history", headers=h).json()[0]["id"]
    assert client.post(f"/api/payments/{pid}/refund", headers=h).status_code == 403
    assert client.post(f"/api/payments/{pid}/refund", headers=admin).json()["status"] == "refunded"
    assert client.get("/api/subscriptions/current", headers=h).json()["tier"] == "free"


# ------------------------------------------------------------------ Pro features end-to-end
def test_pro_workflows(client, pro_user):
    with open(SYNTH / "A_improved.pdf", "rb") as f:
        rid = client.post("/api/resumes/upload", headers=pro_user, files={"file": ("a.pdf", f, "application/pdf")}).json()["id"]
    body = {"resume_id": rid, "target_role": "Machine Learning Engineer", "target_company": "Google",
            "job_description": "Machine Learning Engineer. Requirements: Python, PyTorch, TensorFlow, SQL, machine learning, Docker, Kubernetes. "
                               "Build and deploy ML models to production. Preferred: GCP, MLOps, Spark."}
    pr = client.post("/api/pro/project-recommendations", headers=pro_user, json=body).json()
    assert pr["projects"] and pr["provenance"]["job_description"] and pr["provenance"]["company"] == "Google"
    top = pr["projects"][0]
    assert top["skills_gained"] and top["why_for_you"] and top["coverage_after"] > top["coverage_before"]
    assert not set(top["skills_gained"]) & set(pr["profile"]["skills"])  # never "recommends" what the user already has
    gap = client.post("/api/pro/career-gap-analysis", headers=pro_user, json=body).json()["gap"]
    assert 0 <= gap["overall_coverage"] <= 100 and gap["categories"] and gap["action_plan"]
    road = client.post("/api/pro/skill-roadmap", headers=pro_user, json=body).json()
    prios = {i["priority"] for i in road["items"]}
    assert prios <= {"high", "medium", "optional"} and "high" in prios
    upd = client.patch(f"/api/pro/roadmap-items/{road['items'][0]['id']}", headers=pro_user, json={"status": "done"}).json()
    assert upd["progress"]["done"] == 1
    comp = client.post("/api/pro/company-optimization", headers=pro_user, json=body).json()
    assert comp["actual_requirements"] and all(r["actual"] for r in comp["actual_requirements"])
    assert all(not r["actual"] for r in comp["market_signals"])
    assert all(not b.get("issues") for b in comp["resume_edits"]["bullets"])  # only guard-approved edits are offered
    opt = client.post("/api/pro/resume-optimization", headers=pro_user, json=body).json()
    assert "policy" in opt["edits"] and opt["document"]["sections"]
    assert client.post("/api/pro/saved-projects", headers=pro_user, json={"title": top["title"], "data": top}).status_code == 201
    assert len(client.get("/api/pro/reports", headers=pro_user).json()) == 5
    a = client.post("/api/analysis/analyze", headers=pro_user, json={"resume_id": rid, "job_description": body["job_description"]}).json()
    assert a["fit_prediction"]["label"] in ("No Fit", "Potential Fit", "Good Fit") and "evidence" in a


# ------------------------------------------------------------------ database rules
def test_database_constraints_and_cascade(client, uploaded):
    from sqlalchemy import select
    from sqlalchemy.exc import IntegrityError

    from app.database.session import SessionLocal
    from app.models import Application, ExtractedSkill, Resume, User
    h, r = uploaded
    with SessionLocal() as db:
        uid = db.get(Resume, r["id"]).user_id
        db.add(Application(user_id=uid, company="X", job_title="Y", status="hired"))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
        assert db.scalars(select(ExtractedSkill).where(ExtractedSkill.resume_id == r["id"])).first() is not None
    assert client.delete("/api/auth/me", headers=h).status_code == 204
    with SessionLocal() as db:
        assert db.get(User, uid) is None and db.get(Resume, r["id"]) is None
        assert db.scalars(select(ExtractedSkill).where(ExtractedSkill.resume_id == r["id"])).first() is None


def test_system_endpoints(client):
    h = client.get("/api/system/health").json()
    assert h["status"] == "ok" and h["models_ready"] and h["llm"]["provider"] == "rule_based"
    m = client.get("/api/system/models").json()
    assert any(a["name"] == "resume_classifier" and a.get("algorithm") for a in m["artifacts"])
