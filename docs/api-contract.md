# 前后端接口契约（展示层与 AI 层）

> 版本：v1.3（2026-12，#14 增补全文检索接口、索引同步与降级语义）
> 维护人：张顺凯（展示与 AI 层，Issue #16—#20）
> 相关方：#13（杨凯杰，图谱数据查询与缓存接口）、#14（杨凯杰，Elasticsearch 全文检索）

本文件是 `frontend/` 与 `backend/` 之间的**唯一约定**。字段名一经约定不得随意更名；
如需变更，必须同时修改本文件、前端 `src/api/` 与后端实现的响应模型，并在 PR 描述中注明。

作品、章节、图谱与人物接口已分别由 `routes_works.py`、`routes_chapters.py`、`routes_graph.py`
正式实现；仅情感曲线暂由 `backend/app/api/readonly.py` 提供最小只读实现，后续替换时前端无需改动。

## 0. 通用约定

- 前缀：所有接口以 `/api` 开头，JSON 编码，UTF-8。
- 时间与数值：情感值 `score` 为 `[-1, 1]` 浮点；权重 `weight` 为非负整数。
- 命名：响应字段一律 `snake_case`（与数据库列名一致），前端在视图层再做驼峰映射。
- 错误体（`HTTPException`）：

```json
{ "detail": { "code": "WORK_NOT_FOUND", "message": "作品 99 不存在" } }
```

| HTTP | code | 场景 |
|---|---|---|
| 400 | `INVALID_ARGUMENT` | 参数缺失 / 超长 / 格式非法 |
| 404 | `WORK_NOT_FOUND`、`CHARACTER_NOT_FOUND`、`CHAPTER_NOT_FOUND` | 资源不存在 |
| 409 | `WORK_ALREADY_EXISTS` | 创建作品时 `source_url` 已存在 |
| 503 | `LLM_NOT_CONFIGURED`、`LLM_UNAVAILABLE` | 大模型未配置或不可用 |

前端 `src/api/client.js` 会把上述结构归一化为 `ApiError{ message, status, code }`。
请求体、路径或查询参数未通过模型校验时，服务端统一返回 **400**（不再是 FastAPI 默认的
422），错误体仍为上述 `{ "detail": { "code": "INVALID_ARGUMENT", "message": "..." } }`，
`message` 会指明出错的字段。

## 1. 作品列表

`GET /api/works?offset=0&limit=20`

`offset` 默认 0；`limit` 可选、范围 1–200，**缺省返回全部**，因此前端无参调用行为不变。
响应体始终是作品数组（不是 `{items,total}`）；分页时总条数通过响应头 `X-Total-Count` 返回。

```json
[
  {
    "id": 1,
    "title": "红楼梦（演示节选）",
    "author": "曹雪芹",
    "chapter_count": 6,
    "character_count": 8,
    "relation_count": 11,
    "sentiment_ready": true
  }
]
```

### 1.1 创建作品并提交采集任务

`POST /api/works`

请求体：

```json
{ "title": "红楼梦", "source_url": "https://example.org/public-domain/hongloumeng", "author": "曹雪芹" }
```

`title`、`source_url` 必填，`author` 可选；首尾空白会被去除。`title` 去除空白后不能为空且不超过
255 字符；`source_url` 去除空白后必须是带主机名的 `http/https` URL，且不超过 512 字符。

成功返回 **202 Accepted**：

```json
{ "task_id": "7f3c2a1e-5c0d-4b97-9d3c-0fcfa65cd7bc", "work_id": 7, "status": "queued" }
```

- 作品记录在入队前创建，因此随后 `GET /api/works` 能立即看到该作品。
- `task_id` 对应 `app.state.task_queue` 中真实入队的采集任务，状态初始为 `queued`。
- `title` 为空、`source_url` 非法或其它参数校验失败返回 400 `INVALID_ARGUMENT`。
- 相同 `source_url` 已存在时返回 409 `WORK_ALREADY_EXISTS`，不会产生第二个作品或任务。
- 当前队列为单进程内存实现，满足接口受理与入队语义；进程重启会丢失尚未消费的任务，
  后续接入持久化队列/消费者时保持本接口字段不变。

