# 更新日志

本项目所有变更均按版本记录，格式遵循 Keep a Changelog。

## [Unreleased]

### 新增
- 项目初始化：README、LICENSE、CONTRIBUTING、Issue 模板、PR 模板、CI 流水线
- 软件需求规格说明书 v1.1（`docs/srs/软件需求规格说明书_第六组_v1.1.docx`，含 UML 与用例描述）
- 软件设计规格说明书 v1.0（`docs/design/软件设计规格说明书_第六组_v1.0.docx`）
- 设计图源文件与索引（`docs/diagrams/`，8 张 PNG + README 对照表）
- 采集层：robots.txt 校验与域名限速器（#1）、正文抽取与清洗管道（#2）
- 采集层：多源站点适配器与采集编排、重试与进度上报（#3）
- 采集层：URL 指纹增量去重、`--force` 重采与 `crawl_record` / `crawl_run` 表（#4）
- 解析层：章回标题识别与章节切分（#5）
- 文档：ADR-008 采集层实现选型，ER 图补充 `crawl_record` 与 `crawl_run`
- 服务层：作品与章节 REST 接口正式落地，支持作品创建入队、分页列表、详情统计与章节列表（#12）
- 接口：统一将参数校验错误转换为 400 `{detail:{code,message}}`，新增 409 重复来源冲突（#12）
- 持久化基线：Alembic 初始迁移覆盖 9 张业务表及唯一约束/索引（#11），支持 `upgrade head` / `downgrade base`
- 持久化基线：独立的 1 部作品、3 章、5 人物验收种子脚本与迁移回归测试（#11）
- 文档：ER 图与实体说明同步当前 ORM（补 `character_alias`，移除已废弃的 `qa_record`）
- 工程：CI 对所有分支 push 与 PR 触发，移除静默跳过并增加 job 超时、依赖缓存和全范围后端 lint（#15）
- 工程：覆盖率门禁提取为带单元测试的 `check_coverage.py`，完成绿灯、失败测试、Lint、低覆盖率红灯证据归档（#15）

## [v0.1.0] - 待发布

### 计划
- 数据采集层：robots 校验、限速器、正文抽取、多源采集、增量去重
- 文本分析层：分词标注、人物实体识别、别名归一、共现关系抽取
- 服务层：数据库模型、作品与章节 REST 接口
- 工程：GitHub Actions 流水线与测试门禁

## [v0.2.0] - 计划中

### 计划
- 图谱与人物详情可视化页面
- 情感曲线计算与可视化
- 大模型摘要、人物小传与 RAG 问答
- Elasticsearch 全文检索
