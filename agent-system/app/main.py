"""FastAPI 入口：lifespan 建表 + 导入合成样本；接口统一前缀 /api。"""
import json
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Header
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.exceptions import RequestValidationError

from app.config import CONFIG, permissions_for
from app.db import init_db, connect
from app.response import ok, fail
from app.errors import BizError
from app.importer import import_pack
from app.checker import get_pack, judge_versions, build_checklist
from app.workflow import enqueue_doubt, get_queue, confirm_queue, get_audit, acceptance

ROOT = Path(__file__).resolve().parent.parent
SAMPLE_PATH = ROOT / "app" / "samples" / "sample_packs.json"


@asynccontextmanager
async def lifespan(app):
    init_db()
    with open(SAMPLE_PATH, "r", encoding="utf-8") as f:
        samples = json.load(f)
    for s in samples:
        import_pack(s, actor="bootstrap", role_key="system")
    yield


app = FastAPI(title="进出口代理单证一致性核对助手（合成演练）", lifespan=lifespan)


@app.exception_handler(BizError)
async def biz_error_handler(request, exc):
    return JSONResponse(status_code=400, content=fail(exc.code, exc.msg))


@app.exception_handler(RequestValidationError)
async def validation_handler(request, exc):
    return JSONResponse(status_code=400, content=fail("SAMPLE_INVALID", "请求参数不合法"))


@app.exception_handler(Exception)
async def internal_handler(request, exc):
    # 错误详情不回传前端，避免泄露表结构
    return JSONResponse(status_code=500, content=fail("INTERNAL_ERROR", "服务内部错误"))


def _role_perms(x_role):
    return permissions_for(x_role)


@app.get("/api/health")
def health():
    return ok({"status": "healthy", "project": CONFIG["project"]["name"],
               "code": CONFIG["project"]["code"], "pipeline_nodes": CONFIG["pipeline"]["nodes"]})


@app.post("/api/import")
def import_endpoint(body: dict, x_role: str = Header(None), x_actor: str = Header(None)):
    perms = _role_perms(x_role)
    if not perms["can_raise_change"]:
        raise BizError("FORBIDDEN", "该角色无权导入")
    result = import_pack(body, actor=x_actor or x_role or "anonymous", role_key=x_role or "unknown")
    return ok(result)


@app.get("/api/packs/{pack_id}")
def pack_endpoint(pack_id: str, x_role: str = Header(None), x_actor: str = Header(None)):
    perms = _role_perms(x_role)
    if not perms["can_query"]:
        raise BizError("FORBIDDEN", "角色未登记或无查询权")
    return ok(get_pack(pack_id, x_actor or x_role or "anonymous", x_role or "unknown"))


@app.get("/api/packs/{pack_id}/checklist")
def checklist_endpoint(pack_id: str, x_role: str = Header(None), x_actor: str = Header(None)):
    perms = _role_perms(x_role)
    if not perms["can_query"]:
        raise BizError("FORBIDDEN", "角色未登记或无查询权")
    return ok(build_checklist(pack_id, x_actor or x_role or "anonymous", x_role or "unknown"))


@app.get("/api/packs/{pack_id}/versions/judge")
def judge_endpoint(pack_id: str, x_role: str = Header(None)):
    perms = _role_perms(x_role)
    if not perms["can_query"]:
        raise BizError("FORBIDDEN", "角色未登记或无查询权")
    return ok(judge_versions(pack_id))


@app.get("/api/queue")
def queue_endpoint(pack_id: str = None, x_role: str = Header(None)):
    perms = _role_perms(x_role)
    if not perms["can_query"]:
        raise BizError("FORBIDDEN", "角色未登记或无查询权")
    return ok({"queue": get_queue(pack_id)})


