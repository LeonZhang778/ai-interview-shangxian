# 智面评测数据集（数据集卡）

- **数据集版本：** `0.1.2-synthetic`（全部为程序生成合成语料。变更史：0.1.1 fallback 期望对齐三级容错 + SSE 变体去重；0.1.2 恢复语义对齐探针基线（带输入重进=整图重跑，安全靠幂等重放）+ 幂等请求序列补按键/回答）
- **标签版本：** `0.1.0`
- **构建工具：** `scripts/dataset_gen_synthetic.py@0.1.0`（固定随机种子 `20261105`）
- **上游规范：** `evaluation/DATASET_CONSTRUCTION.md`（下称「主规范」），本数据集是其落地产物
- **适用范围：** 简历解析与评估、面试流程编排与中断恢复、模型降级与幂等、长任务异步与 SSE、工程回归索引的**评测链路验证、边界覆盖与压力覆盖**

## 1. 来源与许可

| 来源类型 | 说明 | 许可依据 | 可否进 Git |
| --- | --- | --- | --- |
| `programmatic_generator` | 由 `dataset_gen_synthetic.py` 程序生成，虚构占位内容 | 项目自有，无第三方版权（`license_ref=project_internal_synthetic`） | 可 |
| `licensed_public`（占位） | 未来经授权的公开许可真实样本 | 逐份记录 `license_ref`（授权记录编号） | 仅脱敏标签与 manifest，原件进受控存储 |
| `user_supplied`（占位） | 用户提供的授权真实样本 | 逐份留存授权凭据引用 | 同上 |

**红线（主规范 §2.1）：** 公开可访问 ≠ 可复制用于评测。不得抓取无授权的个人简历、面试记录或线上日志。原始授权原件不进 Git、不进评测日志、不进截图。

## 2. 真实 / 合成分开原则

- 本版本**全部** `synthetic=true`，`source_type=programmatic_generator`，**未经领域人员编写与审核**（主规范 §5.1 要求真实会话或「领域人员编写 + 另一人审核」的合成会话；程序生成语料属第三类）。
- 用途限定：**链路验证、异常/边界/压力覆盖、标注手册试标**。不得冒充线上用户样本，不得并入真实样本分母，不得据此填报简历质量指标。
- 未来真实授权样本入库后，评测报告必须**分开列出**：真实授权样本 / 合成样本 / mock 测试 / 真实模型调用 / 真实线上指标（主规范 §9）。

## 3. 脱敏规则

入库（Git）内容必须满足：

1. 无真实姓名、电话、邮箱、地址、证件号、照片、公司内部标识、token、密钥、可定位个人的链接。
2. 需要抽取的字段（姓名等）使用**一致的虚构占位值**，并在标签中保留替换后的真值，例如 `示例姓名-0001`、`某理工大学`、`示例科技有限公司`。
3. 校验器（`scripts/dataset_validate.py`）内置启发式扫描：手机号 / 邮箱 / 身份证号 / 长 token 串，命中即报违规并阻断验收。`*_sha256` 哈希字段不参与扫描。
4. 原始授权真实数据放受控本地存储；Git 只提交无敏感内容的样例、manifest、标签 schema 与构建说明。

## 4. 切分规则

- **group split：** 同一候选人、同一简历模板族或同一对话改写版本（`group_id`）只能进入一个 split，防泄漏。切分按 group 序号确定性轮转（60/20/20 三档循环），保证各 split 有覆盖，可复现。
- **split 取值：** `trial`（试标校准，**永不进锁定测试集**）/ `dev`（开发）/ `val`（验证）/ `test`（锁定测试，只用于最终报告）。
- 随机种子固定 `20261105`，记录于 `manifest.json`。
- 锁定测试集读取须记录原因与代码版本（主规范 §4.4）。

## 5. 目录结构

```text
evaluation/datasets/
  README.md                  # 本文件（数据集卡）
  labeling_guide.md          # 标注手册（字段定义 + 0–4 匹配 rubric + 复核流程）
  manifest.json              # 版本、总量、分组数量、哈希、构建工具版本（validate 产出）
  schemas/dataset_schemas.json  # 各类 JSONL 的迷你 schema（validate 消费）
  resume_parse/
    manifest.csv             # 文件级元数据（不含个人身份信息）
    gold.jsonl               # 结构化字段真值
    assessment_pairs.jsonl   # 简历-岗位匹配评估标签
    samples/                 # 合成简历样例文件（txt/md；pdf/docx 为缺口）
  interview_workflow/
    sessions.jsonl           # 多轮会话回放样本
    interruption_cases.jsonl # 中断/恢复场景（含边界场景）
  model_fallback_idempotency/
    fallback_cases.jsonl     # 模型故障降级场景
    duplicate_cases.jsonl    # 幂等重复请求场景
  async_sse/
    workload_manifest.jsonl  # 脱敏任务负载
    expected_events.jsonl    # SSE 事件序列期望
  engineering_checks/
    regression_manifest.jsonl  # 回归索引（指向上述样本 ID）
  reports/                   # 每次评测/校验输出归档
```

## 6. 分层配额：目标 vs 本版本实际

主规范规模为**建设目标**，下表如实记录 v0.1 实际产出（缺口不得用近重复模板凑数，见主规范 §8）：

