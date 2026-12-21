# CI 流水线与测试门禁（#15）

> 证据采集时间：2026-12-21（Asia/Shanghai）。流水线定义：`.github/workflows/ci.yml`。

## 1. 触发与权限

- `push`：任意分支推送即触发，不再限制为 `main`；普通 feature 分支即使尚未创建 PR 也会运行。
- `pull_request`：不限定目标分支，支持以 feature 分支为基的堆叠评审。
- `workflow_dispatch`：支持在 Actions 页面手动重跑。
- 工作流权限仅 `contents: read`；三个 job 各自 `timeout-minutes: 5`，超时不会无限挂起。

## 2. 三个并行 Job

| Job 显示名 | 实际执行的检查 |
|---|---|
| `仓库治理检查` | 治理文件齐备、README 内容、工作流/模板 YAML、禁止 `.env` 与疑似密钥、Issue/PR 模板 |
| `后端测试与构建` | Python 3.11 → `pip install -r requirements.txt` 及测试工具 → `ruff check app tests migrations scripts` → `pytest --cov=app --cov-report=term --cov-report=xml` → `python scripts/check_coverage.py coverage.xml --minimum 40` |
| `前端检查与构建` | Node 20 → `npm ci` → `npm run lint` → `npm run test` → `npm run build` |

旧版在缺少骨架或测试时用 `if` / `--if-present` 静默跳过；现在前后端已稳定入库，#15 移除了这些短路，
任何一步失败、测试被删除或脚本缺失都会使 job 失败，不再出现“测试没跑却绿灯”。

### 本地等价复现

```bash
cd backend
python -m pip install -r requirements.txt
python -m pip install ruff pytest pytest-cov
ruff check app tests migrations scripts
pytest --cov=app --cov-report=term --cov-report=xml
python scripts/check_coverage.py coverage.xml --minimum 40

cd ../frontend
npm ci
npm run lint && npm run test && npm run build
```

覆盖率脚本使用标准库读取 Cobertura XML 根节点 `line-rate`：达到阈值返回 0；低于阈值打印实际百分比并返回 1；
报告缺失或格式非法返回 2。`tests/test_check_coverage.py` 覆盖恰好 40%、略低于 40%、非法报告等边界。

## 3. Ruleset 必选检查

`main` 当前 Ruleset：`main`（id `27016742`，Repository 级，Active），包含禁删除、禁强推、
PR 至少 1 人 Approve、Required status checks。

**截至证据采集时，Ruleset 的必选检查仍只有 `仓库治理检查`。** 需要在 GitHub 仓库 Settings → Rules →
`main` 的 Required status checks 中补入以下两个已完成运行的 Job 显示名（保留治理检查）：

1. `仓库治理检查`
2. `后端测试与构建`
3. `前端检查与构建`

该设置只对仓库管理员开放；普通协作者无法修改。完成前，后端或前端的红灯会在 PR 页面显示失败，
但不会被 Ruleset 作为阻止合并的必选状态。不要勾选旧版“骨架未建立（本轮跳过）”步骤；新版已移除自适应跳过。

## 4. 绿灯证据（新工作流）

运行：[Actions #58 / run 50662530882](https://github.com/xvjinyun/novel-relation-graph/actions/runs/50662530882)

- 事件：`push`；分支：`feature/15-ci-gates`；**当时未创建 PR**；提交 `664ed32`。
- 结果：总体 **success**，用时约 **68 秒**，远低于 5 分钟。
- `仓库治理检查` success 7s；`后端测试与构建` success 61s；`前端检查与构建` success 47s。
- 后端日志确认逐步执行：安装依赖、全范围 Lint、pytest、覆盖率门禁（本地同版本全量 **246 passed**，
  行覆盖率 **95.23%**，门禁实际输出 `line coverage: 95.23% (required >= 40.00%)` 并 `coverage gate passed`）。

## 5. 红灯证据（一次性探针分支，均未合并且已删除）

| 验证目标 | 工作流运行 | 结果与日志事实 |
|---|---|---|
| 故意失败测试 | [push #59 / run 50662850070](https://github.com/xvjinyun/novel-relation-graph/actions/runs/50662850070) | 总体 **failure**，79s；后端 **failure**，失败步骤为“后端单元与集成测试（生成覆盖率）”；治理与前端 success |
| 失败测试出现在 PR | [PR #60 / run 50662872153](https://github.com/xvjinyun/novel-relation-graph/actions/runs/50662872153) | 临时 Draft [PR #44](https://github.com/xvjinyun/novel-relation-graph/pull/44) 上总体 **failure**，65s；后端运行 58s 后 **failure**；PR 已关闭、`merged=false`，探针分支已删除 |
| Lint 错误 | [push #61 / run 50663130050](https://github.com/xvjinyun/novel-relation-graph/actions/runs/50663130050) | 总体 **failure**，51s；后端 **failure**，精准失败在“Lint（app / tests / migrations / scripts）”步骤，未进入测试；日志明确输出 `app/ci_lint_probe.py:3:8: F401` 与 `Found 1 error.` |
| 覆盖率低于 40% | [push #62 / run 50663635760](https://github.com/xvjinyun/novel-relation-graph/actions/runs/50663635760) | 总体 **failure**，71s；后端 Lint success、全量测试步骤 success、仅“覆盖率门禁” **failure**；日志显示实际 `TOTAL 23 20 13%`、`line coverage: 13.04% (required >= 40.00%)` 与 `覆盖率 13.04% 低于要求的 40.00%` |

说明：

- 失败测试探针故意加入 `assert 2 + 2 == 5`；仅用于验证红灯，不存在于正式分支。
- Lint 探针故意在 `backend/app/ci_lint_probe.py` 留下未使用导入 `os`；ruff 返回码 1 并指出文件、行列。
- 覆盖率探针是临时分支上用隔离的 `.coveragerc` 仅计量一个小模块，让完整测试套件通过但真实覆盖率为 13.04%；
  这验证的是门禁的阈值比较与失败传播，不代表正式分支的覆盖率（正式分支为 95.23%）。
- 以上运行由普通分支 `push` 触发，证明任意分支推送均能触发；探针分支、文件与 Draft PR 均已清理，
  但 GitHub Actions 历史运行保留可追溯。

## 6. 当前结论与待管理员动作

- [x] 任意分支 `push`、任意目标 PR、手动触发均可运行；分支推送实测约 68 秒给出结果。
- [x] 全绿时三个 job 均 success。
- [x] 失败测试使后端 job 红，PR 页面可见失败状态检查。
- [x] 覆盖率低于 40% 时门禁失败并输出实际百分比。
- [x] Lint 错误时后端 job 失败并指出文件与行号。
- [x] 工作流、覆盖率脚本与证据已入库可追溯。
- [ ] **管理员**把 `后端测试与构建`、`前端检查与构建` 加入 Ruleset Required status checks；完成后，
  红/绿状态才会作为强制合并门禁，而不是仅在 PR 页面提示。
