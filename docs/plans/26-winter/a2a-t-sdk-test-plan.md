# a2a-t-sdk 任务模板渲染接口测试计划

> 版本：v0.3 | 日期：2026-12 | 里程碑：`26-winter`
> 特性目录：`e2e/a2a-t-sdk/`
> 被测模块：`a2a-t-sdk`（Python A2A SDK for Telecom Scenarios）
> 测试方式：方式 B —— 数据驱动 workflow，直接调用 `A2ATClient` / `A2ATServer` 开放接口，LLM 调用步骤全部 mock

---

## 1. 概述

### 1.1 目的

验证 `a2a-t-sdk` 任务模板渲染链路的**端到端接口流程**正确性：从用户输入 → slot 提取 → 校验 → 模板渲染 → 返回结果，以及服务端的合规校验与参数填充。LLM 调用步骤的结果全部 mock，只断言**确定性的接口流程**，不断言模型生成的精确文本。

### 1.2 范围

**范围内**：
- 客户端渲染接口：`generate_task_prompt_from_text`、`generate_task_prompt_from_data_with_schema`、`generate_task_prompt`（场景识别式）
- 服务端校验接口：`check_task_prompt`、`validate_task_prompt_and_data_filling`
- 目标场景：`Task-T/network-layer/ran-energy-saving/v1`（场景识别 code 为 `ran-energy-saving`）

**范围外**：
- LLM 生成文本的语义质量（不确定，mock 掉）
- 各 SDK 仓库内部的单元测试（`a2a-t-sdk-python/tests/` 职责）
- 真实 LLM 端点的连通性/限流行为

---

## 2. 被测对象

| 组件 | 版本/构建 | 接口 |
|------|----------|------|
| a2a-t-sdk（Python） | `1.2.1` | `A2ATClient.generate_task_prompt` / `generate_task_prompt_from_text` / `generate_task_prompt_from_data_with_schema`；`A2ATServer.check_task_prompt` / `validate_task_prompt_and_data_filling` |

---

## 3. 测试目录结构与脚本职责

```
integration-test/e2e/a2a-t-sdk/
├── conftest.py                          # fixtures + workflow 执行器 + review.csv 记录器
├── mock_llm.py                          # MockLLMClient：替换 LLM，记录每次调用 type/input/result
├── resources/ran-energy-saving-create/   # ★ 测试输入数据（数据驱动，一份输入文件）
│   ├── input_case_from_text.json        #   from_text 工作流的用例（正常 + 异常）
│   ├── input_case_from_data.json        #   from_data 工作流的用例
│   ├── input_case_scenario.json         #   场景识别式补充用例
│   └── input_case_compliance.json       #   合规校验补充用例
├── test_task_t_from_text_workflow.py    # from_text 端到端 workflow（渲染 → 参数填充）
├── test_task_t_from_data_workflow.py    # from_data 端到端 workflow（渲染 → 参数填充）
├── test_task_prompt_scenario.py         # 场景识别式补充用例
├── test_task_prompt_compliance.py       # 合规校验补充用例
├── sync_testcases.py                    # 从 JSON 生成/校验 16 列用例登记表 CSV
└── review_inspect.py                    # 审阅 review.csv 的校验工具
```

| 脚本 | 职责 |
|------|------|
| `resources/*.json` | **测试输入数据**（对齐 a2a-t-corpus 的 `input_case` 结构）：每个 case 含 `id/caseDimension/caseDesc/caseCategory/mock/input/expected`，`input` 是多步 API 流程，支持 `{"$fromStep":n,"$field":...}` 引用上一步输出 |
| `conftest.py` | 提供 `client/server/mock_llm/recorder` fixture；`load_cases`/`case_params` 加载数据并附加 marker；`run_workflow_case` 执行多步流程并断言；session 结束时写 `review_<时间戳>.csv` |
| `mock_llm.py` | 实现 `LLMClient.structured`，按 `json_schema.required` 区分四种 LLM 步骤返回预设结果，记录每次调用的 `call_type`/`messages`/`result` |
| `test_*_workflow.py` | 数据驱动的端到端 workflow 测试（渲染 → 参数填充两步串联） |
| `test_task_prompt_{scenario,compliance}.py` | 场景识别式 / 合规校验两个补充接口用例（同样数据驱动） |
| `sync_testcases.py` | 从 `resources/*.json` 生成 / 校验 16 列用例登记表 CSV（见 §4.5），保证 JSON 与 CSV 对齐 |
| `review_inspect.py` | 解析最新 `review_*.csv`，逐用例打印步骤/断言/LLM 中间数据并给 PASS/FAIL |

