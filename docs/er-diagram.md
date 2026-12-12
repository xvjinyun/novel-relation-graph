# 数据模型

## ER 图

```mermaid
erDiagram
    WORK ||--o{ CHAPTER : contains
    WORK ||--o{ CHARACTER : has
    WORK ||--o{ RELATION : has
    CHAPTER ||--o| SENTIMENT : has
    CHARACTER ||--o{ RELATION : participates
    WORK ||--o{ QA_RECORD : records
    WORK ||--o{ CRAWL_RECORD : tracks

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
    RELATION {
        int id PK
        int work_id FK
        int char_a FK
        int char_b FK
        int weight
    }
    SENTIMENT {
        int id PK
        int chapter_id FK
        float score
    }
    QA_RECORD {
        int id PK
        int work_id FK
        string question
        text answer
        json evidence_ref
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

| 实体 | 说明 | 关键约束 |
|---|---|---|
| Work | 作品元信息与授权说明 | source_url 唯一，避免重复采集 |
| Chapter | 章节正文与序号 | (work_id, chapter_no) 联合唯一 |
| Character | 人物实体及别名字典 | (work_id, name) 联合唯一 |
| Relation | 人物共现关系及权重 | (work_id, char_a, char_b) 联合唯一 |
| Sentiment | 章节情感值序列 | 每章节一条 |
| QaRecord | 问答记录与溯源引用 | evidence_ref 记录章节定位 |
| CrawlRecord | 已采集 URL 的指纹与时间，用于增量去重 | url_fingerprint 唯一（规范化 URL 的 SHA-256） |
| CrawlRun | 每次采集任务的新增 / 更新 / 跳过 / 失败统计 | 一次任务一条，stats 为 JSON |
| AiCache | 大模型结果缓存（章节摘要 / 人物小传 / 问答共用） | key 为主键，键内含 `PROMPT_VERSION`，提示词变更即自然失效 |
