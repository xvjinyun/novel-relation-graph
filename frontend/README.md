# 前端（展示层）

小说人物关系图谱生成器的前端工程：Vue 3 + Vite + Element Plus，图谱用 AntV G6，曲线用 ECharts。

## 目录

```
frontend/
├─ src/
│  ├─ api/            # 接口封装（axios + 错误归一化 + mock 兜底）
│  ├─ components/     # GraphCanvas（G6）、StatePanel（加载/错误/空态）
│  ├─ utils/          # graph.js 纯函数：节点尺寸、边过滤
│  ├─ views/          # 作品库、图谱、人物详情、章节、情感曲线、问答
│  ├─ mock/           # 演示用静态 JSON（后端不可用时兜底）
│  └─ router/
└─ tests/             # Vitest + @vue/test-utils
```

## 本地启动

```bash
# 1) 后端（另开终端，在仓库根目录）
python -m venv .venv && source .venv/Scripts/activate   # Windows Git Bash
pip install -r backend/requirements.txt
python backend/scripts/seed_demo_data.py --reset         # 生成演示数据（SQLite）
cd backend && uvicorn app.api.main:create_app --factory --reload --port 8000

# 2) 前端
cd frontend
npm install
npm run dev          # http://localhost:5173
```

后端没起来也能演示：

```bash
VITE_USE_MOCK=1 npm run dev    # 全部页面读 src/mock/*.json
```

## 脚本

| 命令 | 说明 |
|---|---|
| `npm run dev` | 开发服务器，`/api` 代理到 `VITE_API_PROXY_TARGET`（默认 127.0.0.1:8000） |
| `npm run build` | 生产构建，CI 使用 |
| `npm test` | Vitest 单元与组件测试 |
| `npm run lint` | ESLint（CI 使用） |

## 页面与 Issue 对照

| 路由 | 页面 | Issue |
|---|---|---|
| `/` | 作品库 | #16 |
| `/works/:workId/graph` | 人物关系图谱 | #16 |
| `/works/:workId/characters/:characterId` | 人物详情（出场曲线 + 关系列表） | #17 |
| `/works/:workId/chapters/:chapterNo` | 章节正文（曲线与证据跳转目标） | #17 / #20 |
| `/works/:workId/sentiment` | 情感曲线 | #20 |
| `/works/:workId/qa` | 智能问答（RAG + 证据溯源） | #19 |

AI 能力（章节摘要 / 人物小传 / 问答）由 `backend/app/api/routes_ai.py`、`routes_qa.py` 提供，
提示词与降级策略见 [`docs/ai-dev-experience.md`](../docs/ai-dev-experience.md)，
演示流程与兜底方案见 [`docs/demo-script.md`](../docs/demo-script.md)。

接口字段以 [`docs/api-contract.md`](../docs/api-contract.md) 为准。
