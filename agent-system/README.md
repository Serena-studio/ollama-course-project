# 进出口代理单证一致性核对助手

> 合成演练项目 · AGENT-DOCS-001 · 所有响应固定携带「合成演练 · 不代表真实授权、业务执行或客户验收」声明。

本系统是「定位与提示」工具，不是审批或放行系统。核心交付物是**一页缺项清单 + 对应来源位置（定位到原单据字段）**，供人工确认使用。智能体只做字段一致性比对、版本双条件判定、差异来源定位、人工队列分派提醒；不做审批、放行、覆盖原值、对外结论或监管判断。

## 1. 运行步骤

环境要求：Python 3.11+（开发验证于 3.13）。

```bash
# 1. 进入项目目录
cd agent-system

# 2. 创建虚拟环境
python -m venv .venv

# 3. 安装依赖（Windows 用 .venv\Scripts\python.exe，Linux/macOS 用 .venv/bin/python）
.venv/Scripts/python.exe -m pip install -r requirements.txt

# 4. 一键跑测试 Harness（环境自检 + pytest + 汇总，14 条用例）
.venv/Scripts/python.exe scripts/run_harness.py

# 5. 启动服务（默认 8000；容器/云环境用 $PORT 并绑定 0.0.0.0）
.venv/Scripts/python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000

# 6. 打开接口文档
#    http://127.0.0.1:8000/docs
```

服务启动时会自动建表（幂等）并导入 `app/samples/sample_packs.json` 中的 3 个合成单证包。

## 2. 依赖清单

见 `requirements.txt`：fastapi、uvicorn、PyYAML、Jinja2、httpx、pytest。标准库 sqlite3 用于存储，不引入 ORM、Docker、Redis 或云服务 SDK。

## 3. 部署地址

**当前状态：尚未部署公网。** 本地启动后访问 `http://127.0.0.1:8000/docs`。部署方式见 `docs/技术方案.md` 第 9 节；点名册登记的 WorkBuddy 分享链接尚未指向本服务。

## 4. 测试方法

### 4.1 一键 Harness

```bash
.venv/Scripts/python.exe scripts/run_harness.py
```

输出示例（2026-12-17 实测）：

```
=== 进出口代理单证一致性核对助手 · 测试 Harness ===
Python 3.13.12
  [OK] 依赖 fastapi / yaml / httpx / pytest / jinja2
============================== 14 passed in 0.66s ==============================
=== 汇总：退出码=0 耗时=2.04s ===
```

### 4.2 典型接口调用

```bash
# 健康检查（带演练声明）
curl http://127.0.0.1:8000/api/health

# 查缺项清单：P2026-003 装箱单单位「打」与发票/订单「件」不一致
curl -H "X-Role: specialist" http://127.0.0.1:8000/api/packs/P2026-003/checklist

# 版本双条件判定：P2026-002 装箱单 v2 有效但未确认
curl -H "X-Role: specialist" http://127.0.0.1:8000/api/packs/P2026-002/versions/judge

# 可视化缺项清单页
# http://127.0.0.1:8000/packs/P2026-003/checklist

# 模型接入核验（真实调用 Ollama，返回模型名/耗时/原始回答）
curl -X POST -H "X-Role: specialist" -H "Content-Type: application/json" \
  -d '{"prompt":"用一句话介绍这个项目"}' http://127.0.0.1:8000/api/llm/probe

# 50 票验收脚本
curl -X POST -H "X-Role: specialist" -H "Content-Type: application/json" \
  -d '{"sample_count":50}' http://127.0.0.1:8000/api/acceptance
```

角色通过 `X-Role` 请求头传入：`specialist`（可查可提变更不可确认）、`business_owner`（唯一确认人）、`auditor`（可检索审计日志）、`model`（可查，**不可确认**，硬编码）。未知角色按最小权限全 False 处理。

## 5. 模型接入

- 提供方：本地 Ollama（OpenAI 兼容接口），模型 `qwen3.5:9b`，地址与时间从 `config.yaml` 读取。
- 代码位置：`app/llm.py`；接口 `POST /api/llm/probe`。
- 模型回答**不直接作为结论**：只用于提示与定位，所有业务判断由规则引擎（比对、双条件、权限闸门）给出。
- 2026-12-17 实测：`/api/llm/probe` 返回 HTTP 200，`model=qwen3.5:9b`，耗时 53.01 秒，回答「进出口代理单证一致性核对助手是一款仅提供只读比对与人工确认功能、不涉及审批与放行的单证辅助工具。」；换问法后输出明显变化且会选择诚实拒答（不编造项目资料）。

## 6. 七条数据红线落地

| # | 红线 | 落地方式 |
|---|------|----------|
| 1 | 只读边界 | 仅 `POST /api/import` 单向导入自有库，无任何写回源系统接口，无 DELETE 接口 |
| 2 | 人工队列 | `manual_queue` 表 + `redlines.manual_queue_on_doubt`；存疑项一律 open/paused，只有 `business_owner` 可确认 |
| 3 | 双时间戳 | `versions`/`manual_queue` 同时有 `business_time`（来自样本）与 `system_time`（库生成） |
| 4 | 字段口径 | `config.yaml.field_whitelist` 六项；`missing` 与 `unconfirmed` 分列 |
| 5 | 版本判定 | `is_effective=1` 且 `confirm_state=confirmed` 双条件；`UNIQUE(doc_id, version_no)` 防重；不按文件名猜 |
| 6 | 审计留痕 | `audit_logs` 表全量 detail JSON；查询即审计，先写审计再返回 |
| 7 | 数据性质 | 所有响应 `data.disclaimer` 固定携带演练声明；无物理删除 |

## 7. 已知局限

- 尚未部署公网，只能本地启动访问。
- 模型未接项目知识库/RAG：问项目专属规则（如人工确认闸门细则）时会选择拒答而非引用 `f` 编号，这是安全行为但能力有限。
- 本地 9B 模型单次调用 26—53 秒，偶发 CUDA 初始化失败；模型只作提示与定位，不承担判定。
- SQLite 单写者，演示规模可接受；并发写需后续评估。
- 样本为合成演练数据，客户、票量、成本均为虚构，不代表真实业务。
- 未实现六框架（LangChain/LangGraph/LlamaIndex/CrewAI/Dify/LiteLLM）逐个实践；本系统用标准库直连 OpenAI 兼容接口。