| 数据集 | 主规范基础目标 | v0.1 实际 | 缺口说明 |
| --- | --- | --- | --- |
| 简历（四格式） | 600 份（每格式 ≥150） | 70 份（txt/md 两格式） | pdf/docx 生成依赖未装（不引入新库）；真实授权样本待来源 |
| 简历评估配对 | 300 组 | 24 组 | 后续随真实简历扩充 |
| 面试会话 | 300 个（≥1,500 轮） | 48 个（约 300 轮） | 程序合成未经领域审核 |
| 中断/恢复组合 | 160 + 30 边界 | 40 组合 + 32 边界 | 组合格点为 4 节点 × 5 故障 × 2 上下文 |
| 模型降级场景 | 300 | 45 | 9 故障×主备切换 + 3 故障×4 探针（Level 2/3）+ 24 deferred |
| 幂等唯一业务键 | 200 键 / 1,000 次请求 | 42 键（36 正例 + 6 负例） | 并发集成验证待测试库联调 |
| 负载 payload | 300 | 36 | 长度分桶为合成分布，**非真实日志分位** |
| SSE 事件场景 | 100 | 32 | 8 场景 × 4 去重变体（chunk 数/错误码/行为各异） |
| 简历样例（trial 试标） | 30–50 | 40 | ✅ 满足试标要求 |

## 7. 使用方法

```bash
cd ai-interview-backend
# 生成合成语料（幂等：重复执行覆盖重建，种子固定）
.venv/Scripts/python.exe scripts/dataset_gen_synthetic.py
# 校验 + 生成 manifest.json + 输出质量报告到 reports/
.venv/Scripts/python.exe scripts/dataset_validate.py
# 回放评测（直调生产代码 stub 模型层）+ 输出 reports/eval-replay-*.{json,md}
.venv/Scripts/python.exe scripts/dataset_replay.py --report
# 可靠性回放（恢复率 + 幂等并发；需测试容器，见下）
.venv/Scripts/python.exe scripts/dataset_reliability_replay.py --report
# 回放也作为 CI/本地 pytest 门禁（evaluation 标记）
.venv/Scripts/python.exe -m pytest tests -m evaluation -q
```

### 可靠性回放前置（测试容器）

```bash
docker start ai-eval-redis ai-eval-pg   # redis-stack-server @6391（AsyncRedisSaver 需 RediSearch）+ postgres:16 @5434
POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=5434 POSTGRES_USER=eval POSTGRES_PASSWORD=eval POSTGRES_DB=ai_eval \
  .venv/Scripts/python.exe -m alembic upgrade head
```

**实测口径提醒（2026-11-05 回放）：** 恢复 = 带输入同 thread_id **整图重跑**（非断点续跑），
安全由幂等重放 + `uq_interview_message_question` 保证；恢复率口径 = 满足全部终态断言的恢复案例数 /
实际执行的恢复案例数。报告 `eval-reliability-20261105T092137Z.json` 至 `eval-reliability-20261105T102324Z.json`
曾观察到并发重复提交重复调用模型；在同题 Redis 锁及拿锁后复核加入后，最新回放
`eval-reliability-20261105T162403Z.json` 的 42 个幂等场景中模型去重 gap 为 0，唯一记录违规为 0。
这次回放已把模型调用次数与唯一记录数都纳入硬断言。结果仅代表该数据集、stub 模型和测试环境，
不代表生产统计。报告同时记录 Git HEAD 和源码/数据工作区 SHA-256，可识别本次未提交改动。

### pytest 四类标签（主规范 §8）

`pytest.ini` 注册 `unit / integration / evaluation / load`；既有测试由 `tests/conftest.py` 按文件映射
自动打标，评测测试自带 `pytestmark`。按标签跑：`pytest -m unit` / `-m integration` / `-m evaluation`；
`load` 为压测预留槽位（当前 0 例）。

### 压测结果与工具（2026-11-06）

使用独立 k6 二进制（不进入 Python requirements），逐迭代登录并执行「开始面试 → SSE 提交 → 删除面试」链路；mock LLM、测试 PostgreSQL/Redis、单 uvicorn worker，每个档位 60 秒 × 3 轮。最新报告：`reports/eval-load-20261105T173635Z.{json,md}`。

- 5 QPS：三轮均达到目标，无 dropped iteration，提交 P95 中位数 78ms。
- 10 QPS：三轮均达到目标，无 dropped iteration，提交 P95 中位数 175ms。
- 20 QPS：未达到目标，实际约 11.4–11.6 次迭代/秒，每轮 dropped 502–515 次，提交 P95 约 11.1–11.6s。

以上为本机短时 mock 冒烟结果，不构成生产容量或真实模型延迟结论。规范要求的每档 15 分钟 × 3 轮尚未执行；不得据此宣称支持 20 QPS。真实模型小样本延迟需单独报告供应商、模型版本和时间窗口。

最新正式报告 `eval-load-20261105T173635Z.md` 的 k6 summary 未包含 `p(99)`，因此 P99 显示为「—」。`scripts/k6_smoke.js` 已启用后续 P99 导出；需在新一轮正式档位测量中确认后再补该指标。

既有 `interview_eval_cases.json`、`benchmark_thresholds.json`、`thresholds.json` 与四个评测脚本**保持不变**，本数据集是扩展评测，不替换旧回归集。

## 8. 已知偏差与限制

- 程序合成语料按模板组合生成，**未经领域人员编写/审核**；只可验证链路与边界，不代表真实回答/简历分布。
- 简历样例仅 txt/md 两种文件格式；pdf（含扫描件）与 docx 为显式缺口，扫描件覆盖率为 0。
- 负载长度分桶为合成值，未按真实流量 P50/P90/P99 校准（无线上日志授权）。
- 恢复率、准确率、P95、QPS 等指标**一律不由本数据集直接产生**；必须实际跑评测后填入报告，禁止预填（主规范 §10）。