@app.post("/api/queue/enqueue")
def enqueue_endpoint(body: dict, x_role: str = Header(None), x_actor: str = Header(None)):
    perms = _role_perms(x_role)
    if not perms["can_raise_change"]:
        raise BizError("FORBIDDEN", "该角色无权提变更")
    pack_id = body.get("pack_id")
    if not pack_id:
        raise BizError("SAMPLE_INVALID", "缺少 pack_id")
    return ok(enqueue_doubt(pack_id, x_actor or "system", x_role or "unknown"))


@app.post("/api/queue/{queue_id}/confirm")
def confirm_endpoint(queue_id: str, x_role: str = Header(None), x_actor: str = Header(None)):
    perms = _role_perms(x_role)
    return ok(confirm_queue(queue_id, x_actor or x_role or "anonymous", x_role or "unknown", perms))


@app.get("/api/audit")
def audit_endpoint(pack_id: str = None, x_role: str = Header(None), x_actor: str = Header(None)):
    perms = _role_perms(x_role)
    rows = get_audit(x_actor or x_role or "anonymous", x_role or "unknown", perms, pack_id)
    return ok({"audit_logs": rows})


@app.post("/api/acceptance")
def acceptance_endpoint(body: dict = None, x_role: str = Header(None)):
    perms = _role_perms(x_role)
    if not perms["can_query"]:
        raise BizError("FORBIDDEN", "角色未登记或无查询权")
    count = (body or {}).get("sample_count", 50)
    return ok(acceptance(count))


@app.post("/api/llm/probe")
def llm_probe(body: dict, x_role: str = Header(None)):
    """模型接入核验：真实调用一次模型，返回调用证据。"""
    perms = _role_perms(x_role)
    if not perms["can_query"]:
        raise BizError("FORBIDDEN", "角色未登记或无查询权")
    from app.llm import probe
    prompt = (body or {}).get("prompt", "用一句话介绍这个项目：进出口代理单证一致性核对助手（只读比对+人工确认；不做审批与放行）。")
    return ok(probe(prompt))


@app.get("/healthz", include_in_schema=False)
def healthz():
    return ok({"status": "healthy"})


@app.get("/packs/{pack_id}/checklist", response_class=HTMLResponse, include_in_schema=False)
def checklist_page(pack_id: str):
    """阶段4：Jinja2 缺项清单页（只读展示）。"""
    from jinja2 import Template
    data = build_checklist(pack_id, "viewer", "model")
    rows = data["checklist"]
    tpl = Template(
        "<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>"
        "<title>缺项清单 {{ pack_id }}</title><style>"
        "body{font-family:'Microsoft YaHei',sans-serif;margin:24px;color:#222}"
        "h1{font-size:20px} table{border-collapse:collapse;width:100%;font-size:13px}"
        "th,td{border:1px solid #ccc;padding:6px;text-align:left} th{background:#eef2f7}"
        ".meta{color:#666;font-size:12px;margin-bottom:12px}"
        ".disc{margin-top:14px;font-size:12px;color:#8a4b08}</style></head><body>"
        "<h1>缺项清单 · {{ pack_id }}</h1>"
        "<p class='meta'>一页缺项清单 + 来源定位；供人工确认使用，不含通过/驳回/放行结论。</p>"
        "<table><tr><th>字段</th><th>状态</th><th>各单据值</th><th>来源位置</th><th>建议动作</th><th>人工确认</th></tr>"
        "{% for c in rows %}<tr><td>{{ c['field_label'] }}</td><td>{{ c['status'] }}</td>"
        "<td>{% for v in c['values'] %}{{ v['doc_no'] }}: {{ v['value'] }}{% if v['flag'] %} ({{ v['flag'] }}){% endif %}<br>{% endfor %}</td>"
        "<td>{{ c['source_ref'] }}</td><td>{{ c['suggested_action'] }}</td>"
        "<td>{{ c['human_confirm'] if c['human_confirm'] else '（空·待人工确认）' }}</td></tr>{% endfor %}</table>"
        "<p class='disc'>{{ disc }}</p></body></html>")
    return tpl.render(pack_id=pack_id, rows=rows, disc=CONFIG["project"]["disclaimer"])
