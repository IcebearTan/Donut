# Donut 底层信源采集与去重服务架构设计方案 (`Source Fetcher Service`)

> 状态：架构规划已定稿，待下一阶段立项开工  
> 目标：为 Donut 补齐**输入侧基础设施**（与已建成的输出侧「双通道通知服务」对称），提供 0 Token、双人严格隔离、带持久去重水位的外部结构化信源采集能力，统一服务于 **时光简报**、**定时差量监控**、**主对话按需检索** 与 **未来个人微应用**。

---

## 1. 架构定位与系统分层

```
┌────────────────────────────────────────────────────────────────────┐
│ 消费与呈现层（面向用户交互）                                          │
│ · 时光简报（挂接信源 → 论文日报/行业周报 → 主对话卡片 + 抽屉 + 档案馆） │
│ · 定时差量巡检（仅在有新条目时唤醒模型/弹 macOS 气泡，无新内容 0 Token）│
│ · 主对话 Donut（按需即时拉取 arXiv/RSS 真条目，零链接幻觉）            │
└─────────────────────────────────▲──────────────────────────────────┘
                                  │ 统一内部调用 / 本机回环 API / CLI
┌─────────────────────────────────┴──────────────────────────────────┐
│ 底层能力服务层（无独立工作台大 UI，纯基础设施）                        │
│ ★ 信源采集与去重服务 (`backend/app/source_fetcher*.py`)               │
│   1. 订阅信源注册表（按用户隔离 `vault/<uid>/sources/sources.json`）  │
│   2. 统一适配器引擎（首批：arXiv API + RSS/Atom；预留：网页变更/学术） │
│   3. 统一条目规范（Normalized FeedItem）                             │
│   4. 持久去重水位库（`vault/<uid>/sources/seen.db`，按指纹防重复）    │
│   5. 安全护栏（SSRF 防护、超时/体积上限、纯 stdlib + 零常驻内存膨胀） │
└─────────────────────────────────▲──────────────────────────────────┘
                                  │
┌─────────────────────────────────┴──────────────────────────────────┐
│ 既有基座层                                                          │
│ · 通知双通道 (`notifications.py`) + Cron Bridge (`cron_bridge.py`)  │
│ · 双人隔离 Vault (`VAULT_DIR/<uid>`) + OpenClaw Gateway             │
└────────────────────────────────────────────────────────────────────┘
```

---

## 2. 数据隔离与存储设计（严格遵守 `AGENTS.md`）

全部落于用户隔离仓 `VAULT_DIR/<user_id>/sources/`（**严禁跨用户共享去重记录或信源订阅**）：

### 2.1 `sources.json`（原子写 `.tmp` + `os.replace`）
每用户最多注册 `32` 个信源（防止定时巡检过载）：
```json
{
  "version": 1,
  "updated_at": 1795840000000,
  "sources": [
    {
      "id": "arxiv-agent-mem",
      "name": "arXiv · Agent Memory",
      "adapter": "arxiv",
      "enabled": true,
      "config": {
        "categories": ["cs.AI", "cs.CL"],
        "keywords": ["agent memory", "long-term memory"],
        "max_results": 15
      },
      "max_items_per_fetch": 10,
      "created_at": 1795840000000,
      "updated_at": 1795840000000
    },
    {
      "id": "rss-simonw",
      "name": "Simon Willison Blog",
      "adapter": "rss",
      "enabled": true,
      "config": {
        "url": "https://simonwillison.net/atom/everything/"
      },
      "max_items_per_fetch": 8,
      "created_at": 1795840000000,
      "updated_at": 1795840000000
    }
  ]
}
```

### 2.2 `seen.db`（每用户独立 SQLite，`chmod 0600`）
按 `(source_id, item_fingerprint)` 持久化已消费条目，彻底杜绝跨天重复推送：
```sql
CREATE TABLE IF NOT EXISTS seen_items (
    source_id TEXT NOT NULL,
    fingerprint TEXT NOT NULL,   -- 如 arxiv:2611.01234 / sha256(canonical_url)
    title TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '',
    published_at TEXT NOT NULL DEFAULT '',
    first_seen_at INTEGER NOT NULL,
    PRIMARY KEY (source_id, fingerprint)
);
CREATE INDEX IF NOT EXISTS idx_seen_time ON seen_items(source_id, first_seen_at DESC);
```

### 2.3 统一条目输出协议（`NormalizedItem`）
无论来自哪种适配器，全部标准化为统一结构：
```json
{
  "source_id": "arxiv-agent-mem",
  "source_name": "arXiv · Agent Memory",
  "adapter": "arxiv",
  "fingerprint": "arxiv:2611.01234",
  "title": "Memory-Augmented Planning in Autonomous Agents",
  "authors": ["A. Author", "B. Researcher"],
  "published_at": "2026-11-28T06:00:00Z",
  "url": "https://arxiv.org/abs/2611.01234",
  "pdf_url": "https://arxiv.org/pdf/2611.01234",
  "summary": "截断至 600 字以内的原始摘要文本..."
}
```

---

## 3. 适配器架构（v1 先做最稳的 2 个，架构预留扩展口）

