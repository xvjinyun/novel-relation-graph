# 架构设计

## 分层架构

| 层 | 职责 | 技术选型 |
|---|---|---|
| 采集层 | 抓取、清洗、增量更新 | requests + BeautifulSoup（ADR-008） |
| 分析层 | 分词、实体识别、关系抽取、情感计算 | HanLP + jieba + NetworkX |
| 服务层 | 业务逻辑、REST 接口 | FastAPI + SQLAlchemy |
| 存储层 | 持久化与全文检索 | MySQL 8 + Elasticsearch |
| 展示层 | 页面与可视化 | Vue 3 + ECharts + AntV G6 |
| AI 层 | 摘要、人物小传、RAG 问答 | 大模型 API |

## 架构图

```mermaid
flowchart TD
    A[开放授权文本站点] -->|HTTP 限速抓取| B[采集层 Crawler]
    B -->|清洗后正文| C[(MySQL 章节表)]
    C --> D[分析层 NLP]
    D -->|分词| D1[分词与词性标注]
    D1 --> D2[人物实体识别]
    D2 --> D3[别名归一]
    D3 --> D4[共现关系抽取]
    D4 --> D5[情感值计算]
    D4 --> E[(关系表)]
    D5 --> F[(情感表)]
    C -->|同步索引| G[(Elasticsearch)]
    E --> H[服务层 FastAPI]
    F --> H
    G --> H
    H -->|REST| I[展示层 Vue3]
    I --> J[ECharts 情感曲线]
    I --> K[G6 人物关系图谱]
    H -->|检索增强| L[AI 层 大模型]
    L --> M[RAG 问答与摘要]
    M --> I
```

## 关键数据流

1. **采集流**：站点 → robots 校验 → 限速抓取 → 正文抽取 → 章节切分 → 入库
2. **分析流**：章节正文 → 分词 → 实体识别 → 别名归一 → 共现统计 → 关系表
3. **问答流**：用户提问 → 向量/关键词检索原文 → 组装证据 → 大模型生成 → 附出处返回

## 关键决策记录（ADR）

| 编号 | 决策 | 理由 | 备选方案 |
|---|---|---|---|
| ADR-001 | 后端采用 Python/FastAPI | 中文 NLP 与图分析生态成熟，与分析层技术栈统一 | Java / Spring Boot |
| ADR-002 | 关系抽取采用共现统计而非依存句法 | 依存句法在古文上准确率低且性能开销大 | 依存句法分析 |
| ADR-003 | 采用 RAG 而非直接问答 | 避免模型幻觉，答案可溯源至原文 | 直接调用大模型 |
| ADR-004 | 仅采集公有领域与开放授权文本 | 规避版权风险，工程合规 | 不限来源 |
| ADR-005 | 存储采用 MySQL + Elasticsearch 双写 | 关系查询与全文检索诉求不同，单一存储难以兼顾 | 仅用 MySQL |
| ADR-006 | 分词默认采用 jieba，HanLP 作为可选后端 | 轻量、可离线、CI 友好；5000 字分词约 0.008s | 仅 HanLP |
| ADR-007 | 情感计算采用词典法 + 否定处理 + tanh 归一化 | 可解释、无 GPU 依赖，满足章节级正负判断 | 预训练模型打分 |
| ADR-008 | 采集层采用同步 requests + BeautifulSoup，而非 Scrapy | 合规校验不可绕过、测试不联网、可与 FastAPI 同进程调用；详见 [ADR-008](./adr/008-crawler-engine.md) | Scrapy |
