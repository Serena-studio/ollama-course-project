"""只读导入器：幂等、整包事务、审计留痕、五段链路校验。"""
import json
from app.config import CONFIG
from app.db import connect
from app.errors import BizError

NODES = CONFIG["pipeline"]["nodes"]
MISSING = CONFIG["markers"]["missing"]
UNCONFIRMED = CONFIG["markers"]["unconfirmed"]


def audit(conn, actor, role_key, action, pack_id=None, doc_id=None, version_no=None, detail=None):
    """审计留痕：全量 detail JSON，不留摘要。"""
    conn.execute(
        "INSERT INTO audit_logs(actor,role_key,action,pack_id,doc_id,version_no,detail) "
        "VALUES(?,?,?,?,?,?,?)",
        (actor, role_key, action, pack_id, doc_id, version_no,
         json.dumps(detail or {}, ensure_ascii=False)),
    )


def validate_sample(sample):
    if not isinstance(sample, dict) or not sample.get("pack_id"):
        raise BizError("SAMPLE_INVALID", "样本缺少 pack_id")
    docs = sample.get("documents", [])
    if not isinstance(docs, list) or not docs:
        raise BizError("SAMPLE_INVALID", "样本 documents 为空")
    for d in docs:
        for key in ("doc_id", "doc_type", "doc_no", "source_file", "payload"):
            if key not in d:
                raise BizError("SAMPLE_INVALID", f"document 缺少字段 {key}")
    for h in sample.get("handovers", []):
        if h.get("node") not in NODES:
            raise BizError("SAMPLE_INVALID", f"交接节点不在五段链路内: {h.get('node')}")
    for v in sample.get("versions", []):
        if v.get("confirm_state") not in ("confirmed", "unconfirmed", "void"):
            raise BizError("SAMPLE_INVALID", f"未知确认状态: {v.get('confirm_state')}")


def import_pack(sample, actor="system", role_key="system"):
    """幂等导入；以 documents 中该 pack 是否已有记录判断是否跳过。整包事务，任一失败回滚。"""
    validate_sample(sample)
    conn = connect()
    try:
        conn.execute("BEGIN")
        pack_id = sample["pack_id"]
        exists = conn.execute(
            "SELECT 1 FROM documents WHERE pack_id=? LIMIT 1", (pack_id,)
        ).fetchone()
        if exists:
            conn.rollback()
            return {"pack_id": pack_id, "imported": False, "skipped": True}

        for d in sample["documents"]:
            conn.execute(
                "INSERT OR IGNORE INTO documents(doc_id,pack_id,doc_type,doc_no,payload,source_file,page_ref) "
                "VALUES(?,?,?,?,?,?,?)",
                (d["doc_id"], pack_id, d["doc_type"], d["doc_no"],
                 json.dumps(d["payload"], ensure_ascii=False), d["source_file"], d.get("page_ref")),
            )
        for v in sample.get("versions", []):
            conn.execute(
                "INSERT OR IGNORE INTO versions(version_id,doc_id,version_no,is_effective,confirm_state,"
                "void_reason,valid_until,business_time) VALUES(?,?,?,?,?,?,?,?)",
                (v["version_id"], v["doc_id"], v["version_no"], int(v.get("is_effective", 0)),
                 v.get("confirm_state", "unconfirmed"), v.get("void_reason"),
                 v.get("valid_until"), v["business_time"]),
            )
        for h in sample.get("handovers", []):
            conn.execute(
                "INSERT OR IGNORE INTO handovers(handover_id,pack_id,node,from_role,to_role,version_no,open_items,deadline) "
                "VALUES(?,?,?,?,?,?,?,?)",
                (h["handover_id"], pack_id, h["node"], h.get("from_role"), h.get("to_role"),
                 h.get("version_no"), h.get("open_items"), h.get("deadline")),
            )
        audit(conn, actor, role_key, "import", pack_id=pack_id,
              detail={"documents": len(sample["documents"]),
                      "versions": len(sample.get("versions", [])),
                      "handovers": len(sample.get("handovers", []))})
        conn.commit()
        return {"pack_id": pack_id, "imported": True, "skipped": False}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