---

## 4. 测试策略

### 4.1 数据驱动（对齐 a2a-t-corpus）

测试输入不再硬编码在代码里，而是放在 `resources/ran-energy-saving-create/` 下的 JSON 文件，**from_text / from_data 各一份**。每个 case 声明一段多步 API 流程，例如 `from_text`：

```json
{
  "id": "FIT-a2a-t-sdk-from-text-001",
  "caseCategory": "正常",
  "mock": {"slot_result": "DEFAULT_SLOT_RESULT"},
  "input": [
    {"api": "generate_task_prompt_from_text",
     "args": {"text": "...", "template_uri": "..."}},
    {"api": "validate_task_prompt_and_data_filling",
     "args": {"schema": {...}, "template_uri": "...",
              "prompt": {"$fromStep": 1, "$field": "prompt_text"}}}
  ],
  "expected": [
    {"result": "success", "template_uri": "...", "headings": ["## Operation Type", ...]},
    {"result": "success", "data": {"area": "A2ATestRegion"}}
  ]
}
```

`$fromStep` 引用让第 2 步的 `prompt` 自动取第 1 步渲染出的 `prompt_text`，实现**端到端串联**。

### 4.2 Mock 策略

`MockLLMClient` 按 `json_schema.required` 区分**四种** LLM 步骤：

| 调用类型 | 判据（`required` 含） | 预设返回 |
|---------|---------------------|---------|
| `scenario_recognition` | `matched` | `{"matched": true, "scenario_code": "ran-energy-saving", ...}` |
| `slot_extraction` | `slots` | `{"slots": {...}, "slot_errors": [...]}` |
| `content_semantic_validation` | `semantic_verdict` | `{"semantic_verdict": true, "errors": [], "params": {"area": "A2ATestRegion"}}` |
| `slot_semantic_validation` | `passed`（其余） | `{"passed": true, "errors": []}` |

异常 case 通过数据文件里的 `"mock": {"slot_result": "INVALID_SLOT_RESULT"}` 切换预设。mock 只替换「LLM 那一步的返回」，其余确定性逻辑（模板渲染、slot 校验、错误码映射、参数合并）全部真实执行。

### 4.3 断言策略

- 断言**确定性可观察项**：段落标题、`template_uri`、`extension_uri`、稳定错误码 `code_str`、字段非空、成功标志、填充参数。
- 断言声明在数据文件的 `expected` 里（`result`/`template_uri`/`headings`/`data`/`check_success`/`error_code`），由 `run_workflow_case` 逐条执行并记入 `review.csv` 的 `assertions` 列。
- **不断言 LLM 精确文本**（避免 flaky）。

### 4.4 环境变量

mock 测试仍需 `.env` 存在 `A2AT_LLM_*` 占位值（构造时会校验），但不会真正调用 LLM。`.env.template` 已含 `A2AT_LLM_PROVIDER/MODEL/API_KEY/BASE_URL`、`A2AT_LANGUAGE` 占位。

### 4.5 用例登记表生成（`sync_testcases.py`）

`docs/plans/26-winter/a2a-t-sdk-testcases.csv`（16 列用例登记表）**不手写**，由 `sync_testcases.py` 从 `resources/*.json` 生成，保证 JSON 与 CSV 随时对齐：

```powershell
cd e2e/a2a-t-sdk
python sync_testcases.py            # 从 JSON 重新生成 CSV（补充用例后必跑）
python sync_testcases.py --check    # 校验 CSV 与 JSON 一致（CI 用，不一致退出非零）
```

- **可推导列**（Case ID / Case Name / Case Type / Priority / Steps / Expected Result / Automated Test / Notes）从 JSON 的 `id` / `case_name` / `caseCategory` / `priority` / `input` / `expected` 生成。
- **固定列**（Milestone / Module / Component Deps / Requirement Link / Precondition / Automatable / Owner）由脚本常量补齐。

