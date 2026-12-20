# 数据模型

## ER 图

```mermaid
erDiagram
    WORK ||--o{ CHAPTER : contains
    WORK ||--o{ CHARACTER : has
    WORK ||--o{ CHARACTER_ALIAS : maintains
    WORK ||--o{ RELATION : has
    WORK |o--o{ CRAWL_RECORD : tracks
    CHAPTER ||--o| SENTIMENT : has
    CHARACTER ||--o{ RELATION : participates

    WORK {
        int id PK
        string title
        string author
        string source_url
        string license_note
    }
    CHAPTER {
        int id PK
        int work_id FK
        int chapter_no
        string title
        text content
    }
    CHARACTER {
        int id PK
        int work_id FK
        string name
        json alias_list
        int mention_count
    }
    CHARACTER_ALIAS {
        int id PK
        int work_id FK
        string main_name
        string alias
        string source
        boolean confirmed
    }
    RELATION {
        int id PK
        int work_id FK
        int char_a FK
        int char_b FK
        int weight
        float normalized_weight
    }
    SENTIMENT {
        int id PK
        int chapter_id FK
        float score
        string status
    }
    CRAWL_RECORD {
        int id PK
        string url_fingerprint UK
        string url
        int work_id FK
        string status
        datetime crawled_at
    }
    CRAWL_RUN {
        int id PK
        string site
        string status
        json stats
        datetime started_at
        datetime finished_at
    }
    AI_CACHE {
        string key PK
        string kind
        json payload
        string model
        datetime created_at
    }
```

## 实体说明

当前 ORM 基线共 **9 张业务表**，代码事实来源为 `backend/app/models/entities.py`，初始迁移为
`backend/migrations/versions/20261220_0001_initial_schema.py`。早期方案中的 `qa_record` 已不再单独建表：
问答结果缓存与摘要、人物小传共用 `ai_cache`，其键包含提示词版本。

| 实体 | 说明 | 关键约束 |
|---|---|---|
| Work | 作品元信息与授权说明 | `source_url` 唯一，避免重复采集；长度 512 字符，兼容 MySQL 8 utf8mb4 的唯一索引上限 |
| Chapter | 章节正文与序号 | `(work_id, chapter_no)` 联合唯一；`work_id` 建索引 |
| Character | 人物实体及别名列表 | `(work_id, name)` 联合唯一；`work_id` 建索引 |
| CharacterAlias | 别名归一及人工校对结果 | `(work_id, alias)` 联合唯一；`work_id`、`main_name` 建索引 |
| Relation | 人物共现关系及权重 | `(work_id, char_a, char_b)` 联合唯一；`work_id` 建索引；`char_a`、`char_b` 引用人物 |
| Sentiment | 章节情感值序列 | 每个章节至多一条；`chapter_id` 唯一并建索引 |
| CrawlRecord | 已采集 URL 的指纹与时间，用于增量去重 | `url_fingerprint`（规范化 URL 的 SHA-256）唯一；`work_id` 可空 |
| CrawlRun | 每次采集任务的新增 / 更新 / 跳过 / 失败统计 | 一次任务一条，`stats` 为 JSON；`site` 建索引 |
| AiCache | 大模型结果缓存（章节摘要 / 人物小传 / 问答共用） | `key` 为主键，键内含 `PROMPT_VERSION`，提示词变更即自然失效 |

> 维护约定：修改 `entities.py` 中的表、字段或约束时，必须同时新增 Alembic revision，并更新本图与实体说明，
> 保持 ORM、数据库迁移和文档三者一致。
