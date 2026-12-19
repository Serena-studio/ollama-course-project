"""配置加载：全局唯一 config.yaml，环境变量覆盖模型地址与密钥。"""
from pathlib import Path
import os
import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.yaml"


def load_config():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    # 环境变量覆盖（密钥只从环境注入，禁止写入文件）
    if os.environ.get("AGENT_LLM_BASE_URL"):
        cfg["llm"]["base_url"] = os.environ["AGENT_LLM_BASE_URL"]
    if os.environ.get("AGENT_LLM_MODEL"):
        cfg["llm"]["model"] = os.environ["AGENT_LLM_MODEL"]
    # 关键红线：模型角色 can_confirm 硬编码 false，不允许配置覆盖
    cfg["roles"]["model"]["can_confirm"] = False
    return cfg


CONFIG = load_config()

# 未知角色：最小权限全 False
DEFAULT_PERMISSION = {k: False for k in ("can_query", "can_raise_change", "can_confirm", "can_audit")}


def permissions_for(role_key):
    if not role_key:
        return dict(DEFAULT_PERMISSION)
    role = CONFIG["roles"].get(role_key)
    if not role:
        return dict(DEFAULT_PERMISSION)
    perms = dict(DEFAULT_PERMISSION)
    perms.update({k: bool(role.get(k, False)) for k in DEFAULT_PERMISSION})
    if role_key == "model":
        perms["can_confirm"] = False  # 再次强制
    return perms