### 1.2 作品详情

`GET /api/works/{work_id}`

```json
{
  "id": 1,
  "title": "红楼梦（演示节选）",
  "author": "曹雪芹",
  "chapter_count": 6,
  "character_count": 8,
  "relation_count": 11,
  "sentiment_ready": true,
  "source_url": "https://example.org/public-domain/hongloumeng-demo",
  "license_note": "公有领域文本，仅用于课程演示"
}
```

`source_url`、`license_note`、`author` 可为 `null`；作品不存在返回 404 `WORK_NOT_FOUND`。

### 1.3 章节列表

`GET /api/works/{work_id}/chapters?offset=0&limit=50`

`limit` 默认 50、范围 1–200；`offset` 默认 0。章节按 `chapter_no` 升序返回摘要，不携带大段正文。

```json
{
  "items": [{ "id": 10, "chapter_no": 1, "title": "第一回 甄士隐梦幻识通灵", "content_length": 68 }],
  "total": 6,
  "limit": 50,
  "offset": 0
}
```

- `content_length` 为正文 Unicode 字符数（空正文为 0）；完整正文用章节详情接口获取。
- 作品不存在返回 404 `WORK_NOT_FOUND`；非法分页参数返回 400 `INVALID_ARGUMENT`。

## 2. 人物关系图谱（#16）

`GET /api/works/{work_id}/graph?min_weight=0&limit=200`

```json
{
  "work_id": 1,
  "nodes": [{ "id": 1, "name": "贾宝玉", "mention_count": 42, "alias_list": ["宝玉"] }],
  "edges": [{ "source": 1, "target": 2, "weight": 28, "normalized_weight": 1.0 }],
  "truncated": false
}
```

- `limit` 默认取服务端 `GRAPH_NODE_LIMIT`（200）；节点按 `mention_count` 降序截断，
  截断时 `truncated=true`，且 `edges` 只包含两端仍在 `nodes` 内的边。
- `nodes` 先按 `mention_count` 降序、同频按 `id` 升序；`edges` 按 `weight` 降序、同权按 `id` 升序。
- 首次请求读取该作品的全部人物与关系，组成与查询参数无关的完整快照，按 `work_id` 写入
  `app.state.graph_cache`；同一作品的后续请求（即使 `limit`/`min_weight` 不同）直接命中快照再切片，
  不再查询人物/关系表。缓存为线程安全的内存 LRU + TTL：默认 300 秒、最多 128 个作品。
- 缓存命中/未命中/失效次数可从 `app.state.graph_cache.stats` 观察。查询不存在的作品直接返回 404，
  不会写入缓存。
- 分析结果通过 `repository.save_character_counts`、`save_aliases` 或 `replace_relations`
  写回并 flush 成功后，会使该 `work_id` 的缓存立即失效；下一次请求重建并返回新数据。清空关系
  （`replace_relations(..., [])`）同样失效。仅修改情感值不影响图谱缓存。
- 当前缓存是单进程内存实现；多 worker 部署若共享同一数据库，需要替换为共享缓存或失效广播，
  这不改变本接口字段与语义。
- **前端不做 `min_weight` 二次请求**：权重滑块在本地过滤可见性（`filterEdgesByWeight`），
  因此 `min_weight` 参数保留但前端默认不传，避免拖动滑块造成重复请求与页面闪烁。

### 2.1 人物列表

`GET /api/works/{work_id}/characters`

返回该作品全部人物，按 `mention_count` 降序、同频按 `id` 升序；字段与图谱节点一致：

```json
[
  { "id": 1, "name": "贾宝玉", "alias_list": ["宝玉"], "mention_count": 42 },
  { "id": 2, "name": "林黛玉", "alias_list": ["黛玉", "林妹妹"], "mention_count": 38 }
]
```