**补充用例三步**：① 在 `resources/*.json` 加 case → ② `python sync_testcases.py` 重写 CSV → ③ `pytest a2a-t-sdk/` 全绿。

---

## 5. 功能环节与数据流（流程图）

图例：`[ ]` 确定性步骤（真实执行），`┌ LLM·mock ┐` mock 替换的 LLM 调用，箭头旁标注数据形态变化。

### 5.0 总框架：数据从哪里来、怎么驱动测试、怎么落盘

```
【数据来源】resources/ran-energy-saving-create/input_case_from_{text|data}.json   ← 一份输入文件，含多个 case
        │
        ▼  conftest.case_params() 加载 JSON + 附加 marker（case_id / 26-winter / P0/P1 / smoke/full）
        │
        ▼  @pytest.mark.parametrize("case", ...) 生成测试用例
        │
        ▼  test_task_t_from_{text|data}_workflow(case, client, server, mock_llm, recorder)
        │
        ▼  conftest.run_workflow_case(case, ...)
        │     遍历 case["input"] 的每个 step：
        │       ├─ 解析 {"$fromStep":n,"$field":...} 引用上一步输出
        │       ├─ 按 api 分发到 client / server 方法
        │       ├─ mock LLM 返回预设 → 记录到 recorder.steps + mock_llm.calls
        │       └─ 断言 case["expected"] → recorder.assertions
        │
        ▼  pytest_sessionfinish → evidence/a2a-t-sdk/review_<时间戳>.csv
        │
        ▼  review_inspect.py 观测
```

### 5.1 from_text workflow（含正常 + 异常两个 case）

```
【数据来源】resources/ran-energy-saving-create/input_case_from_text.json
  case#1 = { id: FIT-a2a-t-sdk-from-text-001, mock: {slot_result: DEFAULT_SLOT_RESULT},
             input: [step1, step2], expected: [exp1, exp2] }
        │
        ▼
STEP 1  generate_task_prompt_from_text(text, template_uri)
  text = "Implement energy-saving in A2ATestRegion region, the time range is from 00:00 to 22:00."
  template_uri = "Task-T/network-layer/ran-energy-saving/v1"
        │
        ▼
  [ 模板加载 ]  ← 非 LLM（SDK prompt_resources/templates/.../ran-energy-saving/v1/en-US/template.md）
        │
        ▼
  ┌ slot 提取 (LLM · mock) ── DEFAULT_SLOT_RESULT ──────────────┐
  │ 输出 slots = {operation_type:Create, task_object:A2ATestRegion, │
  │              task_context:"Energy saving time range...", ...}   │
  │       slot_errors = []                                          │
  └───────────────────────────────────────────────────────────────┘
        │
        ▼
  [ slot 错误映射 + required 校验 ]  ← 非 LLM
        │
        ▼
  [ 模板渲染 ]  ← 非 LLM → prompt_text（分节，2114 chars）
        │
        ▼
  step1 输出 = MetadataContent{template_uri, prompt_text, extension_uri}
  断言 exp1 = {result:success, template_uri, headings:[6 个标题]}
        │
        ▼
STEP 2  validate_task_prompt_and_data_filling(prompt, schema, template_uri)
  prompt = {"$fromStep":1, "$field":"prompt_text"}   → 自动取 step1 渲染出的完整 prompt_text
  schema = {"area": "the coverage area"}
        │
        ▼
  [ URI 扩展名/版本 gate + 长度 gate + 模板加载 ]  ← 非 LLM
        │
        ▼
  ┌ 语义校验+参数提取 (LLM · mock) ── DEFAULT_CONTENT_SEMANTIC_RESULT ──┐
  │ 输出 {semantic_verdict:true, errors:[], params:{area:"A2ATestRegion"}}│
  └────────────────────────────────────────────────────────────────────┘
        │
        ▼
  [ 参数合并 ]  ← 非 LLM → FilledParamData{data:{area:"A2ATestRegion"}, context:null}
  断言 exp2 = {result:success, data:{area:"A2ATestRegion"}}
        │
        ▼
  落盘 review.csv：steps(2 步) + step_trace(2 次 LLM) + assertions

──────────────────────────────────────────────────────────────
case#2 = { id: FIT-a2a-t-sdk-from-text-002, mock: {slot_result: INVALID_SLOT_RESULT},
           input: [step1], expected: [exp1] }          ← 只有 1 步，异常分支
        │
        ▼
STEP 1  generate_task_prompt_from_text(text="...for 3G.", template_uri)
        │
        ▼
  ┌ slot 提取 (LLM · mock) ── INVALID_SLOT_RESULT ──────────────┐
  │ 输出 slot_errors = [{slot_name:"task_context",                │
  │                     code:"slot.constraint_violated",           │
  │                     facts:{slot_label:"Cell RAT", actual:"3G"}}]│
  └───────────────────────────────────────────────────────────────┘
        │
        ▼
  [ slot 错误映射 ]  ← 非 LLM → 抛 PromptGenerationError(code_str="slot.constraint_violated")
  断言 exp1 = {result:error, error_code:"slot.constraint_violated"}
```

