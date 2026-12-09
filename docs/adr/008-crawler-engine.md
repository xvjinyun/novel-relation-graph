# ADR-008：采集层采用同步 HTTP 客户端 + BeautifulSoup，而非 Scrapy

- 状态：已采纳
- 日期：2026-12-09
- 相关 Issue：#1、#2、#3、#4

## 背景

架构文档最初把采集层的技术选型写为「Scrapy + BeautifulSoup」。在实现 #1—#4 时，采集层需要同时满足：

1. 出站请求必须先过 `robots.txt` 校验与域名限速，且不可绕过（#1 验收标准）；
2. 采集可由 CLI 触发、由服务层（#12 REST 接口）在请求内同步调用；
3. 集成测试全程不发起真实网络请求，用本地 HTML 夹具即可验证（#3 验收标准）；
4. CI 安装依赖的时间可控，测试可重复执行。

## 候选方案

| 方案 | 说明 |
|---|---|
| Scrapy | 成熟爬虫框架，内置调度器、中间件、并发与重试；`DOWNLOAD_DELAY` 可做全局限速 |
| 同步 HTTP + 适配器（本方案） | `requests` 发请求，`BeautifulSoup` 解析，自建 `Fetcher`（robots + 限速 + 重试）与 `SiteAdapter` 抽象 |

## 评估结果

| 维度 | Scrapy | 同步 HTTP + 适配器 |
|---|---|---|
| 与 FastAPI 集成 | 需额外进程或 `CrawlerRunner` 管理 reactor，请求内同步调用别扭 | 普通函数调用，可在接口内直接执行 |
| 单元/集成测试 | Twisted reactor 一个进程只能启动一次，多次 `CrawlerProcess` 会冲突，需绕路 | 传输层注入假实现，无全局状态，测试可并行 |
| 合规校验的强制性 | 需写成 downloader middleware，易被新 spider 绕过 | `Fetcher` 是唯一出站入口，适配器只拿到 `Fetcher` |
| 限速粒度 | 内置按域名的 AutoThrottle 偏自适应，精确「同域名间隔 1 秒」需自行实现 | `RateLimiter` 直接按域名加锁计时，可单测 |
| 依赖体积与 CI | Twisted、parsel 等约数十 MB，安装慢 | `requests` + `beautifulsoup4`，CI 安装快 |
| 大规模分布式抓取 | 强项 | 弱项，不在本期范围 |

## 决策

1. 采集层使用**同步 `requests` 传输 + `BeautifulSoup` 解析**，并以 `Fetcher` 统一封装「robots 校验 → 域名限速 → 请求 → 指数退避重试」的固定链路；
2. 站点差异收敛到 `SiteAdapter` 抽象（`list_works()` / `fetch_chapter()`），新增站点只加配置或注册适配器，不改框架核心；
3. Scrapy 不在本期引入；若后续出现大规模、分布式抓取需求，可新增一个以 Scrapy 为引擎的驱动层复用同一批解析逻辑。

## 后果

- 正面：合规校验无法绕过；测试不联网、可重复；CI 依赖轻；服务层可直接调用采集。
- 负面：没有 Scrapy 的调度、去重、并发队列等现成能力，增量去重与并发需自行实现（#4 已提供 URL 指纹去重与 `crawl_record` 表）。
- 风险控制：`SiteAdapter` 的解析方法保持纯函数式（输入 HTML、输出结构体），未来接入 Scrapy 时可直接复用，不必重写站点适配。

## 后续

- 若单机采集吞吐成为瓶颈，评估以 `httpx`/异步方式并发抓取（保持 `HttpTransport` 接口不变）；
- 采集任务的定时调度由外部调度器（如 GitHub Actions scheduled workflow）承担，不在本层引入常驻进程。