作品不存在返回 404 `WORK_NOT_FOUND`。该列表为轻量查询，不占用图谱缓存。

## 3. 人物详情（#17）

`GET /api/works/{work_id}/characters/{character_id}`

```json
{
  "id": 2,
  "work_id": 1,
  "name": "林黛玉",
  "alias_list": ["黛玉", "林妹妹"],
  "mention_count": 38,
  "relations": [
    { "character_id": 1, "name": "贾宝玉", "weight": 28, "normalized_weight": 1.0 }
  ],
  "appearance": [{ "chapter_no": 3, "chapter_title": "第三回 林黛玉初进荣国府", "count": 4 }],
  "total_chapters": 6
}
```

- `relations` 必须按 `weight` 降序（同权重按 `character_id` 升序）。
- `appearance` 只返回出现次数 > 0 的章节；`total_chapters` 用于校验横轴长度。
- 正式实现位于 `routes_graph.py`：作品不存在返回 404 `WORK_NOT_FOUND`；人物不存在或不属于该作品
  返回 404 `CHARACTER_NOT_FOUND`。别名出现次数沿用最长名称优先匹配，避免同一处重复计数。

## 4. 章节正文（#17 / #20 跳转目标）

`GET /api/works/{work_id}/chapters/{chapter_no}`

```json
{
  "work_id": 1,
  "chapter_no": 3,
  "title": "第三回 林黛玉初进荣国府",
  "content": "黛玉入荣国府……",
  "sentiment": { "score": 0.32, "status": "ok" },
  "total_chapters": 6
}
```

- `sentiment` 可能为 `null`（尚未计算）。
- `total_chapters` 为全书章节总数：前端据此判断「下一章」是否可点，
  避免在末章继续跳转落到 404。该字段缺省为 `0`，此时前端一律禁用「下一章」。

## 5. 情感曲线（#20）

`GET /api/works/{work_id}/sentiment`

```json
{
  "work_id": 1,
  "total_chapters": 6,
  "pending": false,
  "points": [{ "chapter_no": 1, "title": "第一回", "score": 0.18, "status": "ok" }]
}
```

- `points` 长度必须等于 `total_chapters`，按 `chapter_no` 升序。
- 任一章节无情感记录时 `pending=true`，对应点 `status="pending"`、`score=0`；
  前端据此展示「情感计算进行中」而不是报错。

## 6. 章节摘要（#18）

`POST /api/works/{work_id}/chapters/{chapter_no}/summary`

请求体（可省略，省略等价于 `refresh=false`）：

```json
{ "refresh": false }
```

响应：

```json
{
  "work_id": 1,
  "chapter_no": 3,
  "summary": "黛玉初入荣国府……",
  "cached": false,
  "model": "demo-model",
  "prompt_version": "v1"
}
```

- 同一章节重复调用返回 `cached=true`，**不产生新的模型调用**；`refresh=true` 强制重算。
- `LLM_API_KEY` 等未配置时返回 503 `LLM_NOT_CONFIGURED`，`message` 中列出缺失变量名。

## 7. 人物小传（#18）

`GET /api/works/{work_id}/characters/{character_id}/bio?refresh=false`

```json
{
  "work_id": 1,
  "character_id": 1,
  "name": "贾宝玉",
  "bio": "贾宝玉是荣国府的公子……",
  "cached": false,
  "model": "demo-model",
  "prompt_version": "v1"
}
```

## 8. RAG 问答（#19）

`POST /api/works/{work_id}/qa`

```json
{ "question": "宝玉与黛玉初次相见在第几回？", "top_k": 4 }
```

```json
{
  "work_id": 1,
  "question": "……",
  "answer": "……[E1]",
  "found": true,
  "source": "db",
  "degraded": false,
  "cached": false,
  "citations": [1],
  "evidence": [
    { "chapter_no": 3, "chapter_title": "第三回 林黛玉初进荣国府", "snippet": "……", "score": 3 }
  ],
  "model": "……"
}
```

