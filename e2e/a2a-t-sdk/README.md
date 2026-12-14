# a2a-t-sdk 任务模板渲染接口集成测试

> 特性目录：`e2e/a2a-t-sdk/`
> 测试对象：`a2a-t-sdk`（Python A2A SDK for Telecom Scenarios）
> 测试方式：方式 B —— 数据驱动 workflow，直接调用 `A2ATClient` / `A2ATServer` 开放接口，LLM 步骤全部 mock

---

## 1. 目标与范围

**目标**：端到端验证 Task-T 模板渲染链路的接口流程正确性——从用户输入 → slot 提取 → 校验 → 模板渲染 → 返回结果，以及服务端的合规校验与参数填充。

**范围**：
- 客户端：`generate_task_prompt_from_text`、`generate_task_prompt_from_data_with_schema`、`generate_task_prompt`（场景识别式）
- 服务端：`check_task_prompt`、`validate_task_prompt_and_data_filling`

**业务场景**（4 个 Task-T 模板）：
| 场景 | template_uri |
|---|---|
| 能耗优化 | `Task-T/network-layer/ran-energy-saving/v1` |
| 专线投诉 | `Task-T/network-layer/private-line-complaint/v1` |
| IPRAN 业务保障 | `Task-T/network-layer/ipran-service-assurance/v1` |
| 智能备电 | `Task-T/network-layer/ran-intelligent-backup-battery-endurance/v1` |

**范围外**：LLM 生成文本的语义质量（mock 掉，只断言结构/错误码/字段）。

---

## 2. 目录结构

```
e2e/a2a-t-sdk/
├── conftest.py                          # fixtures + workflow 执行器（含断言）
├── mock_llm.py                          # MockLLMClient：替换 LLM，记录每次调用
├── resources/                           # ★ 测试输入数据（单一事实来源，按场景分目录）
│   ├── ran-energy-saving-create/         #   能耗优化（from_text 正常/异常 + from_data + scenario + compliance）
│   ├── private-line-complaint/           #   专线投诉（from_text）
│   ├── ipran-service-assurance/          #   IPRAN 业务保障（from_text）
│   └── ran-intelligent-backup-battery-endurance/  # 智能备电（from_text）
├── test_task_t_from_text_workflow.py    # from_text 端到端 workflow（渲染 → 参数填充）
├── test_task_t_from_data_workflow.py    # from_data 端到端 workflow（渲染 → 参数填充）
├── test_task_prompt_scenario.py         # 场景识别式补充用例
├── test_task_prompt_compliance.py       # 合规校验补充用例
└── sync_testcases.py                    # 从 JSON 生成/校验 16 列用例登记表 CSV
```

---

## 3. 测试数据（单一事实来源）

所有测试输入放在 `resources/<场景>/*.json`，**JSON 是唯一事实来源**：

- 每个 case 声明多步 API 流程（`input`），第 2 步通过 `{"$fromStep":1,"$field":"prompt_text"}` 引用第 1 步渲染出的 `prompt_text`，实现**端到端串联**。
- `expected` 声明每步断言（`result`/`template_uri`/`headings`/`data`/`check_success`/`error_code`）。
- `mock` 声明该 case 使用哪个 LLM 预设（`slot_result` 名字，见 `mock_llm.py` 的 `SLOT_RESULTS`）。

`conftest.case_params()` 加载 JSON 并附加 marker，`run_workflow_case()` 执行多步流程并断言。

**`expected` 字段语义**：
| 字段 | 含义 |
|---|---|
| `result` | `"success"`（断言成功）或 `"error"`（断言抛错） |
| `template_uri` | 断言返回对象 `template_uri` 等于该值 |
| `headings` | 数组，断言 `prompt_text` 含每个标题 |
| `check_extension_uri` | `true` = 检查 extension_uri 非空 |
| `check_success` | `true` = 检查 `success is True` |
| `data` | dict，断言 `data[key] == value` |
| `error_code` | `result=="error"` 时，断言抛错码等于该值 |

## 4. 用例登记表生成工具 `sync_testcases.py`

`docs/plans/26-winter/a2a-t-sdk-testcases.csv`（16 列用例登记表）**不手写**，由 `sync_testcases.py` 从 JSON 自动生成，保证两边随时对齐：

```powershell
cd e2e/a2a-t-sdk
python sync_testcases.py            # 从 JSON 重新生成 CSV
python sync_testcases.py --check    # 校验 CSV 与 JSON 一致（CI 用）
```

**补充用例三步**：① 在 `resources/<场景>/*.json` 加 case → ② `python sync_testcases.py` 重写 CSV → ③ `pytest a2a-t-sdk/` 全绿。

## 5. 执行

```powershell
cd integration-test/e2e

# 全量 8 个用例
& "C:\Users\z30048074\AppData\Local\Programs\Python\Python313\python.exe" -m pytest a2a-t-sdk/

# 按优先级
... -m smoke    # P0
... -m full     # P1

# 单用例
... -m "FIT-a2a-t-sdk-plc-001"
```

**断言失败输出**：用例的某个 step 断言失败时，会抛出带完整上下文的 `AssertionError`（pytest 的 `-tb` 直接显示）：

```
AssertionError: 用例断言失败
  case_id = FIT-a2a-t-sdk-compliance-001
  接口    = generate_task_prompt_from_text
  步骤    = step1
  期望值  = {...expected JSON...}
  实际值  = {...actual JSON...}
  失败断言 = template_uri == ...
```

## 6. 关键注意事项

1. **mock 而非 live**：LLM 步骤由 `MockLLMClient` 返回固定预设，不依赖真实端点；`.env` 仍需 `A2AT_LLM_*` 占位值（构造时校验）。
2. **断言策略**：只断言结构（段落标题、template_uri、错误码、字段非空、填充参数），不断言 LLM 精确文本。
3. **错误码断言**：用 `code_str` 断言稳定机器码（`slot.constraint_violated` 等）。
4. **`expected.result` 只识别 `"error"`**：其余值都走成功分支，拼错（如 `"failed"`）可能静默通过，务必用 `"success"`/`"error"`。
5. **密钥红线**：只提交 `.env.template`，真实 LLM api key 绝不提交。