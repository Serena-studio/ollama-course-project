# ollama-course-project
开源创新思维课程 Ollama 项目

> 选题：**进出口代理单证一致性智能体系统**（只读比对 + 人工确认，不做审批与放行）
> 客户场景：上海外综服国际贸易有限公司 · 合成演练（不代表真实授权、业务执行或客户验收）
> 最近整理：2026-12-03 —— 按课程核查反馈补齐测试报告、PR/Issue 证据、部署说明；**保留全部原有文件**

---

## 一、项目定位

面向进出口代理单证业务链路（客户提供 → 单证检查 → 人工确认 → 委托作业 → 归档）的**定位与提示**工具。核心交付物是「一页缺项清单 + 对应来源位置（定位到原单据字段）」，供人工确认使用。

- **系统做**：字段一致性比对、版本双条件判定、差异来源定位、人工队列分派提醒。
- **系统不做**：审批、放行、覆盖原值、对外结论、自动申报归类或监管判断。
- **数据边界**：只接脱敏只读导出、单向导入自有库、不写回源系统；模型不接触原始客户信息。

## 二、仓库导航（四件套）

| 类别 | 文件 | 说明 |
|------|------|------|
| 📘 README | `README.md` | 本文件，项目总览与索引 |
| 📄 报告 | `docs/技术方案.md`、`docs/技术方案.docx` | 技术方案（含架构、数据模型、接口、分阶段计划） |
| | `进出口代理单证一致性-业务挖掘报告 (1).md` | 业务挖掘报告（完整版，30 KB，建议核查取此版） |
| | `进出口代理单证一致性-现场调研报告.md` | 现场调研分析报告 |
| | `discovery-report (1).md` | 业务发现原始报告（约 60 KB） |
| | `docs/开发指令模板-完善版.md` | 智能体开发指令模板 |
| 🧪 测试 | `测试工具使用报告.md` | 测试工具、对象、步骤、结果与结论 |
| 🚀 部署 | `部署说明.md` | 环境、安装、自测、启动、密钥与已知限制 |
| 💻 代码 | 按 `docs/技术方案.md` 分阶段落地 | 阶段 1 已完成（6/6 用例通过），阶段 2–4 推进中 |
| 🔗 贡献证据 | `PR-Issue截图-证据说明.md` | Issue #2 / PR #3 的编号、链接与截图对应 |

> 注：`进出口代理单证一致性-业务挖掘报告.md`（2.9 KB）为早期草稿，与带 `(1)` 的完整版并存，均保留作过程留痕；核查请以完整版为准。

## 三、过程材料

**业务发现 / 调研**

- `discovery-report (1).md` · `discovery-report.csv` · `discovery-report.json`
- `进出口代理单证一致性-业务挖掘报告 (1).md`（完整版）
- `进出口代理单证一致性-业务挖掘报告.md`（早期草稿）
- `进出口代理单证一致性-现场调研报告.md`

**分析与测算表格**

- `业务发现访谈问题库.html` · `利益相关者资料与分工.html`
- `现状信息请求表.html` · `现状流程图与异常路径.html` · `客户简报.html`
- `Token月成本测算表.xlsx` · `人天估算与单价表.xlsx` · `成本拆解表.xlsx`
- `客户ROI一页纸.xlsx` · `正式报价单与谈判底线清单.xlsx` · `部署方案对比与推荐配置单.xlsx`
- `项目一页纸-已填.csv`

## 四、开源协作证据（PR / Issue）

本仓库的 4 张「屏幕截图 2026-11-26 …」为课程要求的开源贡献证据，对应关系如下（详见 `PR-Issue截图-证据说明.md`）：

| 类型 | 编号 | 标题 | 链接 |
|------|------|------|------|
| Issue | #2 | 开工确认 · 阶段 1：项目骨架 + 配置加载 + 健康检查 | https://github.com/ink-21/Shipping-Issues-and-Delivery-Collaboration/issues/2 |
| PR | #3 | 阶段 1：项目骨架 + config.yaml 加载 + 健康检查接口 | https://github.com/ink-21/Shipping-Issues-and-Delivery-Collaboration/pull/3 |

## 五、技术栈

- Python 3.11+ · FastAPI（`/api`）· SQLite（sqlite3 标准库）· PyYAML · OpenAI 兼容接口 · Jinja2
- 测试：pytest + httpx；一键跑批 `python scripts/run_harness.py`
- 明确不引入：Docker、Celery、MongoDB、Redis、消息队列、云服务 SDK

## 六、快速开始

```bash
python -m pip install -r requirements.txt -i https://pypi.org/simple/
python -m pytest tests/test_stage1.py -v
python -m uvicorn app.main:app --reload --port 8000
```

接口文档：`http://127.0.0.1:8000/docs`　|　密钥：环境变量 `AGENT_LLM_KEY`（禁止写入文件）

## 七、实施进度

| 阶段 | 内容 | 状态 |
|------|------|------|
| 阶段 1 | 项目骨架：config / 五类表 / 统一响应 / 只读导入器 / 3 接口 | ✅ 完成（6/6 用例通过） |
| 阶段 2 | 核心比对：白名单校验、版本双条件、缺项清单 + 来源定位 | ⏳ 待启动 |
| 阶段 3 | 流程红线：人工队列流转、确认接口、过期拦截 | ⏳ 待启动 |
| 阶段 4 | 审计验收：审计检索、50 票验收脚本、Jinja2 清单页 | ⏳ 待启动 |

## 八、声明

本项目为开源创新技术课程合成演练，所有业务事实均标注来源编号（f00–f54），模拟数据均已声明。不代表真实授权、业务执行或客户验收。
## 九、最新进展（2026-12-20 更新）

- 已补传 `agent-system/` 完整可运行源码（config.yaml、requirements.txt、app/、samples/、tests/、scripts/run_harness.py），以该目录为准。
- 模型接入：Ollama `qwen3.5:9b`（OpenAI 兼容接口），真实请求与返回见 `docs/模型调用证据-ollama.json` / `.png`，密钥仅走环境变量 `AGENT_LLM_KEY`。
- 智能体机制：工具调用（只读导入、单证包查询）、人工确认与人工队列、审计留痕（audit_logs）、权限红线（只读与角色控制，禁止审批与放行）、工作流编排（workflow.py）。
- 测试验证：pytest + httpx，`python scripts/run_harness.py`，**14/14 通过**，详见 `docs/测试报告/测试工具使用报告_自测_f25011209_舒彤.docx`。
- 在线部署：https://doc-consistency-agent.app.workbuddy.host/?sharecode=3YZQZ7WOLR