- `question` 为空或超过 300 字返回 400 `INVALID_ARGUMENT`。
- 检索无证据时 `found=false`、`answer` 固定为「原文中未找到与问题相关的证据，无法给出有依据的答案。」，
  不调用大模型（不产生费用）。
- `found` 的判据是**能否解析出落在 `evidence` 范围内的 `[E编号]`**，
  而不是答案里有没有「未找到」这类字眼——正常答案里提到「未找到」不会被误判为无依据。
- `cached=true` 表示命中 `ai_cache`（键含问题摘要、`top_k` 与 `PROMPT_VERSION`），
  同一问题重复提问不会二次计费；命中时仍重新检索，保证引用编号与当前证据一致。
- 大模型不可用返回 503 `LLM_UNAVAILABLE`，前端仅问答区域降级。

## 9. 全文检索（#14）

`POST /api/search`

请求体（`query` 为规范字段；同时接受 `keyword` 作为等价别名，二者至少提供一个）：

```json
{ "query": "黛玉葬花", "work_id": 1, "page": 1, "page_size": 10 }
```

- `query`/`keyword`：去除首尾空白后不能为空，最长 200 字，否则返回 400 `INVALID_ARGUMENT`。
- `work_id`：可选；省略时跨全部作品检索，指定不存在的作品返回 404 `WORK_NOT_FOUND`。
- `page` 从 1 开始；`page_size` 默认 10、范围 1–50。非法分页参数返回 400。

响应（200）：

```json
{
  "query": "黛玉葬花",
  "work_id": 1,
  "source": "es",
  "degraded": false,
  "page": 1,
  "page_size": 10,
  "total": 2,
  "items": [
    {
      "work_id": 1,
      "chapter_id": 13,
      "chapter_no": 3,
      "chapter_title": "第三回 葬花",
      "snippet": "<em>黛玉</em>葬花，宝玉旁观。",
      "score": 8
    }
  ]
}
```

- `source="es"`：命中 Elasticsearch，按相关度降序返回当前页；`total` 为命中总数，
  `snippet` 为 ES 高亮片段，高亮标记固定为 `<em>…</em>`。无结果返回 200、`items=[]`、`total=0`。
- 未配置 ES（`ES_HOST` 未设置）时 `source="db"`、`degraded=false`，走数据库 `LIKE` 正常路径。
- 已配置 ES 但超时、连接失败或返回错误时自动回退数据库 `LIKE`：`source="db"`、
  `degraded=true`，仍返回 200 可用结果；降级路径按关键字出现次数降序（同分按作品、章号升序），
  `snippet` 生成同样的 `<em>` 高亮并对原文做 HTML 转义，`%`、`_` 按字面量匹配。
- `chapter_id`、`chapter_title`、`work_id` 用于前端跳转章节；RAG 问答继续使用原 `Evidence` 字段，不受新增字段影响。

### 索引与同步

- 索引默认名 `novel_chapters`（`ES_INDEX` 可覆盖）；`smartcn` 中文分析器作用于 `title` 与 `content`，
  文档字段为 `work_id/chapter_id/chapter_no/title/content`。
- 采集写入 `SqlChapterStore.save_chapter` 时：新增章节（added）与 `--force` 覆盖更新（updated）
  在数据库 flush 后同步 upsert 到 ES，`_id=chapter_id` 且 `refresh=wait_for`；未变化的 skipped 章节不重复写。
  索引不可用时只记录告警，不回滚已落库章节；恢复后可用重建脚本对齐历史数据。
- 重建：`python scripts/reindex_search.py [--work-id N]`；首次写入会自动创建带 `smartcn` 映射的索引。
- 本地 ES：`docker compose -f docker-compose.es.yml up -d --build`，默认 `http://localhost:9200`，安全认证关闭仅用于开发。
