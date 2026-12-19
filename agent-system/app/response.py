"""统一响应结构唯一构造入口：{"ok", "data", "error"}。"""
from app.config import CONFIG

DISCLAIMER = CONFIG["project"]["disclaimer"]


def ok(data=None, **extra):
    payload = dict(data or {})
    payload.update(extra)
    payload["disclaimer"] = DISCLAIMER  # 数据性质：所有响应固定携带演练声明
    return {"ok": True, "data": payload, "error": None}


def fail(code, msg):
    return {"ok": False, "data": {"disclaimer": DISCLAIMER}, "error": {"code": code, "msg": msg}}