| 阶段 | 适配器 `adapter` | 实现方式 | 适用场景 |
|---|---|---|---|
| **v1（首批落地）** | `arxiv` | 直连官方 `export.arxiv.org/api/query`（Atom XML，Python stdlib `xml.etree.ElementTree` 零额外依赖） | 论文日报、特定分类/关键词每日新文献追踪 |
| **v1（首批落地）** | `rss` | 通用 RSS 2.0 / Atom 解析器（Python stdlib XML 解析 + 编码容错） | 学者/技术博客、期刊目录、GitHub Releases、Newsletter |
| **v2（按需演进）** | `semantic_scholar` / `pubmed` | 官方 REST API（按需配可选 API Key） | 医学/跨学科高引论文与引文追踪 |
| **v2（按需演进）** | `web_diff` | 抓取指定公告页正文哈希比对（0 Token 差量） | 教务/比赛官网/导师主页变动监控 |

### 关键安全与稳定性护栏（4GB 云主机约束）
1. **SSRF 防护（强校验）**：所有 `rss` / 外部 URL 必须严格校验 `http/https` 协议，并在发起请求前解析 DNS，**拒绝私有/回环/链路本地网段**（`127.0.0.0/8`, `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `169.254.0.0/16`, `::1`, `fc00::/7`）。
2. **资源上限**：单次 HTTP 请求 `timeout=12s`、响应体硬上限 `2 MB`、单次最多返回 `20` 条，避免云主机内存尖峰。
3. **两阶段提交语义（`mark_seen` 可控）**：
   - `fetch --only-new` 默认支持 `dry_run=true`（先看不落水位），仅在模型/简报成功发布后（或显式 `mark_seen=true`）才写入 `seen.db`，防止“抓完但写作失败导致漏推”。

---

## 4. 接口与 OpenClaw 联动设计

### 4.1 后端模块化拆分（严格控制在 150–250 行/文件）
1. `backend/app/source_fetcher.py`：信源 CRUD（`sources.json`）、`seen.db` 去重水位管理、`NormalizedItem` 规范化。
2. `backend/app/source_adapters.py`：SSRF 安全校验、`arxiv` 适配器、`rss`（RSS 2.0 + Atom）适配器。
3. `backend/app/source_routes.py`：
   - 用户态接口（`Depends(get_current_user)`，前缀 `/portal-api/sources`）：`GET/POST/PUT/DELETE /sources`、`POST /sources/{id}/test`（试抓预览 3 条）、`POST /sources/fetch`。
   - Agent 本机回环接口（Gateway Token + `X-OpenClaw-Agent-Id`，前缀 `/portal-api/agent/sources`）：`GET/POST/DELETE` 管理信源 + `POST /fetch` + `POST /mark-seen`。

### 4.2 OpenClaw CLI 与官方技能
- `openclaw-skills/workbench-builder/tools/source_fetch.py`：
  - `list` / `upsert` / `delete`：让 Donut 在主对话里直接帮你订阅新信源（“帮我加一个 arXiv cs.AI 关注 agent memory 的信源”）；
  - `fetch --ids arxiv-agent-mem --only-new`：0 Token 拉取未读新条目（无新条目输出 `{"new_count": 0}`，供定时任务零消耗早退）；
  - `mark-seen --source <id> --fingerprints ...`：确认消费后推进水位。
- 新增 `openclaw-skills/source-watcher/SKILL.md`（并同步更新 `briefings-editor/SKILL.md`）。

---

## 5. 与「时光简报」无缝对接（极轻改动）

在 [workbench_briefings.py](file:///d:/OpenClaw/portal/backend/app/workbench_briefings.py) 中，刊物 `BriefingStream` 仅需新增 1 个可选字段：
- `source_ids: list[str]`（最多挂载 `6` 个底层信源）
- 新增 1 个板块开关 `sources`（「外部信源」：`已挂载的 arXiv / RSS 真实最新条目，自动去重`）

执行流程：
1. 到点后，`workbench_briefings_collect.py`（及 `briefing_tool.py collect`）自动调用底层 `source_fetcher.fetch_new(user_id, stream.source_ids)`；
2. 若该刊物**仅勾选了 `sources`** 且本周期 **0 条新内容**，支持配置 `skip_if_empty: true`（0 Token 静默跳过，绝不硬凑水文）；
3. 有新条目时，把干净的真实标题 + 摘要 + 原文链接交给模型精读总结；发布成功后自动回调 `mark_seen` 推进去重水位。

在前端 [BriefingStreamModal.tsx](file:///d:/OpenClaw/portal/frontend/src/components/workbench/briefings/BriefingStreamModal.tsx) 中，仅在勾选「外部信源」板块时展开一个轻量的「挂载信源 + 快速新增 arXiv/RSS + 测试抓取」子面板（独立拆成 `BriefingSourcesPicker.tsx`，保持模块化）。

---

## 6. 建议实施阶段（`/compact` 后可直接按此节奏开工）

1. **阶段 1（底层基础设施 + 单测）**：实现 `source_fetcher.py`、`source_adapters.py`（arXiv + RSS + SSRF 防护）、`source_routes.py` 与 `test_sources.py`（离线 mock XML 校验去重、SSRF 拦截、双人隔离）→ 提交 checkpoint。
2. **阶段 2（时光简报挂载 + CLI/Skill）**：在 `workbench_briefings*.py` 接入 `source_ids` + `sources` 板块 + `mark_seen` 闭环，落地 `source_fetch.py` 与 Skill → 验证单测并提交 checkpoint。
3. **阶段 3（轻量配置 UI + 构建验收）**：新增 `BriefingSourcesPicker.tsx`（含一键“试抓 3 条”校验），完成 `tsc + vite build` 与本地 Mock 预览验收 → 提交并按需发布。
