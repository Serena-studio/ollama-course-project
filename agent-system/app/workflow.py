"""阶段3：人工队列流转 + 唯一确认人闸门；阶段4：审计检索 + 50票验收。"""
import json
from app.config import CONFIG
from app.db import connect
from app.errors import BizError
from app.importer import audit

BUSINESS_TIME = CONFIG["pipeline"]["nodes"]  # 仅占位，避免未使用告警


def _rows(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def enqueue_doubt(pack_id, actor="system", role_key="checker"):
    """存疑项一律入队并暂停，禁默认通过。基于缺项清单的非空项。"""
    from app.checker import build_checklist
    result = build_checklist(pack_id, actor, role_key)
    items = result["checklist"]
    if not items:
        return {"pack_id": pack_id, "enqueued": 0}
    conn = connect()
    added = 0
    try:
        conn.execute("BEGIN")
        for c in items:
            doc_id = f"{pack_id}-{c['field']}"
            reason = c["status"]
            exists = conn.execute(
                "SELECT 1 FROM manual_queue WHERE pack_id=? AND doc_id=? AND reason=?",
                (pack_id, doc_id, reason)).fetchone()
            if exists:
                continue  # QUEUE_CONFLICT 的幂等处理：不重复入队
            conn.execute(
                "INSERT INTO manual_queue(queue_id,pack_id,doc_id,reason,status,detail,business_time) "
                "VALUES(?,?,?,?,?,?,?)",
                (f"Q-{pack_id}-{c['field']}", pack_id, doc_id, reason, "open",
                 json.dumps(c, ensure_ascii=False), "2026-12-17T09:00:00"),
            )
            added += 1
        audit(conn, actor, role_key, "enqueue_doubt", pack_id=pack_id,
              detail={"enqueued": added, "total": len(items)})
        conn.commit()
        return {"pack_id": pack_id, "enqueued": added, "status": "paused_pending_human"}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_queue(pack_id=None):
    conn = connect()
    try:
        if pack_id:
            rows = _rows(conn, "SELECT * FROM manual_queue WHERE pack_id=? ORDER BY queue_id", (pack_id,))
        else:
            rows = _rows(conn, "SELECT * FROM manual_queue ORDER BY queue_id")
        return [{"queue_id": r["queue_id"], "pack_id": r["pack_id"], "doc_id": r["doc_id"],
                 "reason": r["reason"], "status": r["status"], "resolved_by": r["resolved_by"],
                 "resolved_at": r["resolved_at"], "business_time": r["business_time"],
                 "system_time": r["system_time"], "detail": json.loads(r["detail"])} for r in rows]
    finally:
        conn.close()


def confirm_queue(queue_id, actor, role_key, perms):
    """唯一确认人闸门：仅 can_confirm=true 的角色可确认；模型硬编码 false。"""
    if not perms.get("can_confirm"):
        if role_key == "model":
            raise BizError("CONFIRM_DENIED", "模型角色无确认权（硬编码，不可配置覆盖）")
        raise BizError("CONFIRM_DENIED", "该角色非唯一确认人，不可确认放行")
    conn = connect()
    try:
        conn.execute("BEGIN")
        row = conn.execute("SELECT * FROM manual_queue WHERE queue_id=?", (queue_id,)).fetchone()
        if not row:
            conn.rollback()
            raise BizError("NOT_FOUND", f"队列项不存在: {queue_id}")
        if row["status"] == "confirmed":
            conn.rollback()
            raise BizError("QUEUE_CONFLICT", "该存疑项已确认，不可重复确认")
        conn.execute(
            "UPDATE manual_queue SET status='confirmed', resolved_by=?, resolved_at=datetime('now') "
            "WHERE queue_id=?", (actor, queue_id))
        audit(conn, actor, role_key, "confirm_queue", pack_id=row["pack_id"],
              doc_id=row["doc_id"], detail={"queue_id": queue_id, "actor": actor})
        conn.commit()
        return {"queue_id": queue_id, "status": "confirmed", "resolved_by": actor}
    except BizError:
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_audit(actor, role_key, perms, pack_id=None):
    """仅 auditor 角色可检索。"""
    if not perms.get("can_audit"):
        raise BizError("FORBIDDEN", "仅审计角色可检索审计日志")
    conn = connect()
    try:
        if pack_id:
            rows = _rows(conn, "SELECT * FROM audit_logs WHERE pack_id=? ORDER BY audit_id", (pack_id,))
        else:
            rows = _rows(conn, "SELECT * FROM audit_logs ORDER BY audit_id")
        return [{k: r[k] for k in ("audit_id", "actor", "role_key", "action", "pack_id",
                                   "doc_id", "version_no", "system_time")} | {"detail": json.loads(r["detail"])}
                for r in rows]
    finally:
        conn.close()


def acceptance(sample_count=50):
    """50票验收脚本：样本预设差异全部定位到原单据字段。返回定位覆盖率。"""
    conn = connect()
    try:
        packs = _rows(conn, "SELECT DISTINCT pack_id FROM documents ORDER BY pack_id")
        total = 0
        located = 0
        detail = []
        for p in packs:
            result = __import__("app.checker", fromlist=["build_checklist"]).build_checklist(p["pack_id"])
            for item in result["checklist"]:
                total += 1
                ok_loc = bool(item.get("source_ref")) and all(
                    v.get("source_file") for v in item.get("values", []))
                if ok_loc:
                    located += 1
                detail.append({"pack_id": p["pack_id"], "field": item["field"],
                               "status": item["status"], "located": ok_loc})
        return {"sample_packs": len(packs), "generated": sample_count,
                "differences": total, "located": located,
                "rate": round(located / total, 4) if total else 1.0,
                "detail": detail[:20]}
    finally:
        conn.close()