### 5.2 from_data workflow

```
【数据来源】resources/ran-energy-saving-create/input_case_from_data.json
  case = { id: FIT-a2a-t-sdk-from-data-001, mock: {slot_result: DEFAULT_SLOT_RESULT},
           input: [step1, step2], expected: [exp1, exp2] }
        │
        ▼
STEP 1  generate_task_prompt_from_data_with_schema(data, schema, template_uri)
  data   = {"region":"A2ATestRegion","rat":"NR"}
  schema = {"region":"geographic area","rat":"cell radio access technology"}
  template_uri = "Task-T/network-layer/ran-energy-saving/v1"
        │
        ▼
  数据变换：data 被 stringify → "{'region': 'A2ATestRegion', 'rat': 'NR'}"
            schema 作为 [data_schema] 段拼进 LLM user message
        │
        ▼
  [ 模板加载 ]  ← 非 LLM
        │
        ▼
  ┌ slot 提取 (LLM · mock) ── DEFAULT_SLOT_RESULT ──┐
  │ 输出 slots = {operation_type:Create, task_object:A2ATestRegion, ...} │
  └──────────────────────────────────────────────────┘
        │
        ▼
  [ slot 错误映射 + required 校验 ]  ← 非 LLM
        │
        ▼
  [ 模板渲染 ]  ← 非 LLM → prompt_text
        │
        ▼
  step1 输出 = MetadataContent{template_uri, prompt_text, extension_uri}
  断言 exp1 = {result:success, template_uri, headings:[## Operation Type], check_extension_uri:true}
        │
        ▼
STEP 2  validate_task_prompt_and_data_filling(prompt=$fromStep:1.prompt_text, schema={area}, template_uri)
  与 from_text 的 step2 完全一致：
    ┌ 语义校验+参数提取 (LLM · mock) → params:{area:"A2ATestRegion"} ┐
    → [ 参数合并 ] → FilledParamData{data:{area:"A2ATestRegion"}}
  断言 exp2 = {result:success, data:{area:"A2ATestRegion"}}
        │
        ▼
  落盘 review.csv：steps(2 步) + step_trace(2 次 LLM) + assertions
```

### 5.3 补充用例（复用同一执行器）

- **scenario**（`input_case_scenario.json`）：`generate_task_prompt(user_input)`，走 `scenario_recognition(LLM·mock→ran-energy-saving) → slot 提取 → 渲染`，断言 `success` + `## Operation Type`。
- **compliance**（`input_case_compliance.json`）：`渲染 → check_task_prompt`，服务端再走 `scenario 识别 → slot 提取 → slot 确定性校验 → 语义校验(LLM·mock)`，断言 `success==True`。

> 核心记忆：真正「变」数据的只有 mock LLM 那几步（text/data → slots → scenario_code → params），其余 `[ ]` 都是确定性校验/映射/模板填空；端到端串联靠第 2 步的 `prompt` 通过 `$fromStep` 引用第 1 步渲染出的 `prompt_text`。

---

## 6. 用例设计

