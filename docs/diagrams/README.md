# 设计图索引

本目录存放文档与课程材料中使用的设计图（PNG，200 dpi），与《软件设计规格说明书》v1.0、《第六组第 2 次项目进展报告》v1.0 中的图号对应。

| 文件 | 设计说明书图号 | 进展报告图号 | 内容 |
|---|---|---|---|
| `fig1_architecture.png` | 图 1 | — | 系统分层架构与外部依赖 |
| `fig2_dataflow.png` | 图 2 | 图 2 | 关键数据流：采集 → 分析 → 服务 → 展示 |
| `fig3_sequence.png` | 图 4 | — | 采集链路顺序图 |
| `fig4_er.png` | 图 6 | — | 数据模型 ER 图（8 张表） |
| `fig5_deploy.png` | 图 3 | — | 部署视图（Docker Compose） |
| `fig6_split_flow.png` | 图 5 | — | 章回切分流程 |
| `fig7_progress.png` | — | 图 1 | 两个迭代的 Issue 完成进度 |
| `fig8_coverage.png` | — | 图 3 | 各模块行覆盖率 |

## 重新生成

图由 `docgen/figures.py` 生成（matplotlib，中文字体 Microsoft YaHei），修改数据后执行：

```bash
python docgen/figures.py
```

## 维护约定

- 图号以文档中的题注为准，本索引只做对照，不重复编号；
- 新增或改动图时，同步更新本文档与两份正文的题注；
- 图片使用白底、200 dpi，宽度按 A4 版心 16 cm 以内排版。
