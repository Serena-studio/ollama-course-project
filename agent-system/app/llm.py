"""模型接入：仅经 OpenAI 兼容接口调用，模型名与地址从 config.yaml 读取。
密钥只从环境变量 AGENT_LLM_KEY 注入，禁止写入文件。"""
import json
import time
import urllib.request
from app.config import CONFIG
from app.errors import BizError


def probe(prompt):
    """真实调用本地/云端模型，返回模型名、耗时与原始回答，作为接入证据。"""
    cfg = CONFIG["llm"]
    base = cfg["base_url"].rstrip("/")
    model = cfg["model"]
    url = f"{base}/api/generate"
    body = {"model": model, "prompt": prompt, "stream": False}
    req = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=cfg.get("timeout_ms", 120000) / 1000) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        raise BizError("INTERNAL_ERROR", f"模型调用失败: {type(e).__name__}")
    elapsed = round(time.time() - t0, 2)
    return {
        "model": data.get("model") or model,
        "provider": cfg["provider"],
        "elapsed_seconds": elapsed,
        "created_at": data.get("created_at"),
        "answer": (data.get("response") or "").strip(),
        "total_duration_ns": data.get("total_duration"),
    }