| Case ID | 数据文件 | 流程 | 优先级 | 断言要点 |
|---------|---------|------|--------|---------|
| FIT-a2a-t-sdk-from-text-001 | `input_case_from_text.json` | from_text 渲染 → 参数填充 | P0 | step1 六段标题 + template_uri；step2 `data.area==A2ATestRegion` |
| FIT-a2a-t-sdk-from-text-002 | `input_case_from_text.json` | from_text 渲染（3G 违规） | P0 | step1 抛 `slot.constraint_violated` |
| FIT-a2a-t-sdk-from-data-001 | `input_case_from_data.json` | from_data 渲染 → 参数填充 | P1 | step1 标题 + extension_uri 非空；step2 `data.area==A2ATestRegion` |
| FIT-a2a-t-sdk-scenario-001 | `input_case_scenario.json` | 场景识别式渲染 | P1 | step1 success + `## Operation Type` |
| FIT-a2a-t-sdk-compliance-001 | `input_case_compliance.json` | 渲染 → 合规校验 | P1 | step1 template_uri；step2 success |

> 原 `filling-001`（独立参数填充用例）已并入 from-text-001 / from-data-001 的「渲染 → 参数填充」workflow 第 2 步，实现端到端串联。

---

## 7. 测试流程

### 7.1 准备（一次性）

```powershell
# 1. a2a-t-sdk 已 editable 安装（v1.2.1）
# 2. 环境变量文件（mock 模式只需 A2AT_LLM_* 占位值）：integration-test/e2e/.env
```

### 7.2 执行

```powershell
cd integration-test\e2e

# 全量执行 5 个用例（推荐）
& "C:\...\python.exe" -m pytest a2a-t-sdk/

# 按优先级
& "C:\...\python.exe" -m pytest a2a-t-sdk/ -m smoke     # P0（from-text 2 个）
& "C:\...\python.exe" -m pytest a2a-t-sdk/ -m full      # P1（from-data / scenario / compliance）

# 单用例（按用例 ID）
& "C:\...\python.exe" -m pytest a2a-t-sdk/ -m "FIT-a2a-t-sdk-from-text-001"
```

### 7.3 审视结果

1. **控制台末尾**：`5 passed in ...s`（无 failure/skip）。
2. **过程数据文件**：`evidence\a2a-t-sdk\review_<时间戳>.csv`（见 §8）。
3. **自动校验**：`& "C:\...\python.exe" review_inspect.py`

---

## 8. 过程数据 review.csv

### 8.1 字段（11 列）

| 列 | 含义 |
|----|------|
| `case_id` / `case_name` | 用例 ID / 测试函数名 |
| `case_desc` / `case_category` | 用例描述 / 分类（正常/异常/边界，来自数据文件） |
| `result` | `success` / `failure` / `skipped` |
| `duration_ms` | 用例耗时 |
| `steps` | 每个 API 步骤的 `{step, api, inputs, output}` JSON 数组（端到端每一步的请求/响应） |
| `assertions` | 每条断言的 `{desc, passed}` 数组 |
| `llm_call_count` / `llm_calls` | LLM 调用次数 / 调用类型序列 |
| `step_trace` | 每次 LLM 调用的 `{step, type, input, schema_required, result}` |

### 8.2 阅读与校验

按行看一个 case：`result` → `case_desc` → `steps`（每步 `api` + `in`/`out`，可见第 2 步的 `prompt` 就是第 1 步渲染出的 `prompt_text`）→ `llm_calls`（环节顺序）→ `step_trace`（每步 LLM 中间数据）→ `assertions`（逐条 `desc`+`passed`）。

数据校验三查：
1. 每个 `result == success`
2. `assertions` 中所有 `passed == true`
3. `llm_calls` 与接口流程吻合（from-text/from-data = `slot_extraction;content_semantic_validation`；scenario = `scenario_recognition;slot_extraction`；compliance = 含 `slot_semantic_validation`）

---

## 9. 风险

| 风险 | 缓解 |
|------|------|
| mock 的 slot 结果与真实 LLM 输出差异 | 只断言接口流程（结构/错误码/中间产物结构），不依赖具体文本 |
| `.env` 缺 `A2AT_LLM_*` 导致构造失败 | fixture 捕获异常并 `pytest.skip`，提示填占位值 |
| review.csv 长文本过大 | `steps` 里的大段 `prompt_text` 已用 `preview_text` 截断，LLM 中间数据保留结构化 JSON（slots/scenario_code/params） |
