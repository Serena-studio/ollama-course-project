"""阶段2：白名单校验、缺失/未确认区分、版本双条件判定、缺项清单+来源定位。"""
import json
from app.config import CONFIG
from app.db import connect
from app.errors import BizError

FIELDS = CONFIG["field_whitelist"]
MISSING = CONFIG["markers"]["missing"]
UNCONFIRMED = CONFIG["markers"]["unconfirmed"]

FIELD_LABELS = {
    "goods_name": "商品名称", "unit": "单位", "quantity": "数量",
    "package_count": "装箱数", "unit_price": "单价", "amount": "金额",
}


def _rows(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def get_pack(pack_id, actor, role_key):
    """只读查询：先验权限，查询即审计（先写审计再返回）。"""
    from app.importer import audit
    conn = connect()
    try:
        docs = _rows(conn, "SELECT * FROM documents WHERE pack_id=?", (pack_id,))
        if not docs:
            raise BizError("NOT_FOUND", f"单证包不存在: {pack_id}")
        versions = []
        handovers = []
        audit_rows = []
        for d in docs:
            versions.extend(_rows(conn, "SELECT * FROM versions WHERE doc_id=?", (d["doc_id"],)))
        handovers = _rows(conn, "SELECT * FROM handovers WHERE pack_id=?", (pack_id,))
        audit(conn, actor, role_key, "query_pack", pack_id=pack_id,
              detail={"doc_count": len(docs), "version_count": len(versions)})
        conn.commit()
        out_docs = []
        for d in docs:
            out_docs.append({
                "doc_id": d["doc_id"], "doc_type": d["doc_type"], "doc_no": d["doc_no"],
                "source_file": d["source_file"], "page_ref": d["page_ref"],
                "payload": json.loads(d["payload"]),
            })
        out_versions = [{
            "doc_id": v["doc_id"], "version_no": v["version_no"],
            "is_effective": v["is_effective"], "confirm_state": v["confirm_state"],
            "void_reason": v["void_reason"], "valid_until": v["valid_until"],
            "business_time": v["business_time"], "system_time": v["system_time"],
        } for v in versions]
        return {
            "pack_id": pack_id, "documents": out_docs, "versions": out_versions,
            "handovers": [{k: h[k] for k in ("node", "from_role", "to_role", "version_no", "open_items", "deadline")}
                          for h in handovers],
        }
    finally:
        conn.close()


def judge_versions(pack_id):
    """版本双条件判定：is_effective=1 且 confirm_state=confirmed 才算有效；禁按文件名猜。"""
    conn = connect()
    try:
        rows = _rows(conn,
            "SELECT v.*, d.doc_type FROM versions v JOIN documents d ON v.doc_id=d.doc_id "
            "WHERE d.pack_id=? ORDER BY v.doc_id, v.version_no", (pack_id,))
        if not rows:
            raise BizError("NOT_FOUND", f"单证包无版本记录: {pack_id}")
        result = []
        for r in rows:
            effective = bool(r["is_effective"]) and r["confirm_state"] == "confirmed"
            result.append({
                "doc_id": r["doc_id"], "doc_type": r["doc_type"],
                "version_no": r["version_no"], "is_effective": bool(r["is_effective"]),
                "confirm_state": r["confirm_state"], "valid_until": r["valid_until"],
                "business_time": r["business_time"], "system_time": r["system_time"],
                "is_current": effective,
                "reason": ("双条件满足（有效+已确认）" if effective else
                           "未确认，不作有效版本" if r["confirm_state"] != "confirmed" else "未标记有效"),
            })
        return {"pack_id": pack_id, "versions": result}
    finally:
        conn.close()


def build_checklist(pack_id, actor="system", role_key="model"):
    """生成缺项清单：固定字段，status 区分 missing/unconfirmed/mismatch，来源可回溯。"""
    from app.importer import audit
    conn = connect()
    try:
        docs = _rows(conn, "SELECT * FROM documents WHERE pack_id=?", (pack_id,))
        if not docs:
            raise BizError("NOT_FOUND", f"单证包不存在: {pack_id}")
        # 有效版本 doc_id 集合（双条件）
        eff = _rows(conn,
            "SELECT v.doc_id FROM versions v JOIN documents d ON v.doc_id=d.doc_id "
            "WHERE d.pack_id=? AND v.is_effective=1 AND v.confirm_state='confirmed'", (pack_id,))
        effective_ids = {r["doc_id"] for r in eff}
        all_versions = {}
        for r in _rows(conn,
            "SELECT v.* FROM versions v JOIN documents d ON v.doc_id=d.doc_id WHERE d.pack_id=?", (pack_id,)):
            all_versions.setdefault(r["doc_id"], []).append(r)

        checklist = []
        for field in FIELDS:
            values = []
            for d in docs:
                payload = json.loads(d["payload"])
                val = payload.get(field)
                status_val = MISSING if val in (None, "") else val
                # 未确认版本上的字段标记 unconfirmed
                if d["doc_id"] not in effective_ids and status_val != MISSING:
                    status_ref = f"{UNCONFIRMED}({d['doc_id']} 版本未确认)"
                else:
                    status_ref = ""
                vers = all_versions.get(d["doc_id"], [])
                ver_no = ",".join(v["version_no"] for v in vers) or "v?"
                values.append({
                    "doc_no": d["doc_no"], "doc_type": d["doc_type"],
                    "value": status_val, "source_file": d["source_file"],
                    "page_ref": d["page_ref"], "version_no": ver_no,
                    "flag": status_ref,
                })
            present = [v["value"] for v in values if v["value"] != MISSING]
            any_unconfirmed = any(v["flag"] for v in values)
            distinct = set(str(x) for x in present)
            if not present:
                status = "missing"
                action = "补件：请客户提供该字段"
            elif any_unconfirmed:
                status = "unconfirmed"
                action = "请业务负责人确认有效版本后再比对"
            elif len(distinct) > 1:
                status = "mismatch"
                action = "请业务负责人确认差异来源，人工裁定"
            else:
                continue  # 一致字段不进缺项清单
            checklist.append({
                "pack_id": pack_id,
                "doc_no": ",".join(v["doc_no"] for v in values),
                "field": field,
                "field_label": FIELD_LABELS.get(field, field),
                "status": status,
                "values": values,
                "source_ref": "; ".join(f"{v['source_file']}#{v['page_ref'] or '-'} v{v['version_no']}" for v in values),
                "suggested_action": action,
                "human_confirm": None,  # 空即未确认，禁止预填
            })

        audit(conn, actor, role_key, "build_checklist", pack_id=pack_id,
              detail={"items": len(checklist), "statuses": [c["status"] for c in checklist]})
        conn.commit()
        return {"pack_id": pack_id, "checklist": checklist, "count": len(checklist)}
    finally:
        conn.close()
