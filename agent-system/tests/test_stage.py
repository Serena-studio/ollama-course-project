"""阶段1-4 验证用例。使用 httpx ASGITransport 直接测 app，不依赖外部服务。"""
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.db import reset_db
from app.config import permissions_for

HEADERS_OK = {"X-Role": "specialist", "X-Actor": "tester"}


@pytest.fixture(scope="module")
def client():
    reset_db()  # 清空数据库， lifespan 会重新建表并导入样本
    with TestClient(app) as c:  # 进入上下文时触发 lifespan
        yield c


def test_health(client):
    r = client.get("/api/health").json()
    assert r["ok"] is True
    assert "disclaimer" in r["data"]
    assert r["data"]["code"] == "AGENT-DOCS-001"


def test_import_idempotent(client):
    # lifespan 已导入内置样本；用新 pack 验证首次导入 + 重复跳过
    with open("app/samples/sample_packs.json", encoding="utf-8") as f:
        import json
        sample = json.loads(json.dumps(json.load(f)[0]))
    sample["pack_id"] = "P2026-TEST-IDEMPOTENT"
    for d in sample["documents"]:
        d["doc_id"] = d["doc_id"].replace("P2026-001", "P2026-TEST-IDEMPOTENT")
    for v in sample["versions"]:
        v["version_id"] = v["version_id"].replace("P2026-001", "P2026-TEST-IDEMPOTENT")
        v["doc_id"] = v["doc_id"].replace("P2026-001", "P2026-TEST-IDEMPOTENT")
    for h in sample["handovers"]:
        h["pack_id"] = "P2026-TEST-IDEMPOTENT"
        h["handover_id"] = h["handover_id"].replace("P2026-001", "P2026-TEST-IDEMPOTENT")
    r1 = client.post("/api/import", json=sample, headers={"X-Role": "business_owner", "X-Actor": "lead"}).json()
    r2 = client.post("/api/import", json=sample, headers={"X-Role": "business_owner", "X-Actor": "lead"}).json()
    assert r1["data"]["imported"] is True
    assert r2["data"]["skipped"] is True


def test_query_structure_dual_timestamp(client):
    r = client.get("/api/packs/P2026-001", headers=HEADERS_OK).json()
    assert r["ok"] is True
    d = r["data"]
    assert d["documents"] and d["versions"]
    v = d["versions"][0]
    assert "business_time" in v and "system_time" in v  # 双时间戳


def test_unknown_role_forbidden(client):
    r = client.get("/api/packs/P2026-001", headers={"X-Role": "stranger"}).json()
    assert r["ok"] is False and r["error"]["code"] == "FORBIDDEN"


def test_not_found(client):
    r = client.get("/api/packs/P2026-999", headers=HEADERS_OK).json()
    assert r["ok"] is False and r["error"]["code"] == "NOT_FOUND"


def test_audit_on_query(client):
    before = client.get("/api/audit", headers={"X-Role": "auditor"}).json()["data"]["audit_logs"]
    client.get("/api/packs/P2026-002", headers=HEADERS_OK)
    after = client.get("/api/audit", headers={"X-Role": "auditor"}).json()["data"]["audit_logs"]
    assert len(after) > len(before)


def test_audit_forbidden_for_specialist(client):
    r = client.get("/api/audit", headers=HEADERS_OK).json()
    assert r["ok"] is False and r["error"]["code"] == "FORBIDDEN"


def test_permissions_model_cannot_confirm():
    p = permissions_for("model")
    assert p["can_confirm"] is False


def test_version_dual_condition(client):
    r = client.get("/api/packs/P2026-002/versions/judge", headers=HEADERS_OK).json()
    v2 = [x for x in r["data"]["versions"] if x["version_no"] == "v2"][0]
    assert v2["is_effective"] is True and v2["confirm_state"] == "unconfirmed"
    assert v2["is_current"] is False  # 双条件未满足


def test_checklist_status_distinction(client):
    r = client.get("/api/packs/P2026-003/checklist", headers=HEADERS_OK).json()
    statuses = {c["status"] for c in r["data"]["checklist"]}
    assert "mismatch" in statuses  # 单位打/件不一致
    for c in r["data"]["checklist"]:
        assert c["human_confirm"] is None  # 禁止预填
        assert c["source_ref"]  # 来源可回溯


def test_checklist_unconfirmed(client):
    r = client.get("/api/packs/P2026-002/checklist", headers=HEADERS_OK).json()
    statuses = {c["status"] for c in r["data"]["checklist"]}
    assert "unconfirmed" in statuses


def test_manual_queue_and_confirm_gate(client):
    client.post("/api/queue/enqueue", json={"pack_id": "P2026-003"},
                headers={"X-Role": "specialist", "X-Actor": " clerk"}).json()
    q = client.get("/api/queue?pack_id=P2026-003", headers=HEADERS_OK).json()["data"]["queue"]
    assert q and q[0]["status"] == "open"
    qid = q[0]["queue_id"]
    # 一线专员不可确认
    r1 = client.post(f"/api/queue/{qid}/confirm",
                     headers={"X-Role": "specialist", "X-Actor": "clerk"}).json()
    assert r1["ok"] is False and r1["error"]["code"] == "CONFIRM_DENIED"
    # 模型角色不可确认（硬编码）
    r2 = client.post(f"/api/queue/{qid}/confirm",
                     headers={"X-Role": "model", "X-Actor": "bot"}).json()
    assert r2["ok"] is False and r2["error"]["code"] == "CONFIRM_DENIED"
    # 业务负责人可确认
    r3 = client.post(f"/api/queue/{qid}/confirm",
                     headers={"X-Role": "business_owner", "X-Actor": "manager"}).json()
    assert r3["ok"] is True
    # 重复确认 -> QUEUE_CONFLICT
    r4 = client.post(f"/api/queue/{qid}/confirm",
                     headers={"X-Role": "business_owner", "X-Actor": "manager"}).json()
    assert r4["ok"] is False and r4["error"]["code"] == "QUEUE_CONFLICT"


def test_acceptance(client):
    r = client.post("/api/acceptance", json={"sample_count": 50}, headers=HEADERS_OK).json()
    assert r["data"]["sample_packs"] >= 3
    assert r["data"]["rate"] >= 0.9


def test_checklist_html_page(client):
    r = client.get("/packs/P2026-003/checklist")
    assert r.status_code == 200
    assert "缺项清单" in r.text
    assert "单位" in r.text  # 差异字段应出现在页面
